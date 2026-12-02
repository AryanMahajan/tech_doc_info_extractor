"""Simple web UI for the extractor.

Run with:  streamlit run app.py
"""
import json
import tempfile
from pathlib import Path

import streamlit as st

from tdie.export import to_frames
from tdie.pipeline import TechDocExtractor

TYPES = ["technologies", "versions", "dependencies", "errors", "configurations"]

st.set_page_config(page_title="Tech Doc Extractor", layout="wide")


@st.cache_resource(show_spinner="Loading spaCy model...")
def get_extractor() -> TechDocExtractor:
    return TechDocExtractor()


st.title("Technical Document Information Extractor")
st.caption("Extract technologies, versions, dependencies, errors and configuration from a document.")

source = st.radio("Input", ["Upload a file", "Paste text"], horizontal=True)
result = None

if source == "Upload a file":
    upload = st.file_uploader("Document", type=["txt", "md", "docx", "pdf"])
    if upload is not None and st.button("Extract", type="primary"):
        suffix = Path(upload.name).suffix
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / f"{Path(upload.name).stem}{suffix}"
            path.write_bytes(upload.getvalue())
            with st.spinner("Extracting..."):
                result = get_extractor().extract(path)
else:
    text = st.text_area("Text", height=220,
                        placeholder="Acme 1.2.0 requires Python 3.9 or later and depends on Redis 7. "
                                    "Set REDIS_PORT=6379 before starting.")
    if text.strip() and st.button("Extract", type="primary"):
        with st.spinner("Extracting..."):
            result = get_extractor().extract_text(text, doc_id="pasted_text")

if result is not None:
    st.session_state["result"] = result
result = st.session_state.get("result")

if result:
    st.divider()
    st.subheader(result["document"].get("title") or result["document"]["id"])
    st.write(f"**Primary system:** {result.get('primary_system') or '-'}")

    cols = st.columns(len(TYPES))
    for col, name in zip(cols, TYPES):
        col.metric(name.capitalize(), len(result[name]))

    frames = to_frames([result])
    tabs = st.tabs([name.capitalize() for name in TYPES] + ["JSON"])
    for tab, name in zip(tabs, TYPES):
        with tab:
            frame = frames[name].drop(columns=["document"])
            if frame.empty:
                st.info(f"No {name} found.")
            else:
                st.dataframe(frame, use_container_width=True, hide_index=True)
                st.download_button(f"Download {name}.csv", frame.to_csv(index=False).encode("utf-8"),
                                   file_name=f"{name}.csv", mime="text/csv", key=f"dl_{name}")
    with tabs[-1]:
        payload = json.dumps(result, indent=2, ensure_ascii=False)
        st.download_button("Download JSON", payload.encode("utf-8"),
                           file_name=f"{result['document']['id']}.json", mime="application/json")
        st.json(result, expanded=False)
