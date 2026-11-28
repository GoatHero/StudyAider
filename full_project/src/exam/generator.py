"""
Core Exam Generator Orchestrator.
Combines Authority-Weighted RAG retrieval with Qwen 2.5 3B generation for:
1. Targeted on-demand topic drills
2. Comprehensive multi-document practice exams
3. Automated exam grading and citation evaluation
"""
import logging
import time
from typing import List, Dict, Any, Optional
from datetime import datetime

from config import AUTHORITY_WEIGHTS, DEFAULT_TOP_K, DEFAULT_MODEL_NAME
from src.exam.models import (
    PracticeQuestion, PracticeExam, QuestionEvaluation,
    ExamEvaluationResult, AuthorityTier, QuestionType, DifficultyLevel
    ExamEvaluationResult, AuthorityTier, QuestionType, DifficultyLevel,
    QuestionListResponse
)
from src.rag.vector_store import VectorStore
from src.llm.client import LMStudioClient
from src.llm.prompts import build_topic_prompt, build_exam_prompt
from src.llm.parser import parse_questions_from_response
from src.utils.helpers import format_source_badge

logger = logging.getLogger(__name__)


class ExamOrchestrator:
    """
    Coordinates RAG context retrieval and LLM prompting for question generation.
    """
    def __init__(
        self,
        vector_store: Optional[VectorStore] = None,
        llm_client: Optional[LMStudioClient] = None
    ):
        self.vector_store = vector_store or VectorStore()
        self.llm_client = llm_client or LMStudioClient()

    def generate_topic_questions(
        self,
        topic: str,
        question_type: str = "mcq",
        difficulty: str = "medium",
        count: int = 1,
        authority_boost: float = AUTHORITY_WEIGHTS["instructor"],
        source_filter: Optional[str] = None,
        model_name: Optional[str] = None
    ) -> List[PracticeQuestion]:
        """
        Generates practice questions centered on a specific user-defined topic
        using authority-weighted retrieval.
        """
        if not topic or not topic.strip():
            raise ValueError("Topic cannot be empty.")

        # 1. Retrieve top-k context chunks with authority boost
        top_k = max(DEFAULT_TOP_K, count * 3)
        relevant_chunks = self.vector_store.search(
            query=topic,
            top_k=top_k,
            instructor_boost=authority_boost,
            source_filter=source_filter
        )

        if not relevant_chunks:
            raise ValueError(
                f"No relevant study materials found for topic '{topic}'. "
                "Please upload lecture slides or notes to the RAG pool first."
            )

        # 2. Build prompt
        messages = build_topic_prompt(
            topic=topic.strip(),
            context_chunks=relevant_chunks,
            question_type=question_type,
            difficulty=difficulty,
            count=count
        )

        # 3. Call local LM Studio model
        raw_response = self.llm_client.generate_completion(
            messages=messages,
            model=model_name,
            temperature=0.25
        )

        # 4. Parse & validate response
        questions = parse_questions_from_response(raw_response)
        return questions
        # 3. Call local LM Studio model using OpenAI Structured Outputs
        try:
            structured_res = self.llm_client.generate_structured(
                messages=messages,
                response_format=QuestionListResponse,
                model=model_name,
                temperature=0.25
            )
            return structured_res.questions
        except Exception as e:
            logger.warning(
                f"OpenAI Structured Output generation encountered error ({e}). "
                "Falling back to standard completion & parser..."
            )
            raw_response = self.llm_client.generate_completion(
                messages=messages,
                model=model_name,
                temperature=0.25
            )
            return parse_questions_from_response(raw_response)

    def generate_comprehensive_exam(
        self,
        count: int = 5,
        difficulty: str = "medium",
        exam_title: str = "Course Practice Exam",
        source_filter: Optional[str] = None,
        authority_boost: float = AUTHORITY_WEIGHTS["instructor"],
        model_name: Optional[str] = None
    ) -> PracticeExam:
        """
        Generates a comprehensive multi-question practice exam across all ingested documents.
        """
        all_chunks = self.vector_store.get_all_chunks(source_filter=source_filter)
        if not all_chunks:
            raise ValueError("No study materials in the RAG pool. Please upload documents first.")

        # Sample or query representative chunks
        # Priority to instructor chunks
        instructor_chunks = [c for c in all_chunks if c.source_tier == AuthorityTier.INSTRUCTOR]
        student_chunks = [c for c in all_chunks if c.source_tier == AuthorityTier.STUDENT]

        # Combine ensuring professor materials dominate context while staying within context limits (~3,500 chars)
        selected_chunks = []
        if instructor_chunks:
            # Pick evenly spaced high-yield chunks across the materials
            step = max(1, len(instructor_chunks) // min(5, len(instructor_chunks)))
            selected_chunks.extend(instructor_chunks[::step][:5])
        if student_chunks and len(selected_chunks) < 7:
            step = max(1, len(student_chunks) // min(2, len(student_chunks)))
            selected_chunks.extend(student_chunks[::step][:2])

        if not selected_chunks:
            selected_chunks = all_chunks[:5]

        messages = build_exam_prompt(
            context_chunks=selected_chunks,
            count=count,
            difficulty=difficulty,
            exam_title=exam_title
        )

        raw_response = self.llm_client.generate_completion(
            messages=messages,
            model=model_name,
            temperature=0.2
        )

        questions = parse_questions_from_response(raw_response)
        # Call local LM Studio model using OpenAI Structured Outputs
        try:
            structured_res = self.llm_client.generate_structured(
                messages=messages,
                response_format=QuestionListResponse,
                model=model_name,
                temperature=0.2
            )
            questions = structured_res.questions
        except Exception as e:
            logger.warning(
                f"OpenAI Structured Output generation encountered error ({e}). "
                "Falling back to standard completion & parser..."
            )
            raw_response = self.llm_client.generate_completion(
                messages=messages,
                model=model_name,
                temperature=0.2
            )
            questions = parse_questions_from_response(raw_response)
        
        return PracticeExam(
            title=exam_title,
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
            questions=questions,
            model_used=model_name or DEFAULT_MODEL_NAME,
            scope="Comprehensive" if not source_filter else f"Filtered: {source_filter}"
        )

    def evaluate_exam(
        self,
        questions: List[PracticeQuestion],
        student_answers: Dict[int, str]
    ) -> ExamEvaluationResult:
        """
        Scores a student's completed exam and attaches source citations and explanations.
        """
        evaluations: List[QuestionEvaluation] = []
        correct_count = 0

        for q in questions:
            student_choice = student_answers.get(q.id, "").strip().upper()
            expected_choice = q.correct_answer.strip().upper()

            is_correct = False
            if q.type in (QuestionType.MCQ, QuestionType.TRUE_FALSE):
                is_correct = (student_choice == expected_choice)
            else:
                # Basic non-empty check for short answers; detailed review provided by explanation
                is_correct = bool(student_choice and student_choice in expected_choice)

            if is_correct:
                correct_count += 1

            citation_str = f"{q.source_doc} (Page/Slide {q.source_page})" if q.source_page else q.source_doc
            badge = format_source_badge(q.source_tier.value)

            evaluations.append(QuestionEvaluation(
                question_id=q.id,
                student_answer=student_choice or "(No Answer)",
                correct_answer=expected_choice,
                is_correct=is_correct,
                explanation=q.explanation,
                source_citation=citation_str,
                authority_badge=badge
            ))

        total = len(questions)
        pct = (correct_count / total * 100.0) if total > 0 else 0.0

        if pct >= 85.0:
            summary = "Outstanding mastery! You have a firm grasp of the core concepts."
        elif pct >= 70.0:
            summary = "Solid performance! Review the questions marked below to reinforce weaker areas."
        else:
            summary = "Needs review. Focus on the cited lecture pages and professor slides below."

        return ExamEvaluationResult(
            total_questions=total,
            correct_count=correct_count,
            score_percentage=round(pct, 1),
            evaluations=evaluations,
            summary_feedback=summary
        )

