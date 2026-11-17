import os
import pickle
import hashlib
from pathlib import Path
from typing import Union, List, Dict, Any, Optional

import numpy as np
from pypdf import PdfReader
from google import genai
from sklearn.metrics.pairwise import cosine_similarity

# Initialize the Gemini client lazily or from environment
client = None

def get_client() -> genai.Client:
    """Returns or initializes the Google GenAI client."""
    global client
    if client is None:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError(
                "GEMINI_API_KEY environment variable is not set.\n"
                "Please set it in your terminal before running:\n"
                "  export GEMINI_API_KEY='your-api-key'"
            )
        client = genai.Client(api_key=api_key)
    return client


# =====================================================================
# PHASE 1: MULTI-PDF PARSING & EXTRACTION
# =====================================================================

def extract_text_from_pdf(pdf_path: Union[str, Path]) -> str:
    """
    Reads a single local PDF file and extracts all raw text content page by page.
    Maintained for backwards compatibility.
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"Could not find a PDF file at: {pdf_path}")
        
    reader = PdfReader(str(pdf_path))
    full_text = []
    
    for page in reader.pages:
        text = page.extract_text()
        if text:
            full_text.append(text)
            
    return "\n".join(full_text)


def extract_pages_from_pdf(pdf_path: Union[str, Path]) -> List[Dict[str, Any]]:
    """
    Reads a single PDF file and extracts text page-by-page with provenance metadata.
    Returns:
        List of dicts: [{'source': filename, 'source_path': path, 'page': page_num, 'text': text}, ...]
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"Could not find PDF file at: {pdf_path}")

    reader = PdfReader(str(pdf_path))
    pages = []

    for page_num, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        text = text.strip()
        if text:
            pages.append({
                "source": pdf_path.name,
                "source_path": str(pdf_path.resolve()),
                "page": page_num,
                "text": text,
            })

    return pages


def load_multiple_pdfs(source: Union[str, Path, List[Union[str, Path]]]) -> List[Dict[str, Any]]:
    """
    Loads text and metadata from multiple PDFs.
    
    'source' can be:
      - A directory containing .pdf files (e.g., 'evidence/')
      - A single .pdf file path
      - A list of .pdf file paths
      - A glob pattern (e.g., 'evidence/*.pdf')
    """
    pdf_paths: List[Path] = []

    if isinstance(source, (list, tuple)):
        for item in source:
            p = Path(item)
            if p.is_dir():
                pdf_paths.extend(sorted(p.glob("*.pdf")))
            elif p.is_file() and p.suffix.lower() == ".pdf":
                pdf_paths.append(p)
    else:
        p = Path(source)
        if p.is_dir():
            pdf_paths = sorted(p.glob("*.pdf"))
        elif p.is_file() and p.suffix.lower() == ".pdf":
            pdf_paths = [p]
        else:
            # Check for glob pattern
            pdf_paths = sorted(Path(".").glob(str(source)))

    # Filter out potential Zone.Identifier artifacts and duplicate paths
    pdf_paths = [p for p in set(pdf_paths) if p.suffix.lower() == ".pdf" and ":Zone.Identifier" not in p.name]
    pdf_paths.sort()

    if not pdf_paths:
        raise FileNotFoundError(f"No valid PDF files found for source: '{source}'")

    print(f"\n[Phase 1] Found {len(pdf_paths)} PDF(s) to process:")
    all_pages: List[Dict[str, Any]] = []
    
    for path in pdf_paths:
        pages = extract_pages_from_pdf(path)
        print(f"  - {path.name}: {len(pages)} readable page(s)")
        all_pages.extend(pages)

    print(f"Total extracted pages across all documents: {len(all_pages)}")
    return all_pages


# =====================================================================
# PHASE 2: CHUNKING WITH METADATA
# =====================================================================

def chunk_text_by_character(text: str, chunk_size: int = 500, chunk_overlap: int = 100) -> List[str]:
    """Splits long extracted text strings into uniform, overlapping fragments."""
    chunks = []
    start = 0
    
    if len(text) <= chunk_size:
        return [text.strip()] if text.strip() else []
        
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        if chunk.strip():
            chunks.append(chunk.strip())
        start += (chunk_size - chunk_overlap)
        
    return chunks


def chunk_documents(
    pages: List[Dict[str, Any]], 
    chunk_size: int = 600, 
    chunk_overlap: int = 120
) -> List[Dict[str, Any]]:
    """
    Splits document pages into chunks while preserving source file and page metadata.
    Returns:
        List of dicts: [{'id': int, 'text': str, 'source': str, 'page': int, 'source_path': str}, ...]
    """
    chunks = []
    chunk_id = 0

    for page_info in pages:
        page_chunks = chunk_text_by_character(
            page_info["text"], 
            chunk_size=chunk_size, 
            chunk_overlap=chunk_overlap
        )
        for chunk_text in page_chunks:
            chunks.append({
                "id": chunk_id,
                "text": chunk_text,
                "source": page_info["source"],
                "source_path": page_info["source_path"],
                "page": page_info["page"]
            })
            chunk_id += 1

    return chunks


# =====================================================================
# PHASE 3: EMBEDDINGS & RETRIEVAL
# =====================================================================

def get_gemini_embedding(text: str, model: str = "gemini-embedding-001") -> List[float]:
    """Generates numerical vector embedding for a single text query."""
    client_instance = get_client()
    response = client_instance.models.embed_content(model=model, contents=text)
    return response.embeddings[0].values


def get_gemini_embeddings_batch(
    texts: List[str], 
    model: str = "gemini-embedding-001", 
    batch_size: int = 32
) -> List[List[float]]:
    """
    Generates numerical vector embeddings using Gemini in batches.
    Significantly faster and more quota-friendly for multiple documents.
    """
    client_instance = get_client()
    all_embeddings: List[List[float]] = []
    total_batches = (len(texts) + batch_size - 1) // batch_size

    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        batch_num = (i // batch_size) + 1
        print(f"  Batch {batch_num}/{total_batches} ({len(batch)} chunks)...")
        response = client_instance.models.embed_content(model=model, contents=batch)
        all_embeddings.extend([e.values for e in response.embeddings])

    return all_embeddings


def get_cache_signature(pages: List[Dict[str, Any]], chunk_size: int, chunk_overlap: int) -> str:
    """Computes a hash signature of the extracted pages and chunk parameters for cache validation."""
    hasher = hashlib.md5()
    hasher.update(f"{chunk_size}-{chunk_overlap}".encode())
    for p in pages:
        hasher.update(f"{p['source']}:{p['page']}:{len(p['text'])}".encode())
    return hasher.hexdigest()


def retrieve_relevant_context(
    user_query: str, 
    chunks: List[Dict[str, Any]], 
    embedded_chunks: Union[List[List[float]], np.ndarray],
    top_k: int = 3
) -> List[Dict[str, Any]]:
    """
    Finds the top-k chunks with the highest cosine similarity to the query across all documents.
    """
    query_vector = np.array(get_gemini_embedding(user_query)).reshape(1, -1)
    doc_vectors = np.array(embedded_chunks)
    
    similarities = cosine_similarity(query_vector, doc_vectors)[0]
    
    k = min(top_k, len(chunks))
    top_indices = np.argsort(similarities)[::-1][:k]
    
    results = []
    print(f"\n[Retrieval] Top {k} Evidence Chunks Found for: '{user_query}'")
    print("=" * 65)
    for rank, idx in enumerate(top_indices, start=1):
        score = float(similarities[idx])
        chunk = dict(chunks[idx])
        chunk["similarity"] = score
        # Flatten all consecutive line breaks and whitespace into a single line
        single_line_evidence = " ".join(chunk["text"].split())
        print(f"\n--- [Evidence #{rank}] Document: {chunk['source']} | Page: {chunk['page']} | Score: {score:.4f} ---")
        print(single_line_evidence)
        results.append(chunk)
    print("\n" + "=" * 65)
        
    return results


def format_context_for_prompt(retrieved_chunks: List[Dict[str, Any]]) -> str:
    """Formats retrieved chunks with provenance headers for the LLM."""
    formatted_blocks = []
    for i, chunk in enumerate(retrieved_chunks, start=1):
        header = f"[Document: {chunk['source']} | Page: {chunk['page']} | Match Rank: {i}]"
        clean_text = " ".join(chunk["text"].split())
        formatted_blocks.append(f"{header}\n{clean_text}")
    return "\n\n---\n\n".join(formatted_blocks)


# =====================================================================
# PHASE 4: PIPELINE & INTERACTIVE MULTI-QUERY SYSTEM
# =====================================================================

class PDFRAGSystem:
    """
    Manages loading, chunking, and embedding PDFs once, allowing multiple
    questions to be asked without re-ingesting or re-embedding documents.
    """
    def __init__(
        self,
        pdf_source: Union[str, Path, List[Union[str, Path]]] = "evidence",
        chunk_size: int = 600,
        chunk_overlap: int = 120,
        default_top_k: int = 4,
        use_cache: bool = True,
        cache_file: str = ".rag_cache.pkl"
    ):
        self.pdf_source = pdf_source
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.default_top_k = default_top_k
        self.use_cache = use_cache
        self.cache_file = cache_file
        
        self.pages: List[Dict[str, Any]] = []
        self.chunks: List[Dict[str, Any]] = []
        self.embedded_chunks: Any = None
        
        # Ingest and index documents once upon initialization
        self.build_index()

    def build_index(self):
        """Loads and indexes all documents from the source."""
        # 1. Parse all PDFs
        self.pages = load_multiple_pdfs(self.pdf_source)
        
        # 2. Chunk text
        print(f"\n[Phase 2] Chunking documents (chunk_size={self.chunk_size}, overlap={self.chunk_overlap})...")
        self.chunks = chunk_documents(self.pages, chunk_size=self.chunk_size, chunk_overlap=self.chunk_overlap)
        print(f"Generated {len(self.chunks)} total chunks across all PDFs.")
        
        # 3. Create or load embeddings
        cache_path = Path(self.cache_file)
        cache_sig = get_cache_signature(self.pages, self.chunk_size, self.chunk_overlap)
        
        if self.use_cache and cache_path.exists():
            try:
                with open(cache_path, "rb") as f:
                    cached_data = pickle.load(f)
                if cached_data.get("signature") == cache_sig:
                    print("\n[Phase 3] Loading embeddings from local cache...")
                    self.embedded_chunks = cached_data["embeddings"]
                    self.chunks = cached_data["chunks"]
            except Exception as e:
                print(f"Warning: Failed to read cache ({e}), re-embedding...")

        if self.embedded_chunks is None:
            print("\n[Phase 3] Generating embeddings via Gemini in batches...")
            chunk_texts = [c["text"] for c in self.chunks]
            self.embedded_chunks = get_gemini_embeddings_batch(chunk_texts, batch_size=32)
            
            if self.use_cache:
                try:
                    with open(cache_path, "wb") as f:
                        pickle.dump({
                            "signature": cache_sig,
                            "chunks": self.chunks,
                            "embeddings": self.embedded_chunks
                        }, f)
                    print(f"Cached {len(self.embedded_chunks)} chunk embeddings to '{self.cache_file}'.")
                except Exception as e:
                    print(f"Warning: Could not save cache ({e})")

        print("\n" + "=" * 65)
        print("✓ RAG Index ready! You can now query your documents.")
        print("=" * 65)

    def query(self, user_question: str, top_k: Optional[int] = None) -> str:
        """
        Retrieves context and queries Gemini for a single question using
        the already loaded and embedded documents.
        """
        k = top_k or self.default_top_k
        
        # 4. Retrieve Context
        retrieved_chunks = retrieve_relevant_context(
            user_query=user_question, 
            chunks=self.chunks, 
            embedded_chunks=self.embedded_chunks, 
            top_k=k
        )
        
        # 5. Ask Gemini
        formatted_context = format_context_for_prompt(retrieved_chunks)
        system_instruction = (
            "You are a precise technical and academic assistant. Answer the user question using ONLY "
            "the provided context from the documents. Always cite which document(s) and page number(s) "
            "your answer is based on. If the answer cannot be found in the provided context, "
            "reply with: 'Not found in the provided documents.'"
        )
        user_prompt = f"Context from documents:\n{formatted_context}\n\nQuestion: {user_question}\nAnswer:"
        
        print("\n[Phase 5] Querying Gemini LLM...")
        client_instance = get_client()
        response = client_instance.models.generate_content(
            model='gemini-3.6-flash',
            contents=user_prompt,
            config={'system_instruction': system_instruction, 'temperature': 0.0}
        )
        
        return response.text

    def interactive_session(self, top_k: Optional[int] = None):
        """
        Starts an interactive Q&A loop in the terminal.
        Allows asking repeated questions without re-running the ingestion or embedding pipeline.
        """
        print("\n" + "=" * 65)
        print("Interactive Multi-PDF Q&A Session")
        print("Type your question and press Enter.")
        print("Type 'exit', 'quit', or 'q' to stop.")
        print("=" * 65)

        while True:
            try:
                print()
                question = input("Ask a question: ").strip()
                if not question:
                    continue
                if question.lower() in ("exit", "quit", "q"):
                    print("Exiting Q&A session. Goodbye!")
                    break

                answer = self.query(question, top_k=top_k)
                print("\n" + "=" * 65)
                print("Gemini Answer:")
                print("=" * 65)
                print(answer)
                print("=" * 65)
            except (KeyboardInterrupt, EOFError):
                print("\nSession ended.")
                break
            except Exception as err:
                print(f"\nError answering question: {err}")


def run_pdf_rag_pipeline(
    pdf_source: Union[str, Path, List[Union[str, Path]]] = "evidence", 
    user_question: str = "What are the primary concepts covered across the documents?",
    top_k: int = 4,
    chunk_size: int = 600,
    chunk_overlap: int = 120,
    use_cache: bool = True,
    cache_file: str = ".rag_cache.pkl"
) -> str:
    """Helper function to run a single one-off query end-to-end."""
    rag_system = PDFRAGSystem(
        pdf_source=pdf_source,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        default_top_k=top_k,
        use_cache=use_cache,
        cache_file=cache_file
    )
    return rag_system.query(user_question, top_k=top_k)


# =====================================================================
# EXECUTION
# =====================================================================
if __name__ == "__main__":
    # Point to the directory containing your multiple PDFs (or a specific file/list of files)
    PDF_SOURCE = "evidence" 
    
    print("=" * 65)
    print("Multi-PDF RAG Pipeline")
    print("=" * 65)

    if not os.path.exists(PDF_SOURCE):
        print(f"Source path '{PDF_SOURCE}' was not found. Please verify the folder or file location.")
    else:
        try:
            # 1. Initialize and index the PDFs once
            rag = PDFRAGSystem(
                pdf_source=PDF_SOURCE, 
                default_top_k=2, 
                use_cache=True
            )
            
            # 2. Start the interactive loop for multiple questions
            rag.interactive_session()
            
        except ValueError as e:
            print(f"\nConfiguration error: {e}")

