"""
Command-Line Interface (CLI) for StudyAider Practice Exam Generator.
"""
import sys
import argparse
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import DEFAULT_LM_STUDIO_URL, DEFAULT_MODEL_NAME, AUTHORITY_WEIGHTS
from src.exam.models import AuthorityTier
from src.ingestion.document_parser import load_document, load_directory
from src.rag.chunker import chunk_pages
from src.rag.vector_store import VectorStore
from src.llm.client import LMStudioClient
from src.exam.generator import ExamOrchestrator
from src.exam.exporter import export_exam_to_markdown_student, export_exam_to_markdown_answer_key, export_exam_to_json


def main():
    parser = argparse.ArgumentParser(description="StudyAider CLI: Local RAG Practice Exam Generator")
    parser.add_argument(
        "--url",
        default=DEFAULT_LM_STUDIO_URL,
        help="LM Studio OpenAI-compatible server URL (or set LM_STUDIO_URL env var)"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. Connection Check
    subparsers.add_parser("check-connection", help="Check LM Studio connectivity and active model")

    # 2. Ingest
    ingest_parser = subparsers.add_parser("ingest", help="Ingest documents into the RAG pool")
    ingest_parser.add_argument("--path", required=True, help="File or directory path to ingest")
    ingest_parser.add_argument("--tier", choices=["instructor", "student"], default="instructor", help="Source authority tier")

    # 3. List Docs
    subparsers.add_parser("list-docs", help="List all indexed documents in the RAG pool")

    # 4. Targeted Topic Drill
    drill_parser = subparsers.add_parser("drill", help="Generate targeted topic questions on demand")
    drill_parser.add_argument("--topic", required=True, help="Topic or concept to practice")
    drill_parser.add_argument("--count", type=int, default=1, help="Number of questions (default: 1)")
    drill_parser.add_argument("--type", choices=["mcq", "true_false", "short_answer"], default="mcq", help="Question format")
    drill_parser.add_argument("--difficulty", choices=["easy", "medium", "hard"], default="medium")

    # 5. Full Exam
    exam_parser = subparsers.add_parser("exam", help="Generate a comprehensive practice exam")
    exam_parser.add_argument("--title", default="Practice Exam", help="Exam title")
    exam_parser.add_argument("--count", type=int, default=5, help="Number of questions")
    exam_parser.add_argument("--difficulty", choices=["easy", "medium", "hard"], default="medium")
    exam_parser.add_argument("--output", help="Optional output path for markdown or JSON")

    args = parser.parse_args()
    store = VectorStore()
    llm = LMStudioClient(base_url=args.url)
    orchestrator = ExamOrchestrator(vector_store=store, llm_client=llm)

    if args.command == "check-connection":
        info = llm.check_connection()
        print("\n=== LM Studio Connection Status ===")
        print(f"Connected: {info['connected']}")
        print(f"Server URL: {info['base_url']}")
        if info["connected"]:
            print(f"Active Model: {info.get('active_model')}")
            print(f"Available Models: {', '.join(info.get('models', []))}")
        else:
            print(f"Message: {info.get('message')}")

    elif args.command == "ingest":
        target_path = Path(args.path)
        tier = AuthorityTier(args.tier)
        print(f"\nIngesting '{target_path}' as [{tier.value.upper()}]...")
        if target_path.is_file():
            pages = load_document(target_path, authority_tier=tier)
            chunks = chunk_pages(pages)
            store.add_documents_and_chunks(chunks, target_path.name, str(target_path), tier, len(pages))
            print(f"[OK] Indexed {len(pages)} page(s) and {len(chunks)} chunks.")
        elif target_path.is_dir():
            pages = load_directory(target_path, default_tier=tier)
            chunks = chunk_pages(pages)
            # Group by source
            by_source = {}
            for p in pages:
                by_source.setdefault(p.source, []).append(p)
            for src_name, src_pages in by_source.items():
                src_chunks = chunk_pages(src_pages)
                store.add_documents_and_chunks(src_chunks, src_name, src_pages[0].source_path, tier, len(src_pages))
            print(f"[OK] Indexed directory: {len(pages)} total pages across {len(by_source)} files.")

    elif args.command == "list-docs":
        sources = store.list_sources()
        print("\n=== Indexed Course Materials ===")
        if not sources:
            print("RAG pool is empty.")
        else:
            for s in sources:
                print(f"- {s['source_name']} [{s['source_tier'].upper()}] | {s['page_count']} pages | {s['chunk_count']} chunks | added {s['created_at']}")

    elif args.command == "drill":
        print(f"\nGenerating {args.count} question(s) for topic: '{args.topic}'...")
        questions = orchestrator.generate_topic_questions(
            topic=args.topic,
            question_type=args.type,
            difficulty=args.difficulty,
            count=args.count
        )
        for i, q in enumerate(questions, start=1):
            print(f"\n--- Question {i} ({q.difficulty.value.upper()}) ---")
            print(f"Q: {q.question}")
            if q.options:
                for opt in q.options:
                    print(f"  {opt.key}) {opt.text}")
            print(f"\nCorrect Answer: {q.correct_answer}")
            print(f"Explanation: {q.explanation}")
            print(f"Source: {q.source_doc} (Page {q.source_page}) [{q.source_tier.value.upper()}]")

    elif args.command == "exam":
        print(f"\nGenerating comprehensive exam '{args.title}' ({args.count} questions)...")
        exam = orchestrator.generate_comprehensive_exam(
            count=args.count,
            difficulty=args.difficulty,
            exam_title=args.title
        )
        print(f"\nGenerated {len(exam.questions)} questions successfully!")
        if args.output:
            out_p = Path(args.output)
            if out_p.suffix == ".json":
                out_p.write_text(export_exam_to_json(exam))
            else:
                md = export_exam_to_markdown_student(exam) + "\n\n" + export_exam_to_markdown_answer_key(exam)
                out_p.write_text(md)
            print(f"Saved exam to {out_p}")
        else:
            for i, q in enumerate(exam.questions, start=1):
                print(f"\nQ{i}: {q.question}")
                if q.options:
                    for opt in q.options:
                        print(f"  {opt.key}) {opt.text}")
                print(f"Answer: {q.correct_answer}")


if __name__ == "__main__":
    main()

