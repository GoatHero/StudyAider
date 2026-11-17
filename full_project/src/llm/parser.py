"""
Resilient parser converting raw LLM output into validated PracticeQuestion Pydantic instances.
Handles conversational wrappers, markdown fences, and schema variations gracefully.
"""
import logging
from typing import List, Dict, Any, Optional
from src.exam.models import PracticeQuestion, QuestionOption, QuestionType, DifficultyLevel, AuthorityTier
from src.utils.helpers import extract_json_block

logger = logging.getLogger(__name__)


def parse_questions_from_response(raw_response: str) -> List[PracticeQuestion]:
    """
    Parses and validates a list of PracticeQuestion objects from raw LLM text.
    """
    if not raw_response or not raw_response.strip():
        raise ValueError("Received empty response from LLM.")

    json_data = extract_json_block(raw_response)
    if json_data is None:
        raise ValueError(
            f"Failed to extract valid JSON from LLM output. Raw snippet:\n{raw_response[:300]}..."
        )

    # Normalize to a list of dicts
    if isinstance(json_data, dict):
        if "questions" in json_data and isinstance(json_data["questions"], list):
            items = json_data["questions"]
        else:
            items = [json_data]
    elif isinstance(json_data, list):
        items = json_data
    else:
        raise ValueError(f"Expected a list or dict of questions, got {type(json_data)}")

    parsed_questions: List[PracticeQuestion] = []
    
    for idx, item in enumerate(items, start=1):
        try:
            # Normalize options if present
            raw_options = item.get("options")
            normalized_options: Optional[List[QuestionOption]] = None
            if raw_options and isinstance(raw_options, list):
                normalized_options = []
                for opt in raw_options:
                    if isinstance(opt, dict):
                        key = str(opt.get("key", "")).strip().upper()
                        text = str(opt.get("text", "")).strip()
                        if key and text:
                            normalized_options.append(QuestionOption(key=key, text=text))
                    elif isinstance(opt, str):
                        # Handle string options like "A) Option text"
                        parts = opt.split(")", 1) if ")" in opt else opt.split(".", 1)
                        if len(parts) == 2 and len(parts[0].strip()) <= 2:
                            normalized_options.append(QuestionOption(
                                key=parts[0].strip().upper(),
                                text=parts[1].strip()
                            ))
                        else:
                            key_char = chr(ord("A") + len(normalized_options))
                            normalized_options.append(QuestionOption(key=key_char, text=opt.strip()))

            # Normalize correct answer (extract just the letter if e.g. "B) Text" was given)
            raw_answer = str(item.get("correct_answer", "A")).strip()
            if len(raw_answer) > 1 and raw_answer[1] in (")", ".", ":"):
                raw_answer = raw_answer[0].upper()
            elif len(raw_answer) == 1:
                raw_answer = raw_answer.upper()

            # Normalize authority tier
            tier_str = str(item.get("source_tier", "instructor")).lower()
            tier = AuthorityTier.INSTRUCTOR if "instructor" in tier_str or "prof" in tier_str else AuthorityTier.STUDENT

            # Normalize question type
            type_str = str(item.get("type", "mcq")).lower()
            q_type = QuestionType.MCQ
            if "true" in type_str or "false" in type_str:
                q_type = QuestionType.TRUE_FALSE
            elif "short" in type_str:
                q_type = QuestionType.SHORT_ANSWER

            # Normalize difficulty
            diff_str = str(item.get("difficulty", "medium")).lower()
            difficulty = DifficultyLevel.MEDIUM
            if "easy" in diff_str:
                difficulty = DifficultyLevel.EASY
            elif "hard" in diff_str:
                difficulty = DifficultyLevel.HARD

            q = PracticeQuestion(
                id=int(item.get("id", idx)),
                type=q_type,
                question=str(item.get("question", "")).strip(),
                options=normalized_options,
                correct_answer=raw_answer,
                explanation=str(item.get("explanation", "No explanation provided.")).strip(),
                source_doc=str(item.get("source_doc", "Course Materials")).strip(),
                source_page=int(item["source_page"]) if item.get("source_page") is not None else None,
                source_tier=tier,
                difficulty=difficulty,
                topic=item.get("topic")
            )
            parsed_questions.append(q)
        except Exception as err:
            logger.warning(f"Skipping malformed question item #{idx} ({err}): {item}")

    if not parsed_questions:
        raise ValueError("Could not construct any valid PracticeQuestion objects from LLM response.")

    return parsed_questions

