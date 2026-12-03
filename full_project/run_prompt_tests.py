"""
Automated end-to-end prompt test runner for StudyAider.

Parses test scenarios from test_prompts.txt, ingests the corresponding evidence
subsets into isolated temporary VectorStore databases, invokes the exact same
backend pipeline (ExamOrchestrator + LMStudioClient) as app.py and cli.py,
and saves structured JSON and Markdown reports.
"""
import argparse
import json
import re
import sys
import tempfile
import time
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

# Add full_project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PROJECT_ROOT.parent
sys.path.insert(0, str(PROJECT_ROOT))

from config import DEFAULT_LM_STUDIO_URL, AUTHORITY_WEIGHTS
from src.exam.models import AuthorityTier, PracticeExam, PracticeQuestion
from src.exam.generator import ExamOrchestrator
from src.ingestion.document_parser import load_document, load_directory
from src.llm.client import LMStudioClient
from src.rag.chunker import chunk_pages
from src.rag.vector_store import VectorStore


SCOPE_EVIDENCE_MAP: Dict[str, Path] = {
    "biology": REPO_ROOT / "evidence" / "OriginOfLife.txt",
    "psychology": REPO_ROOT / "evidence" / "Psychology",
    "banking": REPO_ROOT / "evidence" / "Money & Banking",
    "multi": REPO_ROOT / "evidence",
}


@dataclass
class PromptTestCase:
    """Represents a single parsed test scenario from test_prompts.txt."""
    id: int
    scope: str
    category: str
    mode: str  # "exam" or "drill"
    header: str
    prompt: str
    question_count: int


def _detect_scope(line_lower: str) -> Optional[str]:
    if "multi note" in line_lower:
        return "multi"
    if "biology" in line_lower:
        return "biology"
    if "psychology" in line_lower:
        return "psychology"
    if "banking" in line_lower:
        return "banking"
    return None


def _is_header_line(line: str) -> bool:
    low = line.lower()
    has_scope = _detect_scope(low) is not None
    has_type = any(kw in low for kw in ("exam generation", "question generation", "poorly"))
    return has_scope and has_type


def _classify_header(header: str) -> tuple[str, str, str]:
    low = header.lower()
    scope = _detect_scope(low) or "multi"
    if "exam generation" in low:
        return scope, "exam_generation", "exam"
    if "unsupportable" in low or "irrelevant" in low:
        return scope, "irrelevant_or_unsupportable", "drill"
    if "poorly" in low:
        return scope, "poorly_phrased", "drill"
    return scope, "targeted_topic", "drill"


def parse_test_prompts(prompts_path: Path, default_exam_count: int = 5) -> List[PromptTestCase]:
    """Parses test_prompts.txt into structured PromptTestCase entries."""
    lines = [ln.strip() for ln in prompts_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    cases: List[PromptTestCase] = []
    idx = 0

    while idx < len(lines):
        line = lines[idx]
        if not _is_header_line(line):
            idx += 1
            continue

        scope, category, mode = _classify_header(line)
        detail = ""
        if idx + 1 < len(lines) and not _is_header_line(lines[idx + 1]):
            detail = lines[idx + 1]
            idx += 2
        else:
            idx += 1

        if mode == "exam":
            count_match = re.search(r"(\d+)\s+question", detail.lower())
            q_count = int(count_match.group(1)) if count_match else default_exam_count
            prompt_text = detail or f"Comprehensive {q_count}-question exam ({scope})"
        else:
            q_count = 1
            prompt_text = detail

        cases.append(PromptTestCase(
            id=len(cases) + 1,
            scope=scope,
            category=category,
            mode=mode,
            header=line,
            prompt=prompt_text,
            question_count=q_count,
        ))

    return cases


def ingest_scope(scope: str, db_path: Path, tier: AuthorityTier = AuthorityTier.INSTRUCTOR) -> Dict[str, Any]:
    """
    Ingests the evidence path for a given scope using the standard pipeline
    (load_document/load_directory -> chunk_pages -> VectorStore).
    """
    target_path = SCOPE_EVIDENCE_MAP[scope]
    if not target_path.exists():
        raise FileNotFoundError(f"Evidence path not found for scope '{scope}': {target_path}")

    start = time.perf_counter()
    store = VectorStore(db_path=db_path)

    if target_path.is_file():
        pages = load_document(target_path, authority_tier=tier)
        chunks = chunk_pages(pages)
        store.add_documents_and_chunks(chunks, target_path.name, str(target_path), tier, len(pages))
        file_count = 1
        total_chunks = len(chunks)
    else:
        pages = load_directory(target_path, default_tier=tier, recursive=(scope == "multi"))
        by_source: Dict[str, list] = {}
        for p in pages:
            by_source.setdefault(p.source, []).append(p)
        total_chunks = 0
        for src_name, src_pages in by_source.items():
            src_chunks = chunk_pages(src_pages)
            store.add_documents_and_chunks(src_chunks, src_name, src_pages[0].source_path, tier, len(src_pages))
            total_chunks += len(src_chunks)
        file_count = len(by_source)

    elapsed = round(time.perf_counter() - start, 2)
    return {
        "scope": scope,
        "evidence_path": str(target_path),
        "files_ingested": file_count,
        "total_pages": len(pages),
        "total_chunks": total_chunks,
        "ingestion_seconds": elapsed,
        "db_path": str(db_path),
    }


def run_single_test(
    case: PromptTestCase,
    orchestrator: ExamOrchestrator,
    model_name: Optional[str],
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Executes one test case through ExamOrchestrator (or dry-run check) and captures results."""
    start = time.perf_counter()
    result: Dict[str, Any] = {
        "test_case": asdict(case),
        "status": "PASS",
        "latency_seconds": 0.0,
        "questions": [],
        "exam_title": None,
        "error": None,
    }

    try:
        if dry_run:
            # Verify vector store readiness without invoking LM Studio
            if case.mode == "exam":
                chunks = orchestrator.vector_store.get_all_chunks()
                result["dry_run_chunks_available"] = len(chunks)
            else:
                chunks = orchestrator.vector_store.search(
                    query=case.prompt,
                    top_k=4,
                    instructor_boost=AUTHORITY_WEIGHTS["instructor"],
                )
                result["dry_run_top_sources"] = [
                    {"source": c.source, "page": c.page_number, "score": round(c.weighted_score or 0.0, 4)}
                    for c in chunks
                ]
        elif case.mode == "exam":
            exam_title = f"Test {case.id}: {case.scope.title()} Practice Exam"
            exam: PracticeExam = orchestrator.generate_comprehensive_exam(
                count=case.question_count,
                difficulty="medium",
                exam_title=exam_title,
                model_name=model_name,
            )
            result["exam_title"] = exam.title
            result["questions"] = [q.model_dump(mode="json") for q in exam.questions]
        else:
            questions: List[PracticeQuestion] = orchestrator.generate_topic_questions(
                topic=case.prompt,
                question_type="mcq",
                difficulty="medium",
                count=case.question_count,
                model_name=model_name,
            )
            result["questions"] = [q.model_dump(mode="json") for q in questions]
    except Exception as exc:
        result["status"] = "ERROR"
        result["error"] = str(exc)

    result["latency_seconds"] = round(time.perf_counter() - start, 2)
    return result


def build_markdown_report(run_payload: Dict[str, Any]) -> str:
    """Formats the full test run payload into a readable Markdown report."""
    meta = run_payload["metadata"]
    lines = [
        "# StudyAider Prompt Test Run Report",
        "",
        f"- **Timestamp**: `{meta['timestamp']}`",
        f"- **LM Studio URL**: `{meta['lm_studio_url']}`",
        f"- **Model**: `{meta['model_used']}`",
        f"- **Dry Run**: `{meta['dry_run']}`",
        f"- **Total Tests**: `{meta['total_tests']}` | **Passed**: `{meta['passed']}` | **Errors**: `{meta['errors']}`",
        "",
        "## Scope Ingestion Summary",
        "",
        "| Scope | Files | Pages | Chunks | Ingestion Time (s) |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]

    for stats in run_payload["ingestion"].values():
        lines.append(
            f"| {stats['scope']} | {stats['files_ingested']} | {stats['total_pages']} | "
            f"{stats['total_chunks']} | {stats['ingestion_seconds']} |"
        )

    lines.extend([
        "",
        "## Test Results Overview",
        "",
        "| ID | Scope | Category | Mode | Prompt | Status | Questions | Latency (s) |",
        "| ---: | :--- | :--- | :--- | :--- | :--- | ---: | ---: |",
    ])

    for r in run_payload["results"]:
        tc = r["test_case"]
        q_len = len(r["questions"])
        lines.append(
            f"| {tc['id']} | {tc['scope']} | {tc['category']} | {tc['mode']} | "
            f"{tc['prompt']} | {r['status']} | {q_len} | {r['latency_seconds']} |"
        )

    lines.extend(["", "## Detailed Test Outputs", ""])

    for r in run_payload["results"]:
        tc = r["test_case"]
        lines.append(f"### Test {tc['id']}: {tc['header']}")
        lines.append(f"- **Scope**: `{tc['scope']}` | **Category**: `{tc['category']}` | **Mode**: `{tc['mode']}`")
        lines.append(f"- **Prompt**: `{tc['prompt']}`")
        lines.append(f"- **Status**: `{r['status']}` ({r['latency_seconds']}s)")

        if r["error"]:
            lines.append(f"- **Error**: `{r['error']}`")
        elif meta["dry_run"]:
            if "dry_run_chunks_available" in r:
                lines.append(f"- **Available Chunks**: `{r['dry_run_chunks_available']}`")
            if "dry_run_top_sources" in r:
                lines.append(f"- **Top Retrieved Sources**: `{json.dumps(r['dry_run_top_sources'])}`")
        else:
            for qi, q in enumerate(r["questions"], start=1):
                lines.append(f"\n**Question {qi}:** {q['question']}")
                if q.get("options"):
                    for opt in q["options"]:
                        lines.append(f"- {opt['key']}) {opt['text']}")
                lines.append(f"- **Correct Answer**: {q['correct_answer']}")
                lines.append(f"- **Explanation**: {q['explanation']}")
                lines.append(
                    f"- **Citation**: {q['source_doc']} (Page {q.get('source_page')}) [{q.get('source_tier')}]"
                )
        lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Run StudyAider end-to-end tests from test_prompts.txt")
    parser.add_argument("--prompts-file", default=str(REPO_ROOT / "test_prompts.txt"), help="Path to test_prompts.txt")
    parser.add_argument("--url", default=DEFAULT_LM_STUDIO_URL, help="LM Studio OpenAI-compatible base URL")
    parser.add_argument("--model", default=None, help="Optional LM Studio model ID override")
    parser.add_argument("--scope", choices=["all", "biology", "psychology", "banking", "multi"], default="all")
    parser.add_argument("--output-dir", default=str(PROJECT_ROOT / "test_results"), help="Directory to store outputs")
    parser.add_argument("--dry-run", action="store_true", help="Parse and ingest/retrieve without calling LM Studio")
    args = parser.parse_args()

    prompts_path = Path(args.prompts_file)
    all_cases = parse_test_prompts(prompts_path)
    cases = [c for c in all_cases if args.scope == "all" or c.scope == args.scope]

    if not cases:
        print(f"No test cases matched scope '{args.scope}' in {prompts_path}")
        sys.exit(1)

    llm = LMStudioClient(base_url=args.url)
    active_model = args.model or "dry-run"
    if not args.dry_run:
        if not args.url:
            print("[ERROR] No LM Studio URL provided. Pass --url http://<host>:<port>/v1 or set LM_STUDIO_URL.")
            sys.exit(1)
        conn = llm.check_connection()
        if not conn.get("connected") or not conn.get("has_model"):
            print(f"[ERROR] LM Studio connection check failed:\n{conn.get('message')}")
            sys.exit(1)
        active_model = args.model or conn.get("active_model")
        print(f"[OK] Connected to LM Studio at {llm.base_url} | Model: {active_model}")

    run_ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(args.output_dir) / run_ts
    out_dir.mkdir(parents=True, exist_ok=True)

    scopes_needed = sorted({c.scope for c in cases}, key=lambda s: ["biology", "psychology", "banking", "multi"].index(s))
    ingestion_stats: Dict[str, Dict[str, Any]] = {}
    results: List[Dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="studyaider_test_dbs_") as tmp_dir:
        stores: Dict[str, VectorStore] = {}
        for scope in scopes_needed:
            db_path = Path(tmp_dir) / f"{scope}.db"
            print(f"\n[INGEST] Scope '{scope}' -> {db_path.name}...")
            stats = ingest_scope(scope, db_path)
            ingestion_stats[scope] = stats
            stores[scope] = VectorStore(db_path=db_path)
            print(
                f"  Indexed {stats['files_ingested']} file(s), {stats['total_pages']} pages, "
                f"{stats['total_chunks']} chunks in {stats['ingestion_seconds']}s"
            )

        for case in cases:
            print(f"\n[TEST {case.id}/{len(cases)}] ({case.scope} | {case.mode}) {case.prompt}")
            orchestrator = ExamOrchestrator(vector_store=stores[case.scope], llm_client=llm)
            res = run_single_test(case, orchestrator, model_name=args.model, dry_run=args.dry_run)
            results.append(res)
            print(f"  -> {res['status']} ({res['latency_seconds']}s, {len(res['questions'])} question(s))")
            if res["error"]:
                print(f"     Error: {res['error']}")

    passed = sum(1 for r in results if r["status"] == "PASS")
    errors = sum(1 for r in results if r["status"] != "PASS")

    payload = {
        "metadata": {
            "timestamp": run_ts,
            "prompts_file": str(prompts_path),
            "lm_studio_url": llm.base_url,
            "model_used": active_model,
            "dry_run": args.dry_run,
            "total_tests": len(results),
            "passed": passed,
            "errors": errors,
        },
        "ingestion": ingestion_stats,
        "results": results,
    }

    json_path = out_dir / "results.json"
    md_path = out_dir / "report.md"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_path.write_text(build_markdown_report(payload), encoding="utf-8")

    print(f"\n=== Run Complete: {passed}/{len(results)} passed ===")
    print(f"JSON results: {json_path}")
    print(f"Markdown report: {md_path}")


if __name__ == "__main__":
    main()
