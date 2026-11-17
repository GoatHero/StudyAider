"""
Tests for text chunking and metadata preservation.
"""
import unittest
from src.exam.models import DocumentPage, AuthorityTier
from src.rag.chunker import split_text_recursively, chunk_pages


class TestChunker(unittest.TestCase):
    def test_split_text_recursively(self):
        sample_text = (
            "Introduction to Memory.\n\n"
            "Sensory memory holds sensory information for a fraction of a second. "
            "Short-term memory holds a few items briefly. "
            "Working memory actively processes incoming visual and auditory information.\n\n"
            "Long-term memory has an essentially limitless storage capacity."
        )
        chunks = split_text_recursively(sample_text, chunk_size=100, chunk_overlap=20)
        self.assertGreater(len(chunks), 1)
        for c in chunks:
            self.assertLessEqual(len(c), 120)

    def test_chunk_pages_preserves_metadata(self):
        pages = [
            DocumentPage(
                source="Lecture1.pdf",
                source_path="/path/Lecture1.pdf",
                page_number=1,
                text="This is page 1 content discussing memory models.",
                source_tier=AuthorityTier.INSTRUCTOR
            ),
            DocumentPage(
                source="Notes.jpg",
                source_path="/path/Notes.jpg",
                page_number=1,
                text="This is student note content discussing memory recall.",
                source_tier=AuthorityTier.STUDENT
            )
        ]
        chunks = chunk_pages(pages, chunk_size=500, chunk_overlap=50)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0].source, "Lecture1.pdf")
        self.assertEqual(chunks[0].source_tier, AuthorityTier.INSTRUCTOR)
        self.assertEqual(chunks[1].source, "Notes.jpg")
        self.assertEqual(chunks[1].source_tier, AuthorityTier.STUDENT)


if __name__ == "__main__":
    unittest.main()

