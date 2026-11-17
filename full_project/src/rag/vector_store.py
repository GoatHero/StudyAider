"""
Persistent Vector Store using SQLite and NumPy.
Implements Source Authority Re-ranking:
  final_score = cosine_similarity * authority_weight
Ensuring professor/instructor materials are prioritized over student notes.
"""
import sqlite3
import pickle
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Union
import numpy as np

from config import DB_PATH, AUTHORITY_WEIGHTS, DEFAULT_TOP_K
from src.exam.models import DocumentChunk, AuthorityTier
from src.rag.embeddings import embed_texts_local, embed_query_local

logger = logging.getLogger(__name__)


class VectorStore:
    """
    Manages embedding storage and authority-weighted similarity search.
    """
    def __init__(self, db_path: Union[str, Path] = DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sources (
                    source_name TEXT PRIMARY KEY,
                    source_path TEXT,
                    source_tier TEXT,
                    page_count INTEGER,
                    chunk_count INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_name TEXT,
                    source_path TEXT,
                    page_number INTEGER,
                    source_tier TEXT,
                    chunk_text TEXT,
                    embedding BLOB,
                    FOREIGN KEY (source_name) REFERENCES sources (source_name) ON DELETE CASCADE
                )
            """)
            conn.commit()

    def add_documents_and_chunks(
        self,
        chunks: List[DocumentChunk],
        source_name: str,
        source_path: str,
        source_tier: AuthorityTier,
        page_count: int
    ):
        """
        Embeds and stores chunks for a document. Replaces existing entries for the same source.
        """
        if not chunks:
            return

        # Delete existing entries for this source if present
        self.delete_source(source_name)

        # Generate embeddings
        texts = [c.text for c in chunks]
        embeddings = embed_texts_local(texts)

        with self._get_connection() as conn:
            # Insert source record
            conn.execute(
                """
                INSERT OR REPLACE INTO sources (source_name, source_path, source_tier, page_count, chunk_count)
                VALUES (?, ?, ?, ?, ?)
                """,
                (source_name, source_path, source_tier.value, page_count, len(chunks))
            )

            # Insert chunks with serialized embedding arrays
            chunk_rows = []
            for i, chunk in enumerate(chunks):
                emb_blob = pickle.dumps(embeddings[i].astype(np.float32))
                chunk_rows.append((
                    chunk.source,
                    chunk.source_path,
                    chunk.page_number,
                    chunk.source_tier.value,
                    chunk.text,
                    emb_blob
                ))

            conn.executemany(
                """
                INSERT INTO chunks (source_name, source_path, page_number, source_tier, chunk_text, embedding)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                chunk_rows
            )
            conn.commit()
            logger.info(f"Successfully stored {len(chunks)} chunks for '{source_name}'.")

    def search(
        self,
        query: str,
        top_k: int = DEFAULT_TOP_K,
        instructor_boost: float = AUTHORITY_WEIGHTS["instructor"],
        source_filter: Optional[str] = None
    ) -> List[DocumentChunk]:
        """
        Retrieves top_k chunks for a query using authority-weighted similarity scoring:
          weighted_score = cosine_similarity * (instructor_boost if tier == 'instructor' else 1.0)
        """
        query_vec = embed_query_local(query)
        if query_vec is None or len(query_vec) == 0:
            return []

        with self._get_connection() as conn:
            if source_filter:
                cursor = conn.execute(
                    "SELECT id, source_name, source_path, page_number, source_tier, chunk_text, embedding "
                    "FROM chunks WHERE source_name = ?",
                    (source_filter,)
                )
            else:
                cursor = conn.execute(
                    "SELECT id, source_name, source_path, page_number, source_tier, chunk_text, embedding "
                    "FROM chunks"
                )
            rows = cursor.fetchall()

        if not rows:
            return []

        # Reconstruct vectors and metadata
        chunk_objects = []
        vectors = []
        tiers = []

        for row in rows:
            vec = pickle.loads(row["embedding"])
            vectors.append(vec)
            tiers.append(row["source_tier"])
            chunk_objects.append(DocumentChunk(
                id=row["id"],
                source=row["source_name"],
                source_path=row["source_path"],
                page_number=row["page_number"],
                source_tier=AuthorityTier(row["source_tier"]),
                text=row["chunk_text"]
            ))

        doc_matrix = np.array(vectors)  # Shape [N, D]
        # Cosine similarities (normalized vectors -> dot product)
        similarities = np.dot(doc_matrix, query_vec)

        # Apply Authority Weighting
        scored_results = []
        for i, chunk in enumerate(chunk_objects):
            base_sim = float(similarities[i])
            multiplier = instructor_boost if chunk.source_tier == AuthorityTier.INSTRUCTOR else 1.00
            weighted_score = base_sim * multiplier
            
            chunk.similarity = base_sim
            chunk.weighted_score = weighted_score
            scored_results.append(chunk)

        # Sort descending by weighted_score
        scored_results.sort(key=lambda c: c.weighted_score or 0.0, reverse=True)
        return scored_results[:top_k]

    def get_all_chunks(self, source_filter: Optional[str] = None) -> List[DocumentChunk]:
        """Returns all chunks in the pool, optionally filtered by source."""
        with self._get_connection() as conn:
            if source_filter:
                cursor = conn.execute(
                    "SELECT id, source_name, source_path, page_number, source_tier, chunk_text FROM chunks WHERE source_name = ?",
                    (source_filter,)
                )
            else:
                cursor = conn.execute(
                    "SELECT id, source_name, source_path, page_number, source_tier, chunk_text FROM chunks"
                )
            rows = cursor.fetchall()

        return [
            DocumentChunk(
                id=row["id"],
                source=row["source_name"],
                source_path=row["source_path"],
                page_number=row["page_number"],
                source_tier=AuthorityTier(row["source_tier"]),
                text=row["chunk_text"]
            )
            for row in rows
        ]

    def list_sources(self) -> List[Dict[str, Any]]:
        """Returns metadata for all indexed documents."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT source_name, source_path, source_tier, page_count, chunk_count, created_at FROM sources ORDER BY created_at DESC"
            )
            return [dict(row) for row in cursor.fetchall()]

    def delete_source(self, source_name: str):
        """Deletes a source and its associated chunks."""
        with self._get_connection() as conn:
            conn.execute("DELETE FROM chunks WHERE source_name = ?", (source_name,))
            conn.execute("DELETE FROM sources WHERE source_name = ?", (source_name,))
            conn.commit()

    def clear(self):
        """Empties the entire database."""
        with self._get_connection() as conn:
            conn.execute("DELETE FROM chunks")
            conn.execute("DELETE FROM sources")
            conn.commit()

