"""
StudyAider: Local RAG Practice Exam Generator
Powered by LM Studio & Authority-Weighted RAG.
"""
import os
import shutil
from pathlib import Path
from datetime import datetime
import streamlit as st

from config import (
    DEFAULT_LM_STUDIO_URL, DEFAULT_MODEL_NAME, RECOMMENDED_MODELS,
    AUTHORITY_WEIGHTS, UPLOADS_DIR, ALLOWED_EXTENSIONS
)
from src.exam.models import AuthorityTier, QuestionType, DifficultyLevel
from src.ingestion.document_parser import load_document
from src.rag.chunker import chunk_pages
from src.rag.vector_store import VectorStore
from src.llm.client import LMStudioClient
from src.exam.generator import ExamOrchestrator
from src.exam.exporter import (
    export_exam_to_markdown_student,
    export_exam_to_markdown_answer_key,
    export_exam_to_html,
    export_exam_to_json
)
from src.utils.helpers import format_source_badge

# Page Configuration
st.set_page_config(
    page_title="StudyAider | Local RAG Practice Exam Generator",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for polished academic UI
st.markdown("""
<style>
    .main-header { font-size: 2.2rem; font-weight: 800; color: #1e3a8a; margin-bottom: 0.2rem; }
    .sub-header { font-size: 1.05rem; color: #4b5563; margin-bottom: 1.5rem; }
    .status-badge-green { background-color: #dcfce7; color: #15803d; padding: 4px 10px; border-radius: 9999px; font-weight: 600; font-size: 0.85rem; }
    .status-badge-red { background-color: #fee2e2; color: #b91c1c; padding: 4px 10px; border-radius: 9999px; font-weight: 600; font-size: 0.85rem; }
    .card-box { border: 1px solid #e5e7eb; border-radius: 10px; padding: 18px; margin-bottom: 16px; background-color: #ffffff; }
    .citation-box { background-color: #f0fdf4; border-left: 4px solid #22c55e; padding: 10px 14px; border-radius: 4px; margin-top: 10px; font-size: 0.9rem; }
    .citation-student { background-color: #f8fafc; border-left: 4px solid #94a3b8; padding: 10px 14px; border-radius: 4px; margin-top: 10px; font-size: 0.9rem; }
</style>
""", unsafe_allow_html=True)

# Initialize Session State
if "vector_store" not in st.session_state:
    st.session_state.vector_store = VectorStore()
if "current_exam" not in st.session_state:
    st.session_state.current_exam = None
if "exam_results" not in st.session_state:
    st.session_state.exam_results = None
if "topic_questions" not in st.session_state:
    st.session_state.topic_questions = []
if "flashcard_idx" not in st.session_state:
    st.session_state.flashcard_idx = 0

vector_store = st.session_state.vector_store

# =====================================================================
# SIDEBAR: LM Studio Connection & Hardware Optimization
# =====================================================================
with st.sidebar:
    st.title("StudyAider")
    st.caption("Local Exam Generator & RAG System")
    st.divider()

    st.subheader("LM Studio Connection")
    lm_url = st.text_input(
        "Server Base URL",
        value=DEFAULT_LM_STUDIO_URL,
        placeholder="http://<host>:1234/v1"
    )
    llm_client = LMStudioClient(base_url=lm_url)

    # Check connection
    if not lm_url.strip():
        st.info("Enter your LM Studio Server Base URL above (e.g. `http://<host>:1234/v1`).")
    else:
        conn_info = llm_client.check_connection()
        if conn_info["connected"]:
            if conn_info.get("has_model"):
                active_model = conn_info.get("active_model", "Unknown")
                st.markdown(f'<span class="status-badge-green">Connected</span>', unsafe_allow_html=True)
                st.write(f"**Loaded Model:** `{active_model}`")
            else:
                st.markdown(
                    '<span style="background-color: #fef3c7; color: #b45309; padding: 4px 10px; border-radius: 9999px; font-weight: 600; font-size: 0.85rem;">[!] No Model Loaded</span>',
                    unsafe_allow_html=True
                )
                st.warning(
                    "LM Studio local server is online, but **no model is loaded into memory**.\n\n"
                    "**Action required:**\n"
                    "1. Go to LM Studio.\n"
                    "2. Click the top dropdown or search tab, and **load an Instruct LLM**.\n"
                    "3. Once loaded, refresh or generate questions."
                )
        else:
            st.markdown(f'<span class="status-badge-red">Disconnected</span>', unsafe_allow_html=True)
            st.warning(
                "LM Studio local server is unreachable.\n\n"
                "**Steps to start:**\n"
                "1. Open LM Studio.\n"
                "2. Load a local **Instruct LLM**.\n"
                "3. Go to the **Local Server** tab and click **Start Server**."
            )

    st.divider()
    st.subheader("Authority Weighting")
    instructor_boost = st.slider(
        "Professor Priority Multiplier",
        min_value=1.0,
        max_value=2.0,
        value=1.35,
        step=0.05,
        help="Higher values prioritize professor slides and textbook chapters over student notes during question generation."
    )

    with st.expander("Low-End System Tips"):
        st.markdown("""
        **Optimal Settings in LM Studio for 4GB-6GB VRAM:**
        - **Model**: Any 3B Instruct `Q4_K_M` GGUF model
        - **VRAM Footprint**: ~2.0–2.4 GB
        - **GPU Offload**: Offload all layers to GPU (`Max`)
        - **Context Window (`n_ctx`)**: Set to **`4096`**
        - **Flash Attention**: Checked (reduces VRAM)
        """)

# Initialize Orchestrator
orchestrator = ExamOrchestrator(vector_store=vector_store, llm_client=llm_client)

# Main Page Header
st.markdown('<div class="main-header">StudyAider: Practice Exam Generator</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">Generate realistic, source-grounded practice exam questions from your course slides, textbooks, and notes using local AI.</div>', unsafe_allow_html=True)

# Tabs
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "Document Pool & Authority",
    "Targeted Topic Drill",
    "Comprehensive Practice Exam",
    "Flashcard Study Mode",
    "Export & Print"
])

# =====================================================================
# TAB 1: DOCUMENT POOL & EVIDENCE INGESTION
# =====================================================================
with tab1:
    st.header("Document Library & Authority Tiers")
    st.write("Upload lecture slides (`.pptx`), textbooks or readings (`.pdf`), text notes (`.txt`, `.md`), and handwritten or photo notes (`.png`, `.jpg`).")

    col_up1, col_up2 = st.columns([2, 1])
    with col_up1:
        uploaded_files = st.file_uploader(
            "Upload Course Materials",
            type=["pdf", "pptx", "ppt", "png", "jpg", "jpeg", "webp", "txt", "md"],
            accept_multiple_files=True
        )
    with col_up2:
        selected_tier = st.selectbox(
            "Designate Source Authority:",
            options=["Professor / Instructor Material", "Student / Peer Notes"],
            help="Professor materials are weighted higher (1.35x) during retrieval."
        )
        tier_enum = AuthorityTier.INSTRUCTOR if "Professor" in selected_tier else AuthorityTier.STUDENT
        ingest_btn = st.button("Add Files to RAG Pool", type="primary", use_container_width=True)

    if ingest_btn and uploaded_files:
        progress_bar = st.progress(0)
        total_files = len(uploaded_files)

        for idx, file in enumerate(uploaded_files, start=1):
            save_path = UPLOADS_DIR / file.name
            with open(save_path, "wb") as f:
                f.write(file.getbuffer())

            with st.spinner(f"Ingesting & extracting '{file.name}' ({idx}/{total_files})..."):
                try:
                    pages = load_document(save_path, authority_tier=tier_enum, lm_studio_url=lm_url)
                    chunks = chunk_pages(pages)
                    vector_store.add_documents_and_chunks(
                        chunks=chunks,
                        source_name=file.name,
                        source_path=str(save_path),
                        source_tier=tier_enum,
                        page_count=len(pages)
                    )
                    st.success(f"Indexed **{file.name}**: {len(pages)} page(s)/slide(s), {len(chunks)} text chunks.")
                except Exception as err:
                    st.error(f"Error processing {file.name}: {err}")

            progress_bar.progress(idx / total_files)

        st.rerun()

    st.divider()
    st.subheader("Indexed Course Materials")
    sources = vector_store.list_sources()

    if sources:
        col_list, col_del = st.columns([4, 1])
        with col_del:
            if st.button("Clear Entire Pool", type="secondary"):
                vector_store.clear()
                st.session_state.current_exam = None
                st.session_state.topic_questions = []
                st.success("RAG Pool cleared.")
                st.rerun()

        # Display source cards
        for src in sources:
            with st.container():
                c1, c2, c3, c4, c5 = st.columns([3, 2, 2, 2, 1])
                c1.write(f"**{src['source_name']}**")
                tier_badge = "[Instructor Material]" if src["source_tier"] == "instructor" else "[Student Notes]"
                c2.write(f"`{tier_badge}`")
                c3.write(f"{src['page_count']} Pages/Slides")
                c4.write(f"{src['chunk_count']} Chunks")
                if c5.button("Delete", key=f"del_{src['source_name']}"):
                    vector_store.delete_source(src["source_name"])
                    st.rerun()

        # Chunk inspection expander
        with st.expander("Inspect Extracted Evidence & Chunks"):
            all_chunks = vector_store.get_all_chunks()
            st.write(f"Total Chunks in Pool: **{len(all_chunks)}**")
            for c in all_chunks[:10]:
                st.markdown(f"**[{c.source} | Page {c.page_number} | {c.source_tier.value.upper()}]**")
                st.caption(c.text[:200] + "...")
    else:
        st.info("No documents uploaded yet. Add lecture slides, textbooks, or notes above to build your study pool.")

# =====================================================================
# TAB 2: TARGETED TOPIC DRILL (ON-DEMAND)
# =====================================================================
with tab2:
    st.header("Targeted Concept / Topic Drill")
    st.write("Struggling with a specific concept? Enter a topic below to generate focused practice questions on demand.")

    col_t1, col_t2 = st.columns([3, 1])
    with col_t1:
        topic_input = st.text_input(
            "Concept or Topic Query",
            placeholder="e.g. Working memory capacity, Hebbian learning, Operant conditioning schedules...",
            key="topic_input_field"
        )
    with col_t2:
        source_options = ["All Uploaded Documents"] + [s["source_name"] for s in sources]
        chosen_source = st.selectbox("Scope", options=source_options)
        filter_doc = None if chosen_source == "All Uploaded Documents" else chosen_source

    col_opt1, col_opt2, col_opt3, col_opt4 = st.columns(4)
    with col_opt1:
        drill_type = st.selectbox("Question Format", ["Multiple Choice (MCQ)", "True / False", "Short Answer"])
    with col_opt2:
        drill_diff = st.selectbox("Difficulty", ["Medium", "Easy", "Hard"])
    with col_opt3:
        drill_count = st.number_input("Number of Questions", min_value=1, max_value=5, value=1)
    with col_opt4:
        st.write("")
        st.write("")
        drill_btn = st.button("Generate Topic Questions", type="primary", use_container_width=True)

    type_mapping = {
        "Multiple Choice (MCQ)": "mcq",
        "True / False": "true_false",
        "Short Answer": "short_answer"
    }

    if drill_btn:
        if not topic_input.strip():
            st.warning("Please type a topic or concept first.")
        else:
            with st.spinner(f"Retrieving authoritative evidence and querying local LLM for '{topic_input}'..."):
                try:
                    q_list = orchestrator.generate_topic_questions(
                        topic=topic_input.strip(),
                        question_type=type_mapping[drill_type],
                        difficulty=drill_diff.lower(),
                        count=drill_count,
                        authority_boost=instructor_boost,
                        source_filter=filter_doc
                    )
                    st.session_state.topic_questions = q_list
                    st.success(f"Generated {len(q_list)} question(s) on **{topic_input}**!")
                except Exception as err:
                    st.error(f"Generation error: {err}")

    # Render Targeted Questions
    if st.session_state.topic_questions:
        st.divider()
        st.subheader("Practice Questions")
        for q in st.session_state.topic_questions:
            with st.container():
                st.markdown(f"#### Q: {q.question}")
                st.caption(f"Topic: **{q.topic or 'General'}** | Difficulty: **{q.difficulty.value.upper()}**")

                if q.options:
                    user_ans = st.radio(
                        "Select your answer:",
                        options=[f"{opt.key}) {opt.text}" for opt in q.options],
                        key=f"drill_radio_{q.id}"
                    )

                reveal = st.checkbox("Reveal Answer & Source Citation", key=f"reveal_{q.id}")
                if reveal:
                    st.markdown(f"**Correct Answer:** `{q.correct_answer}`")
                    st.info(f"**Explanation:** {q.explanation}")
                    
                    badge_class = "citation-box" if q.source_tier == AuthorityTier.INSTRUCTOR else "citation-student"
                    badge_icon = "[Instructor Material]" if q.source_tier == AuthorityTier.INSTRUCTOR else "[Student Notes]"
                    page_info = f", Page {q.source_page}" if q.source_page else ""
                    st.markdown(
                        f'<div class="{badge_class}"><strong>Source Citation:</strong> {badge_icon} <em>{q.source_doc}{page_info}</em></div>',
                        unsafe_allow_html=True
                    )
                st.divider()

# =====================================================================
# TAB 3: COMPREHENSIVE PRACTICE EXAM
# =====================================================================
with tab3:
    st.header("Comprehensive Practice Exam Generator")
    st.write("Generate a full practice exam covering all course materials to test your overall mastery.")

    col_e1, col_e2, col_e3 = st.columns([2, 1, 1])
    with col_e1:
        exam_title_input = st.text_input("Exam Title", value="Midterm Practice Exam")
    with col_e2:
        exam_q_count = st.number_input("Question Count", min_value=3, max_value=20, value=5)
    with col_e3:
        exam_difficulty = st.selectbox("Exam Difficulty", ["Medium", "Easy", "Hard"], key="full_exam_diff")

    gen_exam_btn = st.button("Generate Full Exam", type="primary")

    if gen_exam_btn:
        if not sources:
            st.warning("Please upload materials in the Document Pool tab first.")
        else:
            with st.spinner("Analyzing study pool and formulating comprehensive exam with local LLM..."):
                try:
                    exam = orchestrator.generate_comprehensive_exam(
                        count=exam_q_count,
                        difficulty=exam_difficulty.lower(),
                        exam_title=exam_title_input,
                        authority_boost=instructor_boost
                    )
                    st.session_state.current_exam = exam
                    st.session_state.exam_results = None
                    st.success(f"Successfully generated {len(exam.questions)} exam questions!")
                except Exception as err:
                    st.error(f"Exam generation failed: {err}")

    # Interactive Exam Taking Section
    current_exam = st.session_state.current_exam
    if current_exam:
        st.divider()
        st.subheader(f"Exam: {current_exam.title}")
        st.caption(f"Created: {current_exam.created_at} | Model: {current_exam.model_used}")

        student_answers = {}
        for idx, q in enumerate(current_exam.questions, start=1):
            st.markdown(f"**Question {idx}: {q.question}**")
            if q.options:
                opt_texts = [f"{opt.key}) {opt.text}" for opt in q.options]
                selected = st.radio(
                    f"Choose an option for Q{idx}:",
                    options=opt_texts,
                    key=f"exam_q_{q.id}",
                    index=None
                )
                student_answers[q.id] = selected[0] if selected else ""
            else:
                typed_ans = st.text_input(f"Your answer for Q{idx}:", key=f"exam_txt_{q.id}")
                student_answers[q.id] = typed_ans

            st.write("")

        submit_exam_btn = st.button("Submit Exam for Grading", type="primary")
        if submit_exam_btn:
            results = orchestrator.evaluate_exam(current_exam.questions, student_answers)
            st.session_state.exam_results = results

        # Display Exam Results
        results = st.session_state.exam_results
        if results:
            st.divider()
            st.subheader("Exam Scorecard")
            sc1, sc2, sc3 = st.columns(3)
            sc1.metric("Score", f"{results.correct_count} / {results.total_questions}")
            sc2.metric("Percentage", f"{results.score_percentage}%")
            sc3.write(f"**Assessment:**\n{results.summary_feedback}")

            st.subheader("Detailed Question Breakdown")
            for eval_item in results.evaluations:
                icon = "Correct" if eval_item.is_correct else "Incorrect"
                color = "#dcfce7" if eval_item.is_correct else "#fee2e2"
                st.markdown(f"""
                <div style="background-color: {color}; padding: 12px; border-radius: 6px; margin-bottom: 8px;">
                    <strong>Question #{eval_item.question_id}: {icon}</strong><br>
                    Your Answer: <code>{eval_item.student_answer}</code> | Correct: <code>{eval_item.correct_answer}</code><br>
                    <em>Explanation:</em> {eval_item.explanation}<br>
                    <strong>Citation:</strong> {eval_item.source_citation} ({eval_item.authority_badge})
                </div>
                """, unsafe_allow_html=True)

# =====================================================================
# TAB 4: FLASHCARD STUDY MODE
# =====================================================================
with tab4:
    st.header("Flashcard Study Mode")
    st.write("Active recall flashcards generated from your current exam questions.")

    active_questions = []
    if st.session_state.current_exam:
        active_questions = st.session_state.current_exam.questions
    elif st.session_state.topic_questions:
        active_questions = st.session_state.topic_questions

    if not active_questions:
        st.info("Generate practice questions in the 'Targeted Drill' or 'Comprehensive Exam' tabs to use flashcard mode.")
    else:
        idx = st.session_state.flashcard_idx % len(active_questions)
        q = active_questions[idx]

        st.progress((idx + 1) / len(active_questions))
        st.caption(f"Card {idx + 1} of {len(active_questions)}")

        with st.container():
            st.markdown(f"### {q.question}")
            if q.options:
                for opt in q.options:
                    st.write(f"- **{opt.key})** {opt.text}")

            show_card_answer = st.checkbox("Flip Card (Show Answer & Citation)", key=f"flash_{idx}")
            if show_card_answer:
                st.success(f"**Answer:** {q.correct_answer}")
                st.write(f"**Why:** {q.explanation}")
                page_str = f", Page {q.source_page}" if q.source_page else ""
                st.caption(f"Citation: {q.source_doc}{page_str} ({format_source_badge(q.source_tier.value)})")

        col_prev, col_next = st.columns(2)
        if col_prev.button("Previous Card"):
            st.session_state.flashcard_idx = max(0, idx - 1)
            st.rerun()
        if col_next.button("Next Card"):
            st.session_state.flashcard_idx = (idx + 1) % len(active_questions)
            st.rerun()

# =====================================================================
# TAB 5: EXPORT & PRINT
# =====================================================================
with tab5:
    st.header("Export & Print Practice Exams")
    st.write("Download your practice exams for offline study, printing, or sharing.")

    if not st.session_state.current_exam:
        st.info("No exam generated yet. Create an exam in the 'Comprehensive Practice Exam' tab to export.")
    else:
        exam = st.session_state.current_exam
        st.write(f"Active Exam: **{exam.title}** ({len(exam.questions)} questions)")

        c_exp1, c_exp2, c_exp3 = st.columns(3)
        with c_exp1:
            st.subheader("Student Worksheet")
            st.caption("Clean exam questions without answers for self-testing.")
            student_md = export_exam_to_markdown_student(exam)
            st.download_button(
                "Download Student Exam (.md)",
                data=student_md,
                file_name=f"{exam.title.replace(' ', '_')}_student.md",
                mime="text/markdown"
            )
            student_html = export_exam_to_html(exam, include_answers=False)
            st.download_button(
                "Download Printable HTML",
                data=student_html,
                file_name=f"{exam.title.replace(' ', '_')}_printable.html",
                mime="text/html"
            )

        with c_exp2:
            st.subheader("Answer Key & Study Guide")
            st.caption("Solutions, explanations, and exact page citations.")
            key_md = export_exam_to_markdown_answer_key(exam)
            st.download_button(
                "Download Answer Key (.md)",
                data=key_md,
                file_name=f"{exam.title.replace(' ', '_')}_answer_key.md",
                mime="text/markdown"
            )
            key_html = export_exam_to_html(exam, include_answers=True)
            st.download_button(
                "Download Key with HTML",
                data=key_html,
                file_name=f"{exam.title.replace(' ', '_')}_key.html",
                mime="text/html"
            )

        with c_exp3:
            st.subheader("Structured JSON")
            st.caption("Full raw data schema for programmatic use.")
            exam_json = export_exam_to_json(exam)
            st.download_button(
                "Download JSON (.json)",
                data=exam_json,
                file_name=f"{exam.title.replace(' ', '_')}.json",
                mime="application/json"
            )

