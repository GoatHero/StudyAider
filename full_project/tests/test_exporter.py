"""
Tests for exam export formats (Student Worksheet, Answer Key, HTML, JSON).
"""
import json
import unittest
from src.exam.models import PracticeExam, PracticeQuestion, QuestionOption, AuthorityTier, DifficultyLevel
from src.exam.exporter import (
    export_exam_to_markdown_student,
    export_exam_to_markdown_answer_key,
    export_exam_to_html,
    export_exam_to_json
)


class TestExporter(unittest.TestCase):
    def setUp(self):
        self.exam = PracticeExam(
            title="Psychology Midterm Practice",
            created_at="2026-11-13 10:00",
            model_used="qwen2.5-3b-instruct",
            questions=[
                PracticeQuestion(
                    id=1,
                    type="mcq",
                    question="What memory component temporarily holds auditory information?",
                    options=[
                        QuestionOption(key="A", text="Visuospatial sketchpad"),
                        QuestionOption(key="B", text="Phonological loop"),
                        QuestionOption(key="C", text="Episodic buffer"),
                        QuestionOption(key="D", text="Central executive")
                    ],
                    correct_answer="B",
                    explanation="The phonological loop handles verbal and auditory information.",
                    source_doc="Memory.pdf",
                    source_page=8,
                    source_tier=AuthorityTier.INSTRUCTOR,
                    difficulty=DifficultyLevel.EASY
                )
            ]
        )

    def test_student_markdown_does_not_reveal_answers(self):
        md = export_exam_to_markdown_student(self.exam)
        self.assertIn("Psychology Midterm Practice", md)
        self.assertIn("What memory component temporarily holds auditory information?", md)
        self.assertIn("Phonological loop", md)
        # Should NOT reveal the answer or explanation
        self.assertNotIn("Correct Answer", md)
        self.assertNotIn("The phonological loop handles verbal and auditory information", md)

    def test_answer_key_markdown_includes_answers_and_citations(self):
        md = export_exam_to_markdown_answer_key(self.exam)
        self.assertIn("Answer Key & Study Guide", md)
        self.assertIn("Correct Answer:** `B`", md)
        self.assertIn("Explanation:** The phonological loop handles", md)
        self.assertIn("Memory.pdf, Page/Slide 8", md)
        self.assertIn("Instructor / Professor Material", md)

    def test_html_export(self):
        html_student = export_exam_to_html(self.exam, include_answers=False)
        self.assertIn("<!DOCTYPE html>", html_student)
        self.assertNotIn("Correct Answer:", html_student)

        html_key = export_exam_to_html(self.exam, include_answers=True)
        self.assertIn("Correct Answer:", html_key)
        self.assertIn("Memory.pdf", html_key)

    def test_json_export(self):
        json_str = export_exam_to_json(self.exam)
        data = json.loads(json_str)
        self.assertEqual(data["title"], "Psychology Midterm Practice")
        self.assertEqual(len(data["questions"]), 1)
        self.assertEqual(data["questions"][0]["correct_answer"], "B")


if __name__ == "__main__":
    unittest.main()
