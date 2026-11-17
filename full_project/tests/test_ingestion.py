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


if __name__ == "__main__":
    unittest.main()

