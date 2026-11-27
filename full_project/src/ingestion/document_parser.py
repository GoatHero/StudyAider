"""
Unified document ingestion dispatcher routing PDFs, PowerPoint slides, and image scans.
"""
import logging
from pathlib import Path
from typing import List, Union, Optional

from config import PDF_EXTENSIONS, SLIDE_EXTENSIONS, IMAGE_EXTENSIONS, TEXT_EXTENSIONS
from src.exam.models import DocumentPage, AuthorityTier
from src.ingestion.pdf_loader import extract_pages_from_pdf
from src.ingestion.slide_loader import extract_pages_from_pptx
from src.ingestion.image_ocr import extract_text_from_image

logger = logging.getLogger(__name__)


def load_document(
    file_path: Union[str, Path],
    authority_tier: AuthorityTier = AuthorityTier.INSTRUCTOR,
    lm_studio_url: Optional[str] = None
) -> List[DocumentPage]:
    """
    Parses a single file (PDF, PPTX, Image scan, or Text note) into a list of DocumentPages
    with source authority annotations.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File does not exist: {path}")

    suffix = path.suffix.lower()

    if suffix in PDF_EXTENSIONS:
        return extract_pages_from_pdf(path, authority_tier=authority_tier, lm_studio_url=lm_studio_url)
    
    elif suffix in SLIDE_EXTENSIONS:
        return extract_pages_from_pptx(path, authority_tier=authority_tier)

    elif suffix in TEXT_EXTENSIONS:
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            content = path.read_text(encoding="latin-1", errors="replace")
        return [
            DocumentPage(
                source=path.name,
                source_path=str(path.resolve()),
                page_number=1,
                text=content.strip(),
                source_tier=authority_tier,
                is_scanned=False
            )
        ]
    
    elif suffix in IMAGE_EXTENSIONS:
        text = extract_text_from_image(path, lm_studio_url=lm_studio_url)
        if not text:
            text = f"[Image scan: {path.name} - Note: No text could be automatically detected via OCR]"
        return [
            DocumentPage(
                source=path.name,
                source_path=str(path.resolve()),
                page_number=1,
                text=text,
                source_tier=authority_tier,
                is_scanned=True
            )
        ]
    
    else:
        raise ValueError(
            f"Unsupported file extension '{suffix}'. Supported formats: "
            f"PDF ({', '.join(sorted(PDF_EXTENSIONS))}), Slides ({', '.join(sorted(SLIDE_EXTENSIONS))}), "
            f"Text Notes ({', '.join(sorted(TEXT_EXTENSIONS))}), Images ({', '.join(sorted(IMAGE_EXTENSIONS))})"
        )


def load_directory(
    directory_path: Union[str, Path],
    default_tier: AuthorityTier = AuthorityTier.INSTRUCTOR,
    lm_studio_url: Optional[str] = None,
    recursive: bool = False
) -> List[DocumentPage]:
    """
    Loads all supported documents from a directory.
    """
    dir_path = Path(directory_path)
    if not dir_path.is_dir():
        raise NotADirectoryError(f"Directory not found: {dir_path}")

    all_pages: List[DocumentPage] = []
    entries = dir_path.rglob("*") if recursive else dir_path.iterdir()
    supported_files = sorted([
        f for f in entries
        if f.is_file() and f.suffix.lower() in (PDF_EXTENSIONS | SLIDE_EXTENSIONS | IMAGE_EXTENSIONS | TEXT_EXTENSIONS)
        and not f.name.startswith(".") and ":Zone.Identifier" not in f.name
    ])

    for file_path in supported_files:
        try:
            pages = load_document(file_path, authority_tier=default_tier, lm_studio_url=lm_studio_url)
            all_pages.extend(pages)
        except Exception as e:
            logger.error(f"Error loading {file_path.name}: {e}")

    return all_pages

