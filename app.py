"""Streamlit chat UI for the HR assistant.  Run:  streamlit run app.py

Dark chat layout: sidebar (status + topic shortcuts + handbook browser) and a chat area where every
answer shows its source section. The UI only calls assistant.answer(); it holds no handbook knowledge.
"""
import html
import time

import streamlit as st

from assistant import answer
from assistant.generate import llm_enabled
from assistant.qa import get_index

st.set_page_config(page_title="HR Policy Desk", page_icon="📘", layout="wide")

# Example questions per topic: plain wording only, no handbook values are stored here.
TOPICS = {
    "Leave & Time Off": [
        "How many casual leaves do I get?",
        "Can I carry forward unused earned leave?",
        "How many days of leave do I get for my wedding?",
    ],
    "Remote Work & Travel": [
        "How many days a week can I work from home?",
        "What is the hotel limit per night for a manager in Mumbai?",
    ],
    "Other Questions": [
        "What is the notice period if I resign?",
        "Does the company pay for my gym?",
    ],
}

PALETTES = {
    "Light": dict(bg="#f3f5f9", side="#ffffff", card="#ffffff", text="#1b2437", muted="#5b6579", line="#d9dfeb",
                  hero1="#12305c", hero2="#1d4f91", accent="#0e9f8e", ok_bg="#e1f5ef", ok_fg="#0b6b57",
                  mode_bg="#e4ecfa", mode_fg="#1d4f91", pill_bg="#dff3ef", pill_fg="#0b6b57",
                  no_bg="#fdeaea", no_fg="#a12a2a", btn_bg="#ffffff", btn_hover="#e9f6f4"),
    "Dark": dict(bg="#0d1424", side="#121b30", card="#17223a", text="#e6ebf5", muted="#9aa6bf", line="#27344f",
                 hero1="#12305c", hero2="#1d4f91", accent="#2dd4bf", ok_bg="#12392f", ok_fg="#5eead4",
                 mode_bg="#1b2d52", mode_fg="#8db8ff", pill_bg="#12392f", pill_fg="#5eead4",
                 no_bg="#3b1c22", no_fg="#fca5a5", btn_bg="#17223a", btn_hover="#1f3050"),
}
THEME_CSS = """
<style>
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] { background:@bg@; color:@text@; }
[data-testid="stHeader"] { background:transparent; }
[data-testid="stSidebar"] { background:@side@; border-right:1px solid @line@; }
[data-testid="stBottom"], [data-testid="stBottom"] > div { background:@bg@; }
.stApp p, .stApp li, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp span,
[data-testid="stMarkdownContainer"], [data-testid="stCaptionContainer"] { color:@text@; }
[data-testid="stCaptionContainer"] { color:@muted@; }
[data-testid="stChatMessage"] { background:@card@; border:1px solid @line@; border-radius:12px; padding:14px 18px; }
[data-testid="stExpander"], [data-testid="stExpander"] details, [data-testid="stExpander"] summary { background:@card@ !important; border-color:@line@; border-radius:10px; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary * { color:@text@; }
[data-testid="stChatInput"], [data-testid="stChatInput"] > div, [data-testid="stChatInput"] div[data-baseweb] { background:@card@ !important; border-color:@line@; border-radius:12px; }
[data-testid="stChatInput"] textarea { color:@text@ !important; background:@card@ !important; }
[data-testid="stChatInput"] textarea::placeholder { color:@muted@ !important; }
[data-baseweb="select"] > div { background:@card@; color:@text@; border-color:@line@; }
[data-baseweb="select"] * { color:@text@; }
div.stButton > button { background:@btn_bg@; color:@text@; border:1px solid @line@; border-radius:8px; }
div.stButton > button:hover { background:@btn_hover@; border-color:@accent@; color:@text@; }
.hero { background:linear-gradient(95deg,@hero1@,@hero2@); border-bottom:4px solid @accent@; border-radius:12px;
        padding:28px 30px; margin-bottom:20px; text-align:center; }
.stApp .hero h1, .stApp .hero h1 * { margin:0 0 8px 0; font-size:2.2rem; color:#ffffff !important; }
.stApp .hero p { margin:0; color:#d6e4f7 !important; }
.ok-box { background:@ok_bg@; color:@ok_fg@; padding:14px 16px; border-radius:8px; margin:12px 0; font-weight:600; }
.mode-box { background:@mode_bg@; color:@mode_fg@; padding:14px 16px; border-radius:8px; margin:12px 0; font-weight:600; }
.stApp .ok-box { color:@ok_fg@ !important; }
.stApp .mode-box { color:@mode_fg@ !important; }
.stApp .pill { color:@pill_fg@ !important; }
.stApp .pill.none { color:@no_fg@ !important; }
.pill { display:inline-block; background:@pill_bg@; color:@pill_fg@; padding:4px 14px; border-radius:16px;
        font-size:.85rem; font-weight:700; margin-top:8px; }
.pill.none { background:@no_bg@; color:@no_fg@; }
.timing { color:@muted@; font-size:.75rem; margin-left:10px; }
</style>
"""


def apply_theme(name: str) -> None:
    css = THEME_CSS
    for key, value in PALETTES[name].items():
        css = css.replace(f"@{key}@", value)
    st.markdown(css, unsafe_allow_html=True)


index = get_index()
by_id = {c.sid: c for c in index.chunks}
chapters: dict[str, list] = {}
for c in index.chunks:
    chapters.setdefault(c.chapter, []).append(c)

messages = st.session_state.setdefault("messages", [])
apply_theme(st.session_state.get("theme", "Light"))


def ask(question: str) -> None:
    messages.append({"role": "user", "content": question})
    start = time.perf_counter()
    result = answer(question)
    messages.append({"role": "assistant", "content": result["answer"], "section": result["section"],
                     "ms": int((time.perf_counter() - start) * 1000)})


with st.sidebar:
    theme = st.radio("Theme", list(PALETTES), horizontal=True, key="theme")
    st.markdown("### Tarangini Softworks")
    st.caption("HR policy helper that answers strictly from the active employee handbook.")
    st.markdown(f'<div class="ok-box">Handbook ready: {len(index.chunks)} active sections in {len(chapters)} chapters</div>',
                unsafe_allow_html=True)
    mode = "Hybrid search + extraction" + (" + checked LLM" if llm_enabled() else "")
    st.markdown(f'<div class="mode-box">Mode: {mode}</div>', unsafe_allow_html=True)
    st.divider()
    st.markdown("#### Quick topics")
    for topic, questions in TOPICS.items():
        with st.expander(topic, expanded=topic == "Leave & Time Off"):
            for i, q in enumerate(questions):
                if st.button(q, key=f"{topic}-{i}", use_container_width=True):
                    st.session_state["pending"] = q
    st.markdown("#### Browse handbook")
    chapter = st.selectbox("Chapter", list(chapters), label_visibility="collapsed")
    for c in chapters[chapter]:
        with st.expander(c.label):
            st.markdown(c.text)
    if st.button("Clear chat", use_container_width=True):
        messages.clear()
        st.rerun()

st.markdown(
    '<div class="hero"><h1>HR Policy Desk</h1>'
    "<p>Ask about leave, work from home, travel and pay. Every answer comes with its handbook section.</p></div>",
    unsafe_allow_html=True,
)


def show(m: dict) -> None:
    with st.chat_message(m["role"], avatar="🙋" if m["role"] == "user" else "📘"):
        st.write(m["content"])
        if m["role"] != "assistant":
            return
        section = m["section"]
        timing = f'<span class="timing">{m["ms"]} ms</span>'
        if section:
            st.markdown(f'<span class="pill">Section {html.escape(section)}</span>{timing}', unsafe_allow_html=True)
            chunk = by_id.get(section.split()[0])
            if chunk:
                with st.expander("Read the full handbook section"):
                    st.markdown(chunk.text)
        else:
            st.markdown(f'<span class="pill none">Not in the handbook: please ask HR</span>{timing}',
                        unsafe_allow_html=True)


if not messages:
    st.info("Type a question below, or pick one from Quick topics in the sidebar.")
for m in messages:
    show(m)

question = st.chat_input("Type your HR policy question...") or st.session_state.pop("pending", None)
if question:
    ask(question)
    st.rerun()
