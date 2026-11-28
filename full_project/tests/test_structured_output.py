"""
Unit and integration tests for OpenAI Structured Outputs support in LM Studio integration.
Verifies schema generation, Pydantic model validation, and fallback mechanisms.
"""
import unittest
from unittest.mock import MagicMock, patch

from openai.lib._parsing._completions import type_to_response_format_param
from src.exam.models import (
    PracticeQuestion, QuestionOption, QuestionListResponse,
    QuestionType, AuthorityTier, DifficultyLevel
)
from src.llm.client import LMStudioClient
from src.exam.generator import ExamOrchestrator
from src.rag.vector_store import VectorStore


class TestOpenAIStructuredOutputs(unittest.TestCase):
    def test_schema_generation_for_openai_response_format(self):
        """
        Verifies that QuestionListResponse generates a strictly valid OpenAI response_format param.
        """
        rf = type_to_response_format_param(QuestionListResponse)
        self.assertEqual(rf["type"], "json_schema")
        self.assertIn("json_schema", rf)
        schema = rf["json_schema"]["schema"]
        self.assertEqual(schema["type"], "object")
        self.assertIn("questions", schema["properties"])
        self.assertIn("questions", schema["required"])
        self.assertFalse(schema["additionalProperties"])
        self.assertTrue(rf["json_schema"]["strict"])

    def test_question_list_response_validation(self):
        """
        Verifies that QuestionListResponse accurately parses and validates valid JSON.
        """
        raw_json = """{
          "questions": [
            {
              "id": 1,
              "type": "mcq",
              "topic": "Search Algorithms",
              "difficulty": "medium",
              "question": "Which algorithm is guaranteed to find the shortest path in an unweighted graph?",
              "options": [
                {"key": "A", "text": "Depth-First Search"},
                {"key": "B", "text": "Breadth-First Search"},
                {"key": "C", "text": "A* Search"},
                {"key": "D", "text": "Linear Search"}
              ],
              "correct_answer": "B",
              "explanation": "BFS explores vertices level by level, ensuring the first path found is shortest.",
              "source_doc": "Lecture_Search.pdf",
              "source_page": 8,
              "source_tier": "instructor"
            }
          ]
        }"""
        response = QuestionListResponse.model_validate_json(raw_json)
        self.assertEqual(len(response.questions), 1)
        q = response.questions[0]
        self.assertEqual(q.id, 1)
        self.assertEqual(q.type, QuestionType.MCQ)
        self.assertEqual(q.correct_answer, "B")
        self.assertEqual(q.source_tier, AuthorityTier.INSTRUCTOR)
        self.assertEqual(q.source_page, 8)

    def test_robust_enum_and_option_normalizations(self):
        """
        Tests that uppercase strings and string options are automatically normalized.
        """
        raw_json = """{
          "questions": [
            {
              "id": 2,
              "type": "TRUE_FALSE",
              "topic": "Complexity",
              "difficulty": "HARD",
              "question": "P is proven to equal NP.",
              "options": [
                "A) True",
                "B) False"
              ],
              "correct_answer": "B",
              "explanation": "P vs NP remains one of the premier unsolved problems in computer science.",
              "source_doc": "Complexity_Theory.pdf",
              "source_page": 45,
              "source_tier": "INSTRUCTOR"
            }
          ]
        }"""
        response = QuestionListResponse.model_validate_json(raw_json)
        self.assertEqual(len(response.questions), 1)
        q = response.questions[0]
        self.assertEqual(q.type, QuestionType.TRUE_FALSE)
        self.assertEqual(q.difficulty, DifficultyLevel.HARD)
        self.assertEqual(q.source_tier, AuthorityTier.INSTRUCTOR)
        self.assertEqual(len(q.options), 2)
        self.assertEqual(q.options[0].key, "A")
        self.assertEqual(q.options[0].text, "True")

    def test_client_generate_structured_primary_path(self):
        """
        Verifies client.generate_structured when beta.chat.completions.parse succeeds.
        """
        client = LMStudioClient(base_url="http://127.0.0.1:1234/v1")
        
        # Mock active model resolution
        client.check_connection = MagicMock(return_value={
            "connected": True,
            "has_model": True,
            "active_model": "qwen2.5-3b-instruct"
        })

        expected_obj = QuestionListResponse(questions=[
            PracticeQuestion(
                id=1,
                question="What is an epoch?",
                correct_answer="A complete pass through the training dataset",
                explanation="An epoch represents one complete cycle through all training samples.",
                source_doc="DL_Intro.pdf",
                source_page=3
            )
        ])

        mock_choice = MagicMock()
        mock_choice.message.refusal = None
        mock_choice.message.parsed = expected_obj
        mock_choice.message.content = expected_obj.model_dump_json()

        mock_completion = MagicMock()
        mock_completion.error = None
        mock_completion.choices = [mock_choice]

        client.client.beta.chat.completions.parse = MagicMock(return_value=mock_completion)

        result = client.generate_structured(
            messages=[{"role": "user", "content": "Generate question"}],
            response_format=QuestionListResponse,
            model="qwen2.5-3b-instruct"
        )

        self.assertEqual(len(result.questions), 1)
        self.assertEqual(result.questions[0].question, "What is an epoch?")
        client.client.beta.chat.completions.parse.assert_called_once()

    def test_client_generate_structured_fallback_path(self):
        """
        Verifies client.generate_structured when beta.chat.completions.parse fails
        and fallback to json_object / resilient parsing succeeds.
        """
        client = LMStudioClient(base_url="http://127.0.0.1:1234/v1")
        client.check_connection = MagicMock(return_value={
            "connected": True,
            "has_model": True,
            "active_model": "qwen2.5-3b-instruct"
        })

        # Beta parse throws exception (simulating older LM Studio or unsupported param)
        client.client.beta.chat.completions.parse = MagicMock(
            side_effect=Exception("json_schema not supported by backend")
        )

        # Fallback completion returns valid json
        fallback_json = """{
          "questions": [
            {
              "id": 1,
              "type": "mcq",
              "question": "What is overfitting?",
              "options": [
                {"key": "A", "text": "High training accuracy, poor test generalization"},
                {"key": "B", "text": "Low training and low test accuracy"}
              ],
              "correct_answer": "A",
              "explanation": "Overfitting happens when a model learns noise rather than underlying patterns.",
              "source_doc": "ML_Basics.pdf",
              "source_page": 10,
              "source_tier": "instructor"
            }
          ]
        }"""

        client.generate_completion = MagicMock(return_value=fallback_json)

        result = client.generate_structured(
            messages=[{"role": "user", "content": "Generate"}],
            response_format=QuestionListResponse,
            model="qwen2.5-3b-instruct"
        )

        self.assertEqual(len(result.questions), 1)
        self.assertEqual(result.questions[0].correct_answer, "A")


if __name__ == "__main__":
    unittest.main()
