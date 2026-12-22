"""الواجهات الأصلية الثلاث (داتا / صوت / صورة) + حفظ المكالمة وتحليلها بـ Agent 1."""
from datetime import date
import pandas as pd
import streamlit as st
import db
from agents.call_analysis import analyze_call
from agents.llm import AgentError
from analysis import analyze, label_score
from i18n import t
from models import read_image, transcribe
from ui import BLUE, GREEN, RED, YELLOW, colored_words, heartbeat, level, stat_cards


@st.cache_data
def load_data():
    return pd.read_csv("hijazi_combined_dataset.csv")


def show(text, key, times=None):
    if not text.strip():
        st.warning(t("ما فيه نص للتحليل", "No text to analyze"))
        return
    words, scores, overall, reason, engine = analyze(text, load_data())
    color, label = level(overall)
    stat_cards([(t("الحالة العامة", "Overall"), label, color), (t("الرانك", "Score"), f"{overall:.0f}/100", color),
                (t("أعلى نبضة", "Peak"), f"{max(scores):.0f}", level(max(scores))[0])])
    st.subheader(t("نبض المكالمة كلمة كلمة", "Word-by-word pulse"))
    ts = [s for _, s in times] if times and [w for w, _ in times] == words else None
    heartbeat(words, scores, key, times=ts)
    colored_words(words, scores)
    if reason:
        st.info(reason)
    st.caption(t("محرك التحليل: ", "Engine: ") + engine)


def save_panel(user, text, kind):
    st.divider()
    day = st.date_input(t("تاريخ المكالمة", "Call date"), date.today(), max_value=date.today(), key=f"{kind}_date")
    if st.button(t("احفظ المكالمة وحللها (Agent 1)", "Save and analyze call (Agent 1)"), type="primary",
                 key=f"{kind}_save"):
        if db.find_call(user["id"], text):
            st.info(t("هذي المكالمة محللة من قبل، ما أعدنا التحليل", "Already analyzed; stored result reused"))
            return
        try:
            with st.spinner(t("Agent 1 يحلل المكالمة...", "Agent 1 is analyzing the call...")):
                db.save_call(user["id"], text, kind, analyze_call(text), day)
            st.success(t("انحفظت وظهرت في اللوحة", "Saved; see the dashboard"))
        except AgentError as e:
            st.error(t("ما انحفظت المكالمة: ", "Call not saved: ") + str(e))


def upload_tab(user, kind, label, types, extract, preview, button):
    f = st.file_uploader(label, type=types, key=f"{kind}_file")
    if not f:
        return
    preview(f)
    if st.button(button, type="primary", key=f"{kind}_go"):
        try:
            with st.spinner(t("جاري التفريغ...", "Transcribing...")):
                result = extract(f.getvalue())
            text, times = result if isinstance(result, tuple) else (result, None)
            st.session_state[f"{kind}_res"] = (f.file_id, times)
            st.session_state[f"{kind}_text"] = text
        except Exception as e:
            st.error(t("ما قدرت أفرغ الملف: ", "Could not read the file: ") + str(e))
    res = st.session_state.get(f"{kind}_res")
    if res and res[0] == f.file_id:
        text = st.text_area(t("النص المفرغ (راجعه وصحح لو احتاج)", "Transcript (review and correct)"),
                            key=f"{kind}_text", height=200)
        show(text, f"{kind}_words", res[1])
        if text.strip():
            save_panel(user, text, kind)


def data_tab():
    df = load_data()
    everything = t("الكل", "All")
    a, b, c = st.columns(3)
    service = a.selectbox(t("الخدمة", "Service"), [everything] + sorted(df.service_category.unique()))
    city = b.selectbox(t("المدينة", "City"), [everything] + sorted(df.city.unique()))
    search = c.text_input(t("بحث في النص", "Search text"))
    d = df
    if service != everything:
        d = d[d.service_category == service]
    if city != everything:
        d = d[d.city == city]
    if search:
        d = d[d.text.str.contains(search, regex=False)]
    labeled = d.dropna(subset=["sentiment"])
    if labeled.empty:
        st.warning(t("ما فيه نتائج", "No results"))
        return
    share = labeled.sentiment.value_counts(normalize=True)
    stat_cards([(t("عدد الرسائل", "Messages"), f"{len(d):,}", BLUE),
                (t("غاضب / زعلان", "Angry / upset"), f"{share.get('Negative', 0):.0%}", RED),
                (t("محايد", "Neutral"), f"{share.get('Neutral', 0):.0%}", YELLOW),
                (t("راضي", "Satisfied"), f"{share.get('Positive', 0):.0%}", GREEN)])
    st.caption(t("⚠️ معظم الداتا مولدة صناعياً، وما تدخل في لوحات المكالمات.",
                 "⚠️ Mostly synthetic data; it is not included in the call dashboards."))
    st.subheader(t("نبض الرسائل (أول 30)", "Message pulse (first 30)"))
    head = labeled.head(30)
    heartbeat([str(i + 1) for i in range(len(head))],
              [label_score(s, i) for s, i in zip(head.sentiment, head.emotion_intensity)],
              "data_pulse", t("رقم الرسالة", "Message #"))
    st.dataframe(d[["id", "text", "service_category", "city", "sentiment", "emotion",
                    "emotion_intensity", "urgency"]], hide_index=True, width="stretch", height=260)
    rid = st.selectbox(t("اختر رسالة وحللها كلمة كلمة", "Pick a message to analyze"), d.id,
                       format_func=lambda i: f"{i} · {d.loc[d.id == i, 'text'].iloc[0][:60]}")
    if st.button(t("حلل الرسالة", "Analyze message"), type="primary"):
        st.session_state.data_text = d.loc[d.id == rid, "text"].iloc[0]
    if st.session_state.get("data_text"):
        show(st.session_state.data_text, "data_words")


def render(user):
    t1, t2, t3 = st.tabs([t("📊 الداتا الجاهزة", "📊 Dataset"), t("🎙️ رفع تسجيل", "🎙️ Upload recording"),
                          t("🖼️ رفع صورة محادثة", "🖼️ Upload chat image")])
    with t1:
        data_tab()
    with t2:
        upload_tab(user, "audio", t("ارفع تسجيل المكالمة", "Upload the call recording"),
                   ["wav", "mp3", "m4a", "ogg", "flac"], transcribe, st.audio, t("فرّغ وحلل", "Transcribe"))
    with t3:
        upload_tab(user, "img", t("ارفع صورة المحادثة", "Upload the chat screenshot"),
                   ["png", "jpg", "jpeg", "webp"], read_image, lambda f: st.image(f, width=420),
                   t("اقرأ وحلل", "Read"))
