"""
Local text embeddings generator using sentence-transformers (all-MiniLM-L6-v2).
Operates purely on CPU/GPU without consuming LLM VRAM or requiring cloud APIs.
Includes fallback support for LM Studio /v1/embeddings and TF-IDF.
"""
import logging
from typing import List, Union, Optional
import numpy as np

from config import DEFAULT_EMBEDDING_MODEL

logger = logging.getLogger(__name__)

_EMBED_MODEL = None


def get_embedding_model(model_name: str = DEFAULT_EMBEDDING_MODEL):
    """Lazily loads and caches the SentenceTransformer model."""
    global _EMBED_MODEL
    if _EMBED_MODEL is None:
        try:
            from sentence_transformers import SentenceTransformer
            # Device can be cpu to avoid competing with LM Studio for VRAM
            # Try offline local files first to avoid network delays
            try:
                _EMBED_MODEL = SentenceTransformer(model_name, device="cpu", local_files_only=True)
            except Exception:
                _EMBED_MODEL = SentenceTransformer(model_name, device="cpu")
            logger.info(f"Loaded local embedding model '{model_name}' on CPU.")
        except Exception as e:
            logger.warning(f"Could not load SentenceTransformer ('{model_name}'): {e}")
            _EMBED_MODEL = "FALLBACK"
    return _EMBED_MODEL


def embed_texts_local(texts: List[str], model_name: str = DEFAULT_EMBEDDING_MODEL) -> np.ndarray:
    """Computes vector embeddings for a list of texts using SentenceTransformers."""
    if not texts:
        return np.empty((0, 384))
    
    model = get_embedding_model(model_name)
    if model != "FALLBACK":
        embeddings = model.encode(texts, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False)
        return embeddings

    # Fallback to TF-IDF if sentence-transformers is unavailable
    return embed_texts_tfidf(texts)


def embed_query_local(query: str, model_name: str = DEFAULT_EMBEDDING_MODEL) -> np.ndarray:
    """Computes vector embedding for a single search/topic query."""
    vectors = embed_texts_local([query], model_name=model_name)
    return vectors[0]


def embed_texts_lm_studio(
    texts: List[str],
    lm_studio_url: Optional[str] = None,
    model: str = "text-embedding-nomic-embed-text-v1.5"
) -> Optional[np.ndarray]:
    """Queries LM Studio's /v1/embeddings endpoint if an embedding model is hosted there."""
    if not lm_studio_url:
        return None
    try:
        import httpx
        url = f"{lm_studio_url.rstrip('/')}/embeddings"
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, json={"model": model, "input": texts})
            if resp.status_code == 200:
                data = resp.json()
                raw_embeds = [item["embedding"] for item in data["data"]]
                arr = np.array(raw_embeds)
                # Normalize
                norms = np.linalg.norm(arr, axis=1, keepdims=True)
                norms[norms == 0] = 1e-10
                return arr / norms
    except Exception as e:
        logger.debug(f"LM Studio embedding query failed: {e}")
    return None


_TFIDF_VECTORIZER = None
_TFIDF_CORPUS_HASH = None


def embed_texts_tfidf(texts: List[str]) -> np.ndarray:
    """Lightweight fallback vectorizer using scikit-learn TfidfVectorizer."""
    global _TFIDF_VECTORIZER
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.preprocessing import normalize

    if _TFIDF_VECTORIZER is None:
        _TFIDF_VECTORIZER = TfidfVectorizer(max_features=384, stop_words="english")
        vecs = _TFIDF_VECTORIZER.fit_transform(texts)
    else:
        try:
            vecs = _TFIDF_VECTORIZER.transform(texts)
        except Exception:
            _TFIDF_VECTORIZER = TfidfVectorizer(max_features=384, stop_words="english")
            vecs = _TFIDF_VECTORIZER.fit_transform(texts)

    dense = vecs.toarray().astype(np.float32)
    return normalize(dense)
