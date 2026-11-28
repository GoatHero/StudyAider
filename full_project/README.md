# StudyForge: Local RAG Practice Exam Generator

**StudyForge** is a privacy-first, local-AI application designed to turn your course materials—including **PDFs, PowerPoint slides, and photo/scan notes**—into high-yield practice exam questions using **LM Studio** and **Authority-Weighted Retrieval-Augmented Generation (RAG)**.

Optimized specifically for **lower-end local hardware** (4GB–6GB VRAM GPUs or 8GB–16GB RAM CPU systems) using **Qwen 2.5 3B Instruct**.

Made with AI assisted Code generation  
---

## Key Features

1. **Multi-Format Document Ingestion & Image-to-Text (OCR)**:
   - Digital PDFs and scanned textbook chapters (via PyMuPDF & fallback).
   - PowerPoint lecture slides (`.pptx`) extracting titles, bullet points, shape tables, and speaker notes.
   - Plain text notes and markdown summaries (`.txt`, `.md`).
   - Scanned and photographed notes (`.png`, `.jpg`, `.jpeg`, `.webp`) via image enhancement and OCR.
2. **Authority-Weighted Local RAG**:
   - Allows users to tag files as **[Professor / Instructor Material]** or **[Student / Peer Notes]**.
   - Applies an authority multiplier (default: **1.35x**) during semantic retrieval, ensuring professor definitions and lecture slides take precedence over student scratch notes while still using student notes when extra detail is needed.
   - Zero LLM VRAM overhead: embeddings are computed locally using `all-MiniLM-L6-v2` on CPU.
3. **Dual Generation Modes**:
3. **OpenAI Structured Outputs & Dual Generation Modes**:
   - **OpenAI Structured Outputs Enforcement**: Leverages LM Studio's grammar-constrained sampling (`beta.chat.completions.parse` with strict JSON schema) guaranteeing that every response adheres to strongly typed Pydantic models with zero format breakage.
   - **Targeted Topic Drill (On-Demand)**: Enter any concept (e.g. *"Hebbian learning"*, *"Retroactive interference"*) to generate instant targeted questions with deep explanations and citations.
   - **Comprehensive Practice Exam**: Generate multi-question practice exams across your entire study library with customizable question counts and difficulty levels (Easy, Medium, Hard).
4. **Interactive Exam Taking & Active Recall**:
   - Interactive quiz mode with instant scoring, topic feedback, and citations to exact document pages/slides.
   - Flashcard study mode with flip-card recall.
   - Export student worksheets and answer keys to printable HTML, Markdown, and JSON.

---

## Hardware & Model Guide (Lower-End Systems)

### Recommended Model: Qwen 2.5 3B Instruct (Q4_K_M)
- **Model GGUF**: `Qwen/Qwen2.5-3B-Instruct-GGUF` (select `qwen2.5-3b-instruct-q4_k_m.gguf`)
- **Memory Footprint**: **~2.2 GB VRAM** (leaves plenty of headroom on 4GB or 6GB GPUs like GTX 1650, RTX 3050, or RTX 4050).
- **Inference Speed**: ~40–60 tokens/second on GPU, ~10–15 tokens/second on CPU.
- **Why it's best**: Unrivaled reasoning scores in the 3B class, rigorous multiple-choice distractors, and strictly adheres to structured JSON schemas without extraneous preamble.

### Optimal LM Studio Settings:
1. **Context Length (`n_ctx`)**: Set to **`4096`** or **`8192`**. Do not use 32k or 128k on lower-end systems, as large KV caches consume excessive VRAM.
2. **GPU Offload**: Move slider to `Max` (all layers offloaded to GPU).
3. **Flash Attention**: Enable in server settings to reduce VRAM consumption by ~40%.
4. **Local Server Port**: `1234` (standard OpenAI endpoint: `http://localhost:1234/v1`).

---

## Getting Started

### 1. Prerequisites
- Python 3.10+ (Python 3.12 recommended)
- [LM Studio](https://lmstudio.ai/) running locally on port 1234

### 2. Setup Virtual Environment
```bash
cd full_project
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Start LM Studio Local Server
1. In LM Studio, search and download `Qwen/Qwen2.5-3B-Instruct-GGUF` (`qwen2.5-3b-instruct-q4_k_m.gguf`).
2. Load the model.
3. Switch to the **Local Server** tab in LM Studio.
4. Click **Start Server** on port `1234`.

### 4. Run the Web Application
```bash
streamlit run app.py
```
Open your browser to `http://localhost:8501`.

---

## Command-Line Interface (CLI)

The application also provides a full CLI for headless operations:

```bash
# Check LM Studio connectivity
python cli.py check-connection

# Ingest lecture slides as Professor Material
python cli.py ingest --path ../evidence/Memory.pdf --tier instructor

# Ingest student notes as Student Notes
python cli.py ingest --path ../evidence/Learning.pdf --tier student

# List all indexed materials in the RAG pool
python cli.py list-docs

# Generate a targeted practice question on demand
python cli.py drill --topic "Short Term Memory vs Working Memory" --count 1 --type mcq

# Generate a comprehensive 5-question practice exam and save to Markdown
python cli.py exam --count 5 --difficulty medium --output exam_practice.md
```

---

## Project Structure

```
full_project/
├── app.py                      # Main Streamlit web application
├── cli.py                      # Command-line interface
├── config.py                   # Central settings, paths, and authority weights
├── requirements.txt            # Pinned dependencies
├── README.md                   # System documentation
├── src/
│   ├── ingestion/
│   │   ├── document_parser.py  # Dispatcher routing PDFs, PPTX, and image scans
│   │   ├── pdf_loader.py       # Digital text & scanned page extraction
│   │   ├── slide_loader.py     # PowerPoint (.pptx) parser
│   │   └── image_ocr.py        # Image OCR (Tesseract / Vision fallback)
│   ├── rag/
│   │   ├── chunker.py          # Boundary-aware recursive chunker
│   │   ├── embeddings.py       # Local SentenceTransformer embeddings
│   │   └── vector_store.py     # SQLite + NumPy index with authority weighting
│   ├── llm/
│   │   ├── client.py           # OpenAI-compatible LM Studio API client
│   │   ├── prompts.py          # Grounded prompts for exams and topic drills
│   │   └── parser.py           # Resilient JSON schema parser
│   ├── exam/
│   │   ├── models.py           # Pydantic data schemas
│   │   ├── generator.py        # Exam & topic drill orchestrator
│   │   └── exporter.py         # Markdown, HTML, and JSON exporters
│   └── utils/
│       └── helpers.py          # Normalization, hashing, and badge formatting
└── data/                       # Local database, uploads, and vector cache
```

