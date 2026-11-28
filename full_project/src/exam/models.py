"""
Pydantic data models for practice exam generation, RAG document representation,
and student exam evaluations.
"""
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from pydantic import BaseModel, Field, field_validator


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

    @field_validator("type", mode="before")
    @classmethod
    def normalize_type(cls, v: Any) -> Any:
        if isinstance(v, str):
            v_clean = v.strip().lower()
            if "mcq" in v_clean:
                return QuestionType.MCQ
            if "true" in v_clean or "false" in v_clean:
                return QuestionType.TRUE_FALSE
            if "short" in v_clean:
                return QuestionType.SHORT_ANSWER
            if "fill" in v_clean:
                return QuestionType.FILL_IN_BLANK
        return v

    @field_validator("source_tier", mode="before")
    @classmethod
    def normalize_tier(cls, v: Any) -> Any:
        if isinstance(v, str):
            v_clean = v.strip().lower()
            if "prof" in v_clean or "instructor" in v_clean:
                return AuthorityTier.INSTRUCTOR
            if "student" in v_clean or "peer" in v_clean:
                return AuthorityTier.STUDENT
        return v

    @field_validator("difficulty", mode="before")
    @classmethod
    def normalize_difficulty(cls, v: Any) -> Any:
        if isinstance(v, str):
            v_clean = v.strip().lower()
            if "easy" in v_clean:
                return DifficultyLevel.EASY
            if "hard" in v_clean:
                return DifficultyLevel.HARD
            if "medium" in v_clean:
                return DifficultyLevel.MEDIUM
        return v

    @field_validator("options", mode="before")
    @classmethod
    def normalize_options(cls, v: Any) -> Any:
        if v is None:
            return None
        if isinstance(v, list):
            normalized = []
            for item in v:
                if isinstance(item, dict):
                    normalized.append(item)
                elif isinstance(item, str):
                    # Handle raw strings like 'A) Option' or 'A. Option'
                    parts = item.split(")", 1) if ")" in item else item.split(".", 1)
                    if len(parts) == 2 and len(parts[0].strip()) <= 2:
                        normalized.append({"key": parts[0].strip().upper(), "text": parts[1].strip()})
                    else:
                        key_char = chr(ord("A") + len(normalized))
                        normalized.append({"key": key_char, "text": item.strip()})
                elif isinstance(item, QuestionOption):
                    normalized.append(item)
            return normalized
        return v


class QuestionListResponse(BaseModel):
    """
    Top-level structured output container for OpenAI Structured Outputs
    (response_format / beta.chat.completions.parse).
    """
    questions: List[PracticeQuestion] = Field(
        ...,
        description="List of rigorous practice questions grounded in the study materials"
    )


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

