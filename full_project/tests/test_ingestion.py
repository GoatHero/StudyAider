"""
Tests for document ingestion (PDF, Image scans, and slides).
"""
import unittest
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw

from src.exam.models import AuthorityTier
from src.ingestion.document_parser import load_document
from src.ingestion.pdf_loader import extract_pages_from_pdf


class TestIngestion(unittest.TestCase):
    def test_real_pdf_ingestion(self):
        sample_pdf = Path("../evidence/Memory.pdf")
        if sample_pdf.exists():
            pages = extract_pages_from_pdf(sample_pdf, authority_tier=AuthorityTier.INSTRUCTOR)
            self.assertGreater(len(pages), 0)
            self.assertEqual(pages[0].source, "Memory.pdf")
            self.assertEqual(pages[0].source_tier, AuthorityTier.INSTRUCTOR)
            self.assertIn("memory", pages[0].text.lower())

    def test_image_scan_ingestion(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            img_path = Path(tmp_dir) / "test_notes.png"
            # Create a simple test image
            img = Image.new("RGB", (400, 150), color=(255, 255, 255))
            draw = ImageDraw.Draw(img)
            draw.text((20, 50), "Short Term Memory Notes", fill=(0, 0, 0))
            img.save(str(img_path))

            pages = load_document(img_path, authority_tier=AuthorityTier.STUDENT)
            self.assertEqual(len(pages), 1)
            self.assertEqual(pages[0].source, "test_notes.png")
            self.assertEqual(pages[0].source_tier, AuthorityTier.STUDENT)
            self.assertTrue(pages[0].is_scanned)

    def test_text_and_markdown_note_ingestion(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            txt_path = Path(tmp_dir) / "lecture_summary.txt"
            txt_path.write_text("Working memory capacity is typically 7 plus or minus 2 items.", encoding="utf-8")

            pages = load_document(txt_path, authority_tier=AuthorityTier.STUDENT)
            self.assertEqual(len(pages), 1)
            self.assertEqual(pages[0].source, "lecture_summary.txt")
            self.assertEqual(pages[0].source_tier, AuthorityTier.STUDENT)
            self.assertFalse(pages[0].is_scanned)
            self.assertIn("Working memory capacity", pages[0].text)

            md_path = Path(tmp_dir) / "notes.md"
            md_path.write_text("# Memory Models\n\nAtkinson-Shiffrin 3-stage model.", encoding="utf-8")
            md_pages = load_document(md_path, authority_tier=AuthorityTier.INSTRUCTOR)
            self.assertEqual(len(md_pages), 1)
            self.assertEqual(md_pages[0].source, "notes.md")
            self.assertEqual(md_pages[0].source_tier, AuthorityTier.INSTRUCTOR)
            self.assertIn("Atkinson-Shiffrin", md_pages[0].text)


if __name__ == "__main__":
    unittest.main()

