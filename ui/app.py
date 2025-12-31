# ui/app.py
"""
Streamlit UI for Multilingual Startup RAG
- Chat UI talks to backend /query
- Upload PDF -> Ingest (tries backend endpoint, falls back to running local CLI)
- Rebuild vector index (calls build_index.py)
- Simple Neo4j quick-check & link
"""

import streamlit as st
import requests
import os
import subprocess
import tempfile
import time
import json
from pathlib import Path
from typing import List

# ---------------- Config ----------------
HOST = os.getenv("HOST", "127.0.0.1")
PORT = os.getenv("PORT", "8000")
BACKEND_URL = f"http://{HOST}:{PORT}"
QUERY_ENDPOINT = f"{BACKEND_URL}/query"
INGEST_ENDPOINT = f"{BACKEND_URL}/ingest"  # optional backend ingest endpoint
BUILD_INDEX_CMD = ["python", "src/build_index.py", "--recreate"]  # fallback command

st.set_page_config(page_title="IndicGraph RAG — Startup Funding", page_icon="🚀", layout="wide")

# ---------------- Styling ----------------
st.markdown(
    """
    <style>
    .chat-container { max-width: 900px; margin: auto; }
    .user-msg {
        background:#DCF8C6; padding:10px; border-radius:10px; margin:6px 0; text-align:right;
        font-size:14px;
    }
    .bot-msg {
        background:#F1F0F0; padding:10px; border-radius:10px; margin:6px 0; text-align:left;
        font-size:14px;
    }
    .meta { color:#666; font-size:12px; margin-bottom:6px; }
    .small { font-size:12px; color:#888; }
    .sidebar-box { padding: 12px; border-radius:8px; background:#FAFAFA; margin-bottom:10px; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------- Session state ----------------
if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "bot", "content": "வணக்கம்! (Hi) — Ask about startup funding, investors or upload a PDF to ingest data."}
    ]
if "upload_logs" not in st.session_state:
    st.session_state.upload_logs = []


# ---------------- Helpers ----------------
def render_messages():
    for msg in st.session_state.messages:
        role = msg.get("role", "bot")
        css = "user-msg" if role == "user" else "bot-msg"
        when = msg.get("ts")
        meta = ""
        if when:
            meta = f"<div class='meta small'>{when}</div>"
        st.markdown(f"{meta}<div class='{css}'>{msg['content']}</div>", unsafe_allow_html=True)


def post_query_to_backend(question: str, timeout: int = 10) -> dict:
    """Send query to backend /query endpoint and return parsed JSON or raise."""
    payload = {"question": question}
    resp = requests.post(QUERY_ENDPOINT, json=payload, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def ingest_via_backend(file_path: str, timeout: int = 120) -> dict:
    """If backend provides an /ingest endpoint that accepts file upload, use it."""
    if not Path(file_path).exists():
        raise FileNotFoundError(file_path)
    # try multipart upload to /ingest
    with open(file_path, "rb") as fh:
        files = {"file": (Path(file_path).name, fh, "application/pdf")}
        resp = requests.post(INGEST_ENDPOINT, files=files, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def ingest_via_local_cli(file_path: str, no_rebuild: bool = False) -> dict:
    """
    Fallback: call local CLI script src/ingest_pdf.py
    Returns dict with keys: success (bool), stdout, stderr
    """
    cmd = ["python", "src/ingest_pdf.py", "--file", str(file_path)]
    if no_rebuild:
        cmd.append("--no-rebuild")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return {"success": proc.returncode == 0, "stdout": proc.stdout, "stderr": proc.stderr, "rc": proc.returncode}


def rebuild_vector_index() -> dict:
    """Run build_index.py (may be slow)."""
    proc = subprocess.run(BUILD_INDEX_CMD, capture_output=True, text=True)
    return {"success": proc.returncode == 0, "stdout": proc.stdout, "stderr": proc.stderr, "rc": proc.returncode}


def add_message(role: str, content: str, ts: str = None):
    entry = {"role": role, "content": content}
    if ts:
        entry["ts"] = ts
    st.session_state.messages.append(entry)


# ---------------- Layout ----------------
left, right = st.columns([3, 1])

with left:
    st.header("Startup Funding — Multilingual RAG")
    st.markdown("Ask in Tamil / Hinglish / English. Upload PDFs (reports) on the right to ingest funding data into Neo4j and FAISS.")
    render_messages()

    # ---------------- user input ----------------
    query = st.text_input("💬 Ask something (example: 'saas la enna funding irukku')", key="query_input")
    cols = st.columns([1, 1, 1])
    if cols[0].button("Send") and query and query.strip():
        user_q = query.strip()
        add_message("user", user_q, ts=time.strftime("%Y-%m-%d %H:%M:%S"))
        # call backend
        try:
            with st.spinner("Thinking..."):
                resp = post_query_to_backend(user_q, timeout=15)
            answer = resp.get("answer") or json.dumps(resp, indent=2)
            add_message("bot", answer, ts=time.strftime("%Y-%m-%d %H:%M:%S"))
        except requests.HTTPError as e:
            err_text = f"❌ Backend HTTP error: {e} - {e.response.text if hasattr(e, 'response') else ''}"
            add_message("bot", err_text)
        except Exception as e:
            add_message("bot", f"❌ Connection error: {e}")

    if cols[1].button("Clear Chat"):
        st.session_state.messages = []
        st.rerun()

with right:
    st.sidebar.title("Ingestion & Tools")
    st.sidebar.markdown("Upload a PDF (funding report) and ingest it into Neo4j + FAISS.")

    uploaded_file = st.sidebar.file_uploader("Upload PDF", type=["pdf"], accept_multiple_files=False)

    # display small status
    st.sidebar.markdown("**System endpoints**")
    st.sidebar.write(f"Backend: {BACKEND_URL}")
    st.sidebar.write("Neo4j: http://localhost:7474")

    if uploaded_file:
        # save to temp file
        tdir = tempfile.mkdtemp(prefix="rag_pdf_")
        temp_path = Path(tdir) / uploaded_file.name
        with open(temp_path, "wb") as f:
            f.write(uploaded_file.getbuffer())

        st.sidebar.success(f"Saved: {temp_path.name} ({round(temp_path.stat().st_size/1024,1)} KB)")

        st.sidebar.markdown("---")
        ingest_strategy = st.sidebar.radio("Ingest method", ["Try backend /ingest", "Run local CLI (fallback)"])
        btn_cols = st.sidebar.columns([1, 1])
        if btn_cols[0].button("🚀 Ingest now"):
            st.session_state.upload_logs = []
            st.sidebar.info("Starting ingestion — check logs below.")
            # first try backend if chosen
            if ingest_strategy == "Try backend /ingest":
                try:
                    st.sidebar.info("Uploading to backend /ingest ...")
                    with st.spinner("Uploading and asking backend to ingest..."):
                        r = ingest_via_backend(str(temp_path))
                    st.sidebar.success("Backend ingestion completed.")
                    st.session_state.upload_logs.append(("backend", True, str(r)))
                except Exception as e:
                    st.sidebar.error(f"Backend ingest failed: {e}")
                    st.session_state.upload_logs.append(("backend", False, str(e)))
                    # fallback prompt
                    st.sidebar.info("Falling back to local CLI ingestion...")
                    res = ingest_via_local_cli(str(temp_path), no_rebuild=False)
                    ok = res["success"]
                    if ok:
                        st.sidebar.success("Local CLI ingestion succeeded.")
                    else:
                        st.sidebar.error("Local CLI ingestion failed.")
                    st.session_state.upload_logs.append(("local_cli", ok, res))
            else:
                # local CLI chosen
                st.sidebar.info("Running local CLI ingest...")
                res = ingest_via_local_cli(str(temp_path), no_rebuild=False)
                if res["success"]:
                    st.sidebar.success("Local CLI ingestion succeeded.")
                else:
                    st.sidebar.error("Local CLI ingestion failed.")
                st.session_state.upload_logs.append(("local_cli", res["success"], res))

            # show logs
            st.sidebar.markdown("**Ingest logs**")
            for src, ok, payload in st.session_state.upload_logs:
                if isinstance(payload, dict):
                    # show stdout/stderr trimmed
                    st.sidebar.markdown(f"**{src}** — success: {ok}")
                    st.sidebar.code(payload.get("stdout", "")[:800] or "(no stdout)")
                    if payload.get("stderr"):
                        st.sidebar.code("ERR: " + payload.get("stderr", "")[:800])
                else:
                    st.sidebar.markdown(f"**{src}** — {ok}")
                    st.sidebar.write(payload)

        if btn_cols[1].button("📄 Preview text"):
            # quick preview of extracted text using local extraction helper if present
            try:
                # try to call small extraction routine from src.ingest_pdf if available
                try:
                    from src.ingest_pdf import extract_text_from_pdf  # type: ignore
                except Exception:
                    from importlib import import_module, reload

                    ip = import_module("src.ingest_pdf") if "src.ingest_pdf" in sys.modules else import_module("ingest_pdf")
                    reload(ip)
                    extract_text_from_pdf = getattr(ip, "extract_text_from_pdf")
                text = extract_text_from_pdf(str(temp_path))
                st.sidebar.text_area("Extracted text (first 1000 chars)", value=text[:1000], height=220)
            except Exception as e:
                st.sidebar.error(f"Preview failed: {e}")

    st.sidebar.markdown("---")
    if st.sidebar.button("🔁 Rebuild vector index"):
        with st.sidebar.spinner("Rebuilding vector index (may take some minutes)..."):
            res = rebuild_vector_index()
        if res["success"]:
            st.sidebar.success("Vector index rebuilt.")
            st.sidebar.code(res["stdout"][:800])
        else:
            st.sidebar.error("Rebuild failed.")
            st.sidebar.code(res["stderr"][:800])

    st.sidebar.markdown("---")
    if st.sidebar.button("Open Neo4j Browser"):
        st.sidebar.markdown("[Open Neo4j Browser →](http://localhost:7474)")

# ---------------- Footer ----------------
st.markdown("---")
st.markdown(
    "<div style='text-align:center; color:#666; font-size:13px'>IndicGraph RAG — Demo UI · Upload PDFs to ingest funding data → Neo4j · Use chat box to query. </div>",
    unsafe_allow_html=True,
)

