"""سجل المكالمات وصفحة تفاصيل المكالمة."""
import base64
import os
import streamlit as st
import db
import reports
from agents.llm import AgentError
from agents.qa import ITEMS, OUTCOMES
from i18n import CATEGORIES, EMOTIONS, SENTIMENTS, lang, name, t
from models import waveform
from pipeline import reanalyze
from ui import badge, block, colored_words, esc, heartbeat, page_head

TONES = {"positive": "green", "neutral": "orange", "negative": "red",
         "resolved": "green", "unresolved": "red", "escalated": "orange"}
STATUS = {"completed": ("✅", "مكتمل", "Completed"), "partial": ("🟠", "جزئي", "Partial"),
          "incomplete": ("❌", "غير مكتمل", "Incomplete"), "na": ("➖", "لا ينطبق", "N/A")}
PAGE_SIZE = 8


def clock(seconds):
    return "—" if seconds is None else f"{int(seconds // 60):02d}:{int(seconds % 60):02d}"


def open_call(call_id):
    st.session_state.call_id = call_id
    st.session_state.page = "detail"


def listing(user):
    page_head(t("قائمة وسجل المكالمات", "Call logs"), t("ابحث وصفِّ المكالمات", "Search and filter calls"))
    calls = db.calls_for(user)
    every = t("الكل", "All")
    c = st.columns([2, 1, 1, 1, 1])
    q = c[0].text_input(t("بحث", "Search"), placeholder=t("رقم أو كلمة أو موظف", "ID, keyword or agent"))
    agent = c[1].selectbox(t("الموظف", "Agent"), [every] + sorted({x["username"] for x in calls}))
    sent = c[2].selectbox(t("المشاعر", "Sentiment"), [every, *SENTIMENTS],
                          format_func=lambda k: name(SENTIMENTS, k) if k in SENTIMENTS else k)
    outcome = c[3].selectbox(t("النتيجة", "Outcome"), [every, *OUTCOMES],
                             format_func=lambda k: name(OUTCOMES, k) if k in OUTCOMES else k)
    score = c[4].selectbox(t("التقييم", "Score"), [every, "< 70", "≥ 70"])

    def keep(x):
        a = x["analysis"]
        qa = a.get("qa_score")
        return ((not q or q.lower() in f"#{x['id']} {x['username']} {x['transcript']}".lower())
                and (agent == every or x["username"] == agent) and (sent == every or a["sentiment"] == sent)
                and (outcome == every or a.get("outcome") == outcome)
                and (score == every or (qa is not None and (qa < 70) == (score == "< 70"))))

    found = [x for x in calls if keep(x)]
    if not found:
        st.info(t("ما فيه مكالمات تطابق", "No matching calls"))
        return
    pages = (len(found) - 1) // PAGE_SIZE + 1
    n = st.number_input(t(f"الصفحة من {pages}", f"Page of {pages}"), 1, pages, 1) if pages > 1 else 1
    widths = [1, 1.6, 1.4, 1.1, .8, 1.2]
    for col, h in zip(st.columns(widths), [("رقم", "ID"), ("التاريخ", "Date"), ("الموظف", "Agent"),
                                           ("المشاعر", "Sentiment"), ("التقييم", "QA"), ("النتيجة", "Outcome")]):
        col.caption(t(*h))
    for x in found[(n - 1) * PAGE_SIZE:n * PAGE_SIZE]:
        a = x["analysis"]
        row = st.columns(widths, vertical_alignment="center")
        row[0].button(f"#{x['id']}", key=f"open{x['id']}", on_click=open_call, args=(x["id"],))
        row[1].write(f"{x['call_date']} {x['created']}")
        row[2].write(x["username"])
        row[3].markdown(badge(name(SENTIMENTS, a["sentiment"]), TONES[a["sentiment"]]), unsafe_allow_html=True)
        row[4].write("—" if a.get("qa_score") is None else f"{a['qa_score']}%")
        if a.get("outcome"):
            row[5].markdown(badge(name(OUTCOMES, a["outcome"]), TONES[a["outcome"]]), unsafe_allow_html=True)


def wave_img(path):
    peaks = waveform(path)
    bars = "".join(f'<rect x="{i * 6}" y="{35 - max(p * 33, 1):.1f}" width="3" height="{max(p * 66, 2):.1f}" '
                   f'rx="1.5" fill="#9fb4cd"/>' for i, p in enumerate(peaks))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {len(peaks) * 6} 70" '
           f'preserveAspectRatio="none">{bars}</svg>')     # كصورة لأن Streamlit يحذف وسوم svg
    return f'<img src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}" width="100%" height="70">'


def transcript_tab(user, call, segments):
    if not segments:
        st.write(call["transcript"])
        return
    q = st.text_input(t("ابحث في النص", "Search in transcript"), key="seg_q")
    for i, s in enumerate(segments):
        if q and q not in s["text"]:
            continue
        who = t("الموظف", "Agent") if s["speaker"] == "agent" else t("العميل", "Customer")
        a, b = st.columns([2, 7])
        a.button(clock(s.get("start")), key=f"seek{i}", on_click=st.session_state.update,
                 kwargs={"seek": s.get("start", 0)})
        b.markdown(f'<div class="bubble {s["speaker"]}"><small>{who}</small>{esc(s["text"])}</div>',
                   unsafe_allow_html=True)
    with st.expander(t("المتحدثين غلط؟ صححهم وأعد التحليل", "Wrong speakers? Fix and re-analyze")):
        agents = st.multiselect(t("مقاطع الموظف", "Agent segments"), range(len(segments)),
                                [i for i, s in enumerate(segments) if s["speaker"] == "agent"],
                                format_func=lambda i: f"{clock(segments[i].get('start'))} {segments[i]['text'][:40]}",
                                key=f"spk{call['id']}")
        if st.button(t("أعد التحليل", "Re-analyze")):
            try:
                with st.spinner(t("Agent 1 يعيد التحليل...", "Agent 1 is re-analyzing...")):
                    reanalyze(call, [{**s, "speaker": "agent" if i in agents else "customer"}
                                     for i, s in enumerate(segments)])
                st.rerun()
            except AgentError as e:
                st.error(str(e))


def detail(user):
    call = next((c for c in db.calls_for(user) if c["id"] == st.session_state.get("call_id")), None)
    calls = db.calls_for(user)
    if not calls:
        st.info(t("ما فيه مكالمات بعد", "No calls yet"))
        return
    call = call or calls[0]
    a, l = call["analysis"], lang()
    page_head(t("مكالمة", "Call") + f" #{call['id']}")
    chips = badge(name(SENTIMENTS, a["sentiment"]), TONES[a["sentiment"]])
    if a.get("outcome"):
        chips += " " + badge(name(OUTCOMES, a["outcome"]), TONES[a["outcome"]])
    if call["flagged"]:
        chips += " " + badge(t("للتدريب", "Coaching"), "orange")
    block(f"{esc(call['call_date'])} · {esc(call['username'])} · {clock(a.get('duration'))} &nbsp; {chips}")

    left, mid, right = st.columns([1.35, 1, .95])
    with left.container(border=True):
        tabs = st.tabs([t("النص", "Transcript"), t("النبض", "Pulse"), t("الملخص", "Summary"),
                        t("التعليقات", "Annotations"), t("المعلومات", "Call info")])
        with tabs[0]:
            transcript_tab(user, call, a.get("segments"))
        with tabs[1]:
            st.caption(t("كلام العميل فقط، كلمة كلمة", "Customer words only"))
            heartbeat(a["words"], a["scores"], "detail_pulse")
            colored_words(a["words"], a["scores"])
        with tabs[2]:
            st.write(a["summary_" + l])
            for x in a["complaints"]:
                st.write(f"• {name(CATEGORIES, x['category'])}: {x['title_' + l]} — «{x['evidence']}»")
        with tabs[3]:
            for note in db.notes(user, call["id"]):
                st.write(f"**{note['at']}** · {note['author']}: {note['body']}")
            with st.form("note", clear_on_submit=True):
                at = st.text_input(t("الوقت", "Time"), "00:00")
                body = st.text_input(t("التعليق", "Note"))
                if st.form_submit_button(t("إضافة تعليق", "Add annotation")):
                    db.add_note(user, call["id"], at, body)
                    st.rerun()
        with tabs[4]:
            intent = (a.get("intent") or {}).get(l) or "—"
            dead = "—" if a.get("dead_air") is None else clock(a["dead_air"])
            st.write(f"{t('الهدف', 'Intent')}: {intent}")
            st.write(f"{t('المشاعر', 'Emotion')}: {name(EMOTIONS, a['emotion'])}")
            st.write(f"{t('الصمت (أطول من 3 ثواني)', 'Dead air (gaps over 3s)')}: {dead}")
            st.write(f"{t('طلب المدير', 'Asked for a manager')}: "
                     + (t("نعم", "Yes") if a.get("manager_requested") else t("لا", "No")))

    with mid.container(border=True):
        st.subheader(t("تسجيل المكالمة", "Call recording"))
        path = call["audio_path"]
        if path and os.path.exists(path):
            try:
                block(wave_img(path))
            except Exception:
                pass
            st.audio(path, start_time=int(st.session_state.pop("seek", 0) or 0))
        else:
            st.caption(t("ما فيه ملف صوتي", "No audio file"))
        st.subheader(t("مشاعر العميل", "Customer sentiment"))
        st.progress(int(a["score"]), text=t("مستوى الغضب", "Anger level") + f" {a['score']:.0f}/100")
        st.subheader(t("الكلمات المفتاحية", "Keywords"))
        block("".join(f'<span class="kw">{esc(k)}</span>' for k in a["keywords"]) or "—")

    with right.container(border=True):
        st.subheader(t("تحليل الذكاء الاصطناعي والجودة", "AI analysis & QA"))
        qa = a.get("qa_score")
        if qa is None:
            st.info(t("ما فيه تقييم جودة (ما فيه كلام للموظف)", "No QA score (no agent speech)"))
        else:
            tone = "green" if qa >= 80 else "orange" if qa >= 70 else "red"
            block(f'<div style="text-align:center;font-size:2.4rem;font-weight:700">{qa}%</div>'
                  f'<div style="text-align:center">{badge(t("جيد", "Good") if qa >= 70 else t("بحاجة إلى تحسين", "Needs improvement"), tone)}</div>')
        for key, item in (a.get("qa") or {}).items():
            icon, ar, en = STATUS[item["status"]]
            block(f'<div class="row" title="{esc(item["evidence"])}"><span>{icon} {name(ITEMS, key)}</span>'
                  f'<span>{t(ar, en)}</span></div>')
        if a.get("feedback"):
            st.markdown("**" + t("ملاحظات", "AI feedback") + "**")
            for f in a["feedback"]:
                st.write("• " + f[l])
        if user["role"] == "supervisor":
            label = t("إزالة علامة التدريب", "Remove coaching flag") if call["flagged"] else t("علّم للتدريب", "Mark for coaching")
            if st.button(label):
                db.set_flag(user, call["id"], not call["flagged"])
                st.rerun()
        stamp = f"pdf{call['id']}{l}"
        if st.button(t("جهّز تقرير PDF", "Prepare PDF report")):
            st.session_state[stamp] = reports.call_pdf(call)
        if stamp in st.session_state:
            st.download_button(t("تنزيل PDF", "Download PDF"), st.session_state[stamp],
                               f"call-{call['id']}.pdf", "application/pdf")
