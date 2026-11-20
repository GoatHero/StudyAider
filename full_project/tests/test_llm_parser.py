"""
Tests for LLM parser and Pydantic question validation.
"""
import unittest
from src.exam.models import QuestionType, AuthorityTier, DifficultyLevel
from src.llm.parser import parse_questions_from_response


class TestLLMParser(unittest.TestCase):
    def test_parse_clean_json(self):
        raw_json = """[
          {
            "id": 1,
            "type": "mcq",
            "topic": "Working Memory",
            "difficulty": "medium",
            "question": "Which component coordinates the phonological loop and visuospatial sketchpad?",
            "options": [
              {"key": "A", "text": "Sensory Register"},
              {"key": "B", "text": "Central Executive"},
              {"key": "C", "text": "Long-Term Store"},
              {"key": "D", "text": "Episodic Buffer"}
            ],
            "correct_answer": "B",
            "explanation": "The central executive coordinates cognitive processes and subsystem components.",
            "source_doc": "Memory.pdf",
            "source_page": 14,
            "source_tier": "instructor"
          }
        ]"""
        questions = parse_questions_from_response(raw_json)
        self.assertEqual(len(questions), 1)
        q = questions[0]
        self.assertEqual(q.id, 1)
        self.assertEqual(q.correct_answer, "B")
        self.assertEqual(len(q.options), 4)
        self.assertEqual(q.source_tier, AuthorityTier.INSTRUCTOR)

    def test_parse_markdown_code_fence_with_preamble(self):
        noisy_output = """Sure! Here are the generated practice exam questions for your exam preparation:

```json
[
  {
    "id": 1,
    "type": "true_false",
    "topic": "Retroactive Interference",
    "question": "Retroactive interference occurs when old memories disrupt new learning.",
    "options": [
      {"key": "A", "text": "True"},
      {"key": "B", "text": "False"}
    ],
    "correct_answer": "B",
    "explanation": "That describes proactive interference; retroactive interference occurs when newly learned info disrupts older memories.",
    "source_doc": "Chapter 3.pdf",
    "source_page": 22,
    "source_tier": "instructor",
    "difficulty": "hard"
  }
]
```

Good luck studying for your exam!"""
        questions = parse_questions_from_response(noisy_output)
        self.assertEqual(len(questions), 1)
        q = questions[0]
        self.assertEqual(q.type, QuestionType.TRUE_FALSE)
        self.assertEqual(q.correct_answer, "B")
        self.assertEqual(q.difficulty, DifficultyLevel.HARD)

    def test_parse_string_options(self):
        string_options_json = """[
          {
            "id": 1,
            "question": "What is chunking?",
            "options": [
              "A) Organizing items into familiar units",
              "B) Forgetting information over time",
              "C) Repeating words silently",
              "D) Relearning old material"
            ],
            "correct_answer": "A",
            "explanation": "Chunking is the process of organizing items into familiar, manageable units.",
            "source_doc": "Memory.pdf"
          }
        ]"""
        questions = parse_questions_from_response(string_options_json)
        self.assertEqual(len(questions), 1)
        q = questions[0]
        self.assertEqual(q.options[0].key, "A")
        self.assertEqual(q.options[0].text, "Organizing items into familiar units")


    def test_parse_structured_output_object(self):
        structured_json = """{
          "questions": [
            {
              "id": 1,
              "type": "mcq",
              "topic": "Neural Networks",
              "difficulty": "medium",
              "question": "What is the primary role of an activation function?",
              "options": [
                {"key": "A", "text": "To introduce non-linearity into the network"},
                {"key": "B", "text": "To compute gradients during backprop"},
                {"key": "C", "text": "To normalize input batches"},
                {"key": "D", "text": "To store model weights"}
              ],
              "correct_answer": "A",
              "explanation": "Activation functions allow neural networks to learn non-linear decision boundaries.",
              "source_doc": "Lecture_DL.pdf",
              "source_page": 12,
              "source_tier": "instructor"
            }
          ]
        }"""
        questions = parse_questions_from_response(structured_json)
        self.assertEqual(len(questions), 1)
        q = questions[0]
        self.assertEqual(q.id, 1)
        self.assertEqual(q.topic, "Neural Networks")
        self.assertEqual(q.correct_answer, "A")
        self.assertEqual(len(q.options), 4)


if __name__ == "__main__":
    unittest.main()

