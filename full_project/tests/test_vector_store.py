"""
Tests for VectorStore and Authority-Weighted retrieval.
"""
import unittest
import tempfile
from pathlib import Path
from src.exam.models import DocumentChunk, AuthorityTier
from src.rag.vector_store import VectorStore


class TestVectorStore(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_rag.db"
        self.store = VectorStore(db_path=self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_authority_weighted_retrieval(self):
        # Insert two chunks with identical text, one instructor and one student
        text_content = "Working memory has a phonological loop, visuospatial sketchpad, and central executive."
        
        prof_chunk = DocumentChunk(
            id=1,
            text=text_content,
            source="Professor_Slides.pdf",
            source_path="/fake/Professor_Slides.pdf",
            page_number=10,
            source_tier=AuthorityTier.INSTRUCTOR
        )
        student_chunk = DocumentChunk(
            id=2,
            text=text_content,
            source="Student_Notes.png",
            source_path="/fake/Student_Notes.png",
            page_number=1,
            source_tier=AuthorityTier.STUDENT
        )

        self.store.add_documents_and_chunks(
            chunks=[prof_chunk],
            source_name="Professor_Slides.pdf",
            source_path="/fake/Professor_Slides.pdf",
            source_tier=AuthorityTier.INSTRUCTOR,
            page_count=1
        )
        self.store.add_documents_and_chunks(
            chunks=[student_chunk],
            source_name="Student_Notes.png",
            source_path="/fake/Student_Notes.png",
            source_tier=AuthorityTier.STUDENT,
            page_count=1
        )

        # Search
        results = self.store.search(
            query="phonological loop central executive",
            top_k=2,
            instructor_boost=1.35
        )

        self.assertEqual(len(results), 2)
        # Professor slide MUST be ranked #1 due to authority boost
        self.assertEqual(results[0].source, "Professor_Slides.pdf")
        self.assertEqual(results[0].source_tier, AuthorityTier.INSTRUCTOR)
        self.assertGreater(results[0].weighted_score, results[1].weighted_score)

    def test_list_and_delete_source(self):
        chunk = DocumentChunk(
            id=1,
            text="Encoding specificity principle.",
            source="TestDoc.pdf",
            source_path="/fake/TestDoc.pdf",
            page_number=1,
            source_tier=AuthorityTier.INSTRUCTOR
        )
        self.store.add_documents_and_chunks([chunk], "TestDoc.pdf", "/fake/TestDoc.pdf", AuthorityTier.INSTRUCTOR, 1)
        
        sources = self.store.list_sources()
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["source_name"], "TestDoc.pdf")

        self.store.delete_source("TestDoc.pdf")
        sources_after = self.store.list_sources()
        self.assertEqual(len(sources_after), 0)


if __name__ == "__main__":
    unittest.main()

