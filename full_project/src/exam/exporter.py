"""
Exam Exporter module supporting printable student worksheets, answer keys,
Markdown, and JSON exports.
"""
import json
from typing import List
from src.exam.models import PracticeExam, PracticeQuestion, QuestionType
from src.utils.helpers import format_source_badge


def export_exam_to_markdown_student(exam: PracticeExam) -> str:
    """Generates a clean student practice sheet with questions and choices only."""
    lines = [
        f"# {exam.title}",
        f"**Date:** {exam.created_at} | **Questions:** {len(exam.questions)}",
        "---",
        ""
    ]

    for i, q in enumerate(exam.questions, start=1):
        lines.append(f"### Question {i} ({q.difficulty.value.capitalize()})")
        lines.append(f"{q.question}\n")

        if q.options:
            for opt in q.options:
                lines.append(f"- **{opt.key})** {opt.text}")
            lines.append("")
        else:
            lines.append("*Write your answer below:*\n\n____________________________________________________\n")

        lines.append("")

    return "\n".join(lines)


def export_exam_to_markdown_answer_key(exam: PracticeExam) -> str:
    """Generates the instructor answer key with detailed explanations and citations."""
    lines = [
        f"# Answer Key & Study Guide: {exam.title}",
        f"**Generated:** {exam.created_at} | **Model:** {exam.model_used}",
        "---",
        ""
    ]

    for i, q in enumerate(exam.questions, start=1):
        lines.append(f"### Question {i}: {q.question}")
        lines.append(f"- **Correct Answer:** `{q.correct_answer}`")
        if q.options:
            for opt in q.options:
                indicator = " [CORRECT]" if opt.key == q.correct_answer else ""
                lines.append(f"  - **{opt.key})** {opt.text}{indicator}")

        lines.append(f"- **Explanation:** {q.explanation}")
        page_str = f", Page/Slide {q.source_page}" if q.source_page else ""
        lines.append(f"- **Source Citation:** {q.source_doc}{page_str}")
        lines.append(f"- **Authority Level:** {format_source_badge(q.source_tier.value)}")
        lines.append("\n---\n")

    return "\n".join(lines)


def export_exam_to_html(exam: PracticeExam, include_answers: bool = False) -> str:
    """Generates clean HTML with print styling for printing to PDF from browser."""
    html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>{exam.title}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; line-height: 1.6; max-width: 800px; margin: 40px auto; padding: 0 20px; color: #333; }}
  h1 {{ border-bottom: 2px solid #2b6cb0; padding-bottom: 8px; color: #2b6cb0; }}
  .meta {{ color: #666; font-size: 0.9em; margin-bottom: 24px; }}
  .question-card {{ border: 1px solid #e2e8f0; border-radius: 8px; padding: 16px; margin-bottom: 20px; background: #fff; }}
  .q-header {{ font-weight: bold; font-size: 1.1em; margin-bottom: 10px; }}
  .opt-list {{ list-style-type: none; padding-left: 0; }}
  .opt-item {{ margin: 6px 0; padding: 6px 10px; border-radius: 4px; background: #f7fafc; }}
  .explanation-box {{ margin-top: 12px; padding: 10px; background: #ebf8ff; border-left: 4px solid #3182ce; font-size: 0.95em; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 0.8em; font-weight: 600; background: #edf2f7; color: #4a5568; }}
  @media print {{ body {{ max-width: 100%; margin: 20px; }} .question-card {{ break-inside: avoid; }} }}
</style>
</head>
<body>
<h1>{exam.title}</h1>
<div class="meta">Generated: {exam.created_at} | Questions: {len(exam.questions)}</div>
"""
    for i, q in enumerate(exam.questions, start=1):
        html += f"""<div class="question-card">
  <div class="q-header">Q{i}. {q.question} <span class="badge">{q.difficulty.value}</span></div>
"""
        if q.options:
            html += "<ul class=\"opt-list\">"
            for opt in q.options:
                is_correct = include_answers and (opt.key == q.correct_answer)
                style = "font-weight:bold; background:#e6fffa;" if is_correct else ""
                mark = " (Correct)" if is_correct else ""
                html += f"<li class=\"opt-item\" style=\"{style}\"><strong>{opt.key})</strong> {opt.text}{mark}</li>"
            html += "</ul>"
        else:
            html += "<p><em>Short Answer:</em> _________________________________________________</p>"

        if include_answers:
            page_info = f", Page {q.source_page}" if q.source_page else ""
            badge = format_source_badge(q.source_tier.value)
            html += f"""<div class="explanation-box">
  <strong>Correct Answer:</strong> {q.correct_answer}<br>
  <strong>Explanation:</strong> {q.explanation}<br>
  <strong>Source:</strong> {q.source_doc}{page_info} ({badge})
</div>"""

        html += "</div>"

    html += "</body></html>"
    return html


def export_exam_to_json(exam: PracticeExam) -> str:
    """Exports full exam model to JSON string."""
    return exam.model_dump_json(indent=2)

