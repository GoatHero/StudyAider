"""
PDF extraction module handling digital PDFs and scanned pages with OCR fallback.
"""
import io
import logging
from pathlib import Path
from typing import List, Union

from src.exam.models import DocumentPage, AuthorityTier
from src.ingestion.image_ocr import extract_text_from_image

logger = logging.getLogger(__name__)


def extract_pages_from_pdf(
    pdf_path: Union[str, Path],
    authority_tier: AuthorityTier = AuthorityTier.INSTRUCTOR,
    lm_studio_url: str = None
) -> List[DocumentPage]:
    """
    Extracts pages from a PDF. If a page contains little to no selectable text,
    it automatically renders the page and passes it to the OCR pipeline.
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    pages: List[DocumentPage] = []
    
    # Try PyMuPDF first as it is fastest and handles page rendering natively
    pymupdf_available = False
    try:
        import pymupdf as fitz
        pymupdf_available = True
    except ImportError:
        pass

    if pymupdf_available:
        try:
            doc = fitz.open(str(pdf_path))
            for page_index, page in enumerate(doc, start=1):
                text = page.get_text() or ""
                text = text.strip()
                is_scanned = False
                
                # If page text is sparse (e.g. less than 40 chars) but has drawings/images
                if len(text) < 40:
                    pix = page.get_pixmap(dpi=150)
                    from PIL import Image
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    ocr_text = extract_text_from_image(img, lm_studio_url=lm_studio_url)
                    if ocr_text:
                        text = (text + "\n" + ocr_text).strip()
                        is_scanned = True

                if text:
                    pages.append(DocumentPage(
                        source=pdf_path.name,
                        source_path=str(pdf_path.resolve()),
                        page_number=page_index,
                        text=text,
                        source_tier=authority_tier,
                        is_scanned=is_scanned
                    ))
            doc.close()
            return pages
        except Exception as e:
            logger.warning(f"PyMuPDF processing error: {e}. Falling back to pypdf.")

    # Fallback to pypdf
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(pdf_path))
        for page_index, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(DocumentPage(
                    source=pdf_path.name,
                    source_path=str(pdf_path.resolve()),
                    page_number=page_index,
                    text=text,
                    source_tier=authority_tier,
                    is_scanned=False
                ))
    except Exception as e:
        logger.error(f"pypdf extraction failed for {pdf_path}: {e}")
        raise

    return pages
