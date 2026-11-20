"""
Structured prompt templates for practice exam and targeted topic question generation.
Specifically optimized for Qwen 2.5 3B Instruct to enforce strict JSON schemas and factual grounding.
"""
from typing import List, Dict, Any, Optional
from src.exam.models import DocumentChunk, AuthorityTier


SYSTEM_INSTRUCTION = """You are an expert academic examiner and professor. Your task is to generate rigorous, fair, and high-yield practice exam questions based STRICTLY and ONLY on the provided study materials.

Follow these strict rules:
1. FACTUAL GROUNDING: Every question, answer option, and explanation must be directly grounded in and verifiable by the provided study context. Do NOT extrapolate or introduce external facts.
2. AUTHORITY AWARENESS: Notice the source tier of each context piece. Information from [Professor / Instructor Material] represents the authoritative curriculum and definitions.
3. PLAUSIBLE DISTRACTORS: For Multiple Choice Questions, all 3 incorrect choices (distractors) must be realistic, plausible, and test true conceptual distinctions or common student confusions—never silly or obviously wrong options.
4. DETAILED EXPLANATION & CITATION: Explain precisely why the correct answer is right and why the distractors are wrong, citing the source document and page/slide.
5. STRICT OUTPUT FORMAT: Respond ONLY with a valid JSON object matching the requested QuestionListResponse schema. Do not include any greeting, preamble, markdown commentary, or explanations outside the JSON object.
"""


def format_context_blocks(chunks: List[DocumentChunk]) -> str:
    """Formats retrieved context chunks with provenance and authority headers."""
    blocks = []
    for i, c in enumerate(chunks, start=1):
        authority_label = "Professor / Instructor Material (High Authority)" if c.source_tier == AuthorityTier.INSTRUCTOR else "Student / Peer Notes"
        page_label = f"Page/Slide {c.page_number}" if c.page_number else "Page 1"
        header = f"[EVIDENCE #{i}] Source: {c.source} | {page_label} | Authority: {authority_label}"
        clean_text = " ".join(c.text.split())
        blocks.append(f"{header}\n{clean_text}")
    return "\n\n---\n\n".join(blocks)


def build_topic_prompt(
    topic: str,
    context_chunks: List[DocumentChunk],
    question_type: str = "mcq",
    difficulty: str = "medium",
    count: int = 1
) -> List[Dict[str, str]]:
    """
    Constructs the prompt for a targeted on-demand topic drill.
    """
    context_str = format_context_blocks(context_chunks)
    
    type_instruction = ""
    if question_type == "mcq":
        type_instruction = (
            "Each question MUST be multiple choice with 4 options labeled A, B, C, D.\n"
            "Include 'options' as a list of objects with 'key' ('A', 'B', 'C', 'D') and 'text'."
        )
    elif question_type == "true_false":
        type_instruction = (
            "Each question MUST be a True/False statement.\n"
            "'options' must have key 'A' for True and 'B' for False.\n"
            "'correct_answer' must be 'A' or 'B'."
        )
    elif question_type == "short_answer":
        type_instruction = (
            "Each question is open-ended / short answer. 'options' should be null.\n"
            "'correct_answer' should be the model answer or key grading rubric points."
        )

    user_content = f"""STUDY MATERIALS CONTEXT:
{context_str}

TASK:
Generate exactly {count} practice question(s) centered specifically on the topic: "{topic}".
Difficulty level: {difficulty.upper()}
Question format: {question_type.upper()}
{type_instruction}

JSON SCHEMA SPECIFICATION:
Respond with a JSON object adhering to this schema:
{{
  "questions": [
    {{
      "id": 1,
      "type": "{question_type}",
      "topic": "{topic}",
      "difficulty": "{difficulty}",
      "question": "Clear, precise question text",
      "options": [
        {{"key": "A", "text": "Option text"}},
        {{"key": "B", "text": "Option text"}},
        {{"key": "C", "text": "Option text"}},
        {{"key": "D", "text": "Option text"}}
      ],
      "correct_answer": "A",
      "explanation": "Detailed explanation of why A is correct and why other options are incorrect, citing the document name and page.",
      "source_doc": "Exact document filename from evidence",
      "source_page": 1,
      "source_tier": "instructor"
    }}
  ]
}}

Remember: Output ONLY the valid JSON object containing the "questions" array. No markdown fences, no conversational text."""

    return [
        {"role": "system", "content": SYSTEM_INSTRUCTION},
        {"role": "user", "content": user_content}
    ]


def build_exam_prompt(
    context_chunks: List[DocumentChunk],
    count: int = 5,
    difficulty: str = "medium",
    exam_title: str = "Course Practice Exam"
) -> List[Dict[str, str]]:
    """
    Constructs the prompt for a full multi-question practice exam.
    """
    context_str = format_context_blocks(context_chunks)

    user_content = f"""STUDY MATERIALS CONTEXT:
{context_str}

TASK:
Generate a comprehensive {count}-question practice exam titled "{exam_title}".
Difficulty: {difficulty.upper()}
Format: Multiple choice questions (MCQ), each with 4 options (A, B, C, D).

JSON SCHEMA SPECIFICATION:
Respond with a JSON object adhering to this schema:
{{
  "questions": [
    {{
      "id": 1,
      "type": "mcq",
      "topic": "Key concept tested",
      "difficulty": "{difficulty}",
      "question": "The question text",
      "options": [
        {{"key": "A", "text": "Option A"}},
        {{"key": "B", "text": "Option B"}},
        {{"key": "C", "text": "Option C"}},
        {{"key": "D", "text": "Option D"}}
      ],
      "correct_answer": "B",
      "explanation": "Why B is correct based on the text, and why others are wrong.",
      "source_doc": "Document filename",
      "source_page": 1,
      "source_tier": "instructor"
    }}
  ]
}}

Generate exactly {count} questions covering distinct concepts from the context.
Output ONLY the valid JSON object containing the "questions" array. No preambles."""

    return [
        {"role": "system", "content": SYSTEM_INSTRUCTION},
        {"role": "user", "content": user_content}
    ]

