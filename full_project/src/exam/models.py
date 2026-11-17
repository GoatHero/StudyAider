"""
Pydantic data models for practice exam generation, RAG document representation,
and student exam evaluations.
"""
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class AuthorityTier(str, Enum):
    INSTRUCTOR = "instructor"
    STUDENT = "student"


class QuestionType(str, Enum):
    MCQ = "mcq"
    SHORT_ANSWER = "short_answer"
    TRUE_FALSE = "true_false"
    FILL_IN_BLANK = "fill_in_blank"


class DifficultyLevel(str, Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class QuestionOption(BaseModel):
    key: str = Field(..., description="Option letter: A, B, C, or D")
    text: str = Field(..., description="Option text description")


class PracticeQuestion(BaseModel):
    id: int
    type: QuestionType = QuestionType.MCQ
    question: str
    options: Optional[List[QuestionOption]] = None
    correct_answer: str = Field(..., description="The correct key (e.g. 'B') or correct text")
    explanation: str = Field(..., description="Detailed explanation grounded in the materials")
    source_doc: str = Field(..., description="Document source citation")
    source_page: Optional[int] = Field(None, description="Page or slide number")
    source_tier: AuthorityTier = AuthorityTier.INSTRUCTOR
    difficulty: DifficultyLevel = DifficultyLevel.MEDIUM
    topic: Optional[str] = Field(None, description="Specific topic or concept tested")


class PracticeExam(BaseModel):
    title: str
    created_at: str
    questions: List[PracticeQuestion] = []
    model_used: str = "qwen2.5-3b-instruct"
    scope: str = "all"


class QuestionEvaluation(BaseModel):
    question_id: int
    student_answer: str
    correct_answer: str
    is_correct: bool
    explanation: str
    source_citation: str
    authority_badge: str


class ExamEvaluationResult(BaseModel):
    total_questions: int
    correct_count: int
    score_percentage: float
    evaluations: List[QuestionEvaluation]
    summary_feedback: str


class DocumentPage(BaseModel):
    source: str
    source_path: str
    page_number: int
    text: str
    source_tier: AuthorityTier = AuthorityTier.INSTRUCTOR
    is_scanned: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict)


class DocumentChunk(BaseModel):
    id: int
    text: str
    source: str
    source_path: str
    page_number: int
    source_tier: AuthorityTier = AuthorityTier.INSTRUCTOR
    similarity: Optional[float] = None
    weighted_score: Optional[float] = None

