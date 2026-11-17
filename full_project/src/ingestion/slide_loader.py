"""
PowerPoint presentation (.pptx) extraction module.
Extracts slide titles, shape text frames, bullet points, tables, and speaker notes.
"""
import logging
from pathlib import Path
from typing import List, Union

from src.exam.models import DocumentPage, AuthorityTier

logger = logging.getLogger(__name__)


def extract_pages_from_pptx(
    pptx_path: Union[str, Path],
    authority_tier: AuthorityTier = AuthorityTier.INSTRUCTOR
) -> List[DocumentPage]:
    """
    Parses a PowerPoint presentation (.pptx) and converts each slide
    into a DocumentPage with slide number provenance.
    """
    pptx_path = Path(pptx_path)
    if not pptx_path.exists():
        raise FileNotFoundError(f"PowerPoint file not found: {pptx_path}")

    from pptx import Presentation

    pages: List[DocumentPage] = []
    prs = Presentation(str(pptx_path))

    for slide_idx, slide in enumerate(prs.slides, start=1):
        slide_text_elements = []
        slide_title = ""

        # 1. Extract slide title if available
        if slide.shapes.title and slide.shapes.title.text:
            slide_title = slide.shapes.title.text.strip()
            slide_text_elements.append(f"Slide Title: {slide_title}")

        # 2. Extract text from all shapes and tables
        for shape in slide.shapes:
            if shape == slide.shapes.title:
                continue
            
            # Text frames
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    line = paragraph.text.strip()
                    if line:
                        slide_text_elements.append(line)
            
            # Tables
            if shape.has_table:
                for row in shape.table.rows:
                    row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if row_cells:
                        slide_text_elements.append(" | ".join(row_cells))

        # 3. Extract speaker notes
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                slide_text_elements.append(f"Speaker Notes: {notes}")

        combined_text = "\n".join(slide_text_elements).strip()
        if combined_text:
            pages.append(DocumentPage(
                source=pptx_path.name,
                source_path=str(pptx_path.resolve()),
                page_number=slide_idx,
                text=combined_text,
                source_tier=authority_tier,
                is_scanned=False,
                metadata={"title": slide_title}
            ))

    return pages

