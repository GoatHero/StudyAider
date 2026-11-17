"""
Text chunking module with recursive boundary splitting and metadata preservation.
"""
import re
from typing import List
from config import CHUNK_SIZE, CHUNK_OVERLAP
from src.exam.models import DocumentPage, DocumentChunk


def split_text_recursively(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP
) -> List[str]:
    """
    Splits text recursively by paragraphs, sentences, and words to avoid cutting
    words or thoughts abruptly.
    """
    if len(text) <= chunk_size:
        return [text.strip()] if text.strip() else []

    chunks = []
    # Split primarily on double linebreaks, then single linebreaks, then sentences
    paragraphs = re.split(r"(\n\n+)", text)
    
    current_chunk = ""
    for segment in paragraphs:
        if not segment.strip():
            continue
        
        # If adding segment fits in chunk_size
        if len(current_chunk) + len(segment) <= chunk_size:
            current_chunk = (current_chunk + " " + segment).strip() if current_chunk else segment.strip()
        else:
            if current_chunk:
                chunks.append(current_chunk)
            
            # If the segment itself is longer than chunk_size, split by sentences or characters
            if len(segment) > chunk_size:
                sentences = re.split(r"(?<=[.!?])\s+", segment)
                sub_chunk = ""
                for sent in sentences:
                    if len(sub_chunk) + len(sent) <= chunk_size:
                        sub_chunk = (sub_chunk + " " + sent).strip() if sub_chunk else sent.strip()
                    else:
                        if sub_chunk:
                            chunks.append(sub_chunk)
                        if len(sent) > chunk_size:
                            # Hard character slice with overlap
                            start = 0
                            while start < len(sent):
                                chunks.append(sent[start:start + chunk_size].strip())
                                start += max(1, chunk_size - chunk_overlap)
                            sub_chunk = ""
                        else:
                            sub_chunk = sent
                if sub_chunk:
                    current_chunk = sub_chunk
                else:
                    current_chunk = ""
            else:
                current_chunk = segment.strip()

    if current_chunk:
        chunks.append(current_chunk)

    return [c for c in chunks if c]


def chunk_pages(
    pages: List[DocumentPage],
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP
) -> List[DocumentChunk]:
    """
    Transforms a list of DocumentPages into DocumentChunks, carrying forward
    the document name, page number, and source authority tier.
    """
    chunks: List[DocumentChunk] = []
    chunk_id = 0

    for page in pages:
        text_slices = split_text_recursively(page.text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        for slice_text in text_slices:
            chunks.append(DocumentChunk(
                id=chunk_id,
                text=slice_text,
                source=page.source,
                source_path=page.source_path,
                page_number=page.page_number,
                source_tier=page.source_tier
            ))
            chunk_id += 1

    return chunks

