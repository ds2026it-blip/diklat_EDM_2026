"""Klien chat Streamlit untuk API Day-2B (antarmuka berbahasa Indonesia).

    streamlit run app/day2b_streamlit_client.py

URL API dibaca dari env DAY2B_API_URL (default http://localhost:8088) dan dapat diubah di sidebar.
Pilihan peran BUKAN pengamanan: API memercayai peran apa pun yang dikirim klien.
"""
import os
import re
import time

import requests
import streamlit as st

DEFAULT_API_URL = os.getenv("DAY2B_API_URL", "http://localhost:8088")

ROLES = {
    "employee": "Hanya dapat melihat sumber publik internal.",
    "manager": "Sumber publik internal dan khusus manajer (mis. pay level).",
    "hr_admin": "Publik internal, khusus manajer, dan khusus HR (mis. daftar kolom formulir).",
    "external": "Tidak dapat mengakses sumber apa pun.",
}

# answer_type -> (warna badge, label yang ditampilkan)
ANSWER_TYPES = {
    "grounded_answer": ("green", "Jawaban berdasar dokumen"),
    "access_denied": ("red", "Akses ditolak"),
    "human_review_required": ("orange", "Perlu tinjauan manusia"),
    "insufficient_context": ("gray", "Konteks tidak memadai"),
}

EXAMPLES = [
    ("Casual Leave", "Berapa hari Casual Leave yang diberikan dalam satu tahun?"),
    ("Pay level AGM", "Apa pay level untuk Assistant General Manager?"),
    ("Kualifikasi AVP-HR", "Apa qualification dan experience untuk Associate Vice President-HR?"),
    ("Formulir Data Pribadi", "Field apa saja yang harus diisi dalam Personal Data Form?"),
    ("Struktur organisasi", "Bagaimana struktur organisasi IIMA secara umum?"),
    ("Pengaduan pelecehan", "Bagaimana proses membuat complaint sexual harassment?"),
    ("Masih berlaku?", "Apakah policy ini masih berlaku tahun 2026?"),
]

st.set_page_config(page_title="Asisten Kebijakan SDM IIMA", page_icon="📄", layout="wide")

st.markdown(
    """
    <style>
      .block-container {padding-top: 2rem; max-width: 1100px;}
      div[data-testid="stSidebar"] {background: #f6f7f9;}
      .app-sub {color: #6b7280; margin-top: -0.6rem; margin-bottom: 1rem;}
      .cite {border-left: 3px solid #cbd5e1; padding: 0.15rem 0.7rem; margin: 0.25rem 0;
             color: #374151; font-size: 0.9rem;}
    </style>
    """,
    unsafe_allow_html=True,
)

if "messages" not in st.session_state:
    st.session_state.messages = []
if "pending" not in st.session_state:
    st.session_state.pending = None


def ask_example(text: str) -> None:
    st.session_state.pending = text


def clear_chat() -> None:
    st.session_state.messages = []


def check_health(api_url: str) -> dict | None:
    try:
        resp = requests.get(f"{api_url}/health", timeout=3)
        resp.raise_for_status()
        return resp.json()
    except (requests.exceptions.RequestException, ValueError):
        return None


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("Pengaturan")
    api_url = st.text_input("API URL", DEFAULT_API_URL).rstrip("/")

    health = check_health(api_url)
    if health is None:
        st.error("API tidak dapat dihubungi")
    elif health.get("status") == "ok":
        st.success(f"API siap · {health.get('model', '?')}")
    else:
        st.warning("API aktif, tetapi koleksi Qdrant tidak ditemukan")

    role = st.selectbox("Peran", list(ROLES))
    st.caption(ROLES[role])
    show_trace = st.toggle("Tampilkan jejak agen", value=True)
    show_context = st.toggle("Sertakan konteks hasil pencarian", value=False)

    st.divider()
    st.subheader("Coba pertanyaan")
    for label, text in EXAMPLES:
        st.button(label, key=f"ex_{label}", on_click=ask_example, args=(text,), use_container_width=True)

    st.divider()
    st.button("Hapus percakapan", on_click=clear_chat, use_container_width=True)
    st.caption("Hanya untuk latihan: peran dipilih di sini dan API tidak melakukan autentikasi.")


# ------------------------------------------------------------------ rendering
def clean_answer(text: str) -> str:
    """LLM menyalin format prompt ("Answer:" ... "Citations:" ...); UI menampilkan sitasi secara terpisah."""
    text = re.sub(r"^\s*Answer:\s*", "", text)
    text = re.split(r"\n\s*\**Citations?:?\**\s*\n", text, maxsplit=1, flags=re.IGNORECASE)[0]
    return text.strip()


CONFIDENCE_ID = {"high": "tinggi", "medium": "sedang", "low": "rendah"}


def render_answer(msg: dict) -> None:
    data = msg["data"]
    colour, label = ANSWER_TYPES.get(data["answer_type"], ("gray", data["answer_type"]))
    st.markdown(
        f":{colour}-badge[{label}] :blue-badge[{data['query_type']}] "
        f":gray-badge[keyakinan: {CONFIDENCE_ID.get(data['confidence'], data['confidence'])}] "
        f":gray-badge[peran: {msg['role']}] :gray-badge[{msg['elapsed']:.1f} dtk]"
    )
    st.write(clean_answer(data["answer"]))

    if data["citations"]:
        st.markdown("**Sumber kutipan**")
        for c in data["citations"]:
            st.markdown(f"<div class='cite'>{c['citation_label']}</div>", unsafe_allow_html=True)
    if data["limitations"]:
        st.warning(data["limitations"])
    if data["recommended_action"]:
        st.info(data["recommended_action"])

    if data["trace"]:
        with st.expander(f"Jejak agen ({len(data['trace'])} langkah)"):
            st.markdown(" → ".join(f"`{step['node']}`" for step in data["trace"]))
            st.json(data["trace"], expanded=False)
    if data.get("retrieved_context"):
        with st.expander("Konteks hasil pencarian"):
            st.text(data["retrieved_context"])
    if data.get("evidence_package"):
        with st.expander("Paket bukti"):
            st.text(data["evidence_package"])


# ------------------------------------------------------------------ main
st.title("Asisten Kebijakan SDM IIMA")
st.markdown(
    "<div class='app-sub'>Jawaban yang memperhatikan hak akses, lengkap dengan sumber kutipan, "
    "dari IIMA HR Policy Manual 2023 (Day-2B: FastAPI + LangGraph)</div>",
    unsafe_allow_html=True,
)

if not st.session_state.messages:
    st.info("Pilih peran di sidebar, lalu ajukan pertanyaan atau klik salah satu contoh. "
            "Cobalah pertanyaan pay level yang sama sebagai `employee` dan sebagai `manager` "
            "untuk melihat perbedaan hak akses.")

for msg in st.session_state.messages:
    with st.chat_message(msg["kind"]):
        if msg["kind"] == "user":
            st.write(msg["text"])
        elif msg.get("error"):
            st.error(msg["error"])
        else:
            render_answer(msg)

typed = st.chat_input("Tanyakan sesuatu tentang kebijakan SDM...")
question = st.session_state.pending or typed
st.session_state.pending = None

if question and question.strip():
    st.session_state.messages.append({"kind": "user", "text": question})
    with st.chat_message("user"):
        st.write(question)

    with st.chat_message("assistant"):
        started = time.perf_counter()
        try:
            with st.spinner("Agen sedang mencari dan menyusun jawaban..."):
                resp = requests.post(
                    f"{api_url}/agent/ask",
                    json={"question": question, "role": role,
                          "include_trace": show_trace, "include_context": show_context},
                    timeout=300,
                )
            resp.raise_for_status()
            reply = {"kind": "assistant", "role": role, "data": resp.json(),
                     "elapsed": time.perf_counter() - started}
        except (requests.exceptions.RequestException, ValueError) as exc:
            reply = {"kind": "assistant", "error": f"Jawaban tidak dapat diperoleh dari API: {exc}"}

        st.session_state.messages.append(reply)
        if reply.get("error"):
            st.error(reply["error"])
        else:
            render_answer(reply)
