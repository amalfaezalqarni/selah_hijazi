"""صفحات الموظف: بطاقتي، التدريب، تقييمي، تسجيلاتي."""
import os
import pandas as pd
import plotly.express as px
import streamlit as st
import db
import stats
from agents.qa import ITEMS
from i18n import CATEGORIES, SENTIMENTS, lang, name, t
from lessons import LESSONS, recommended
from ui import BLUE, GREEN, NAVY, block, chart, esc, page_head, stat_cards
from views.calls import clock, open_call


def show(value, unit=""):
    return "—" if value in (None, "") else f"{value}{unit}"


def employee_card(person, calls, boss=False):
    """بطاقة الموظف. المشرف يشوف مؤشرات المتابعة والملاحظة الخاصة زيادة."""
    s = stats.summary(calls)
    title = person["full_name"] or person["username"]
    fields = [(t("المسمى", "Job title"), person["job_title"]), (t("الفريق", "Team"), person["team"]),
              (t("الوردية", "Shift"), person["shift"]), (t("تاريخ الانضمام", "Joined"), person["join_date"]),
              (t("الجوال", "Phone"), person["phone"]), (t("البريد", "Email"), person["email"]),
              (t("اسم المستخدم", "Username"), person["username"]), (t("الرقم الوظيفي", "Employee ID"), person["id"])]
    if boss:
        fields.append((t("حالة الحساب", "Account"), t("نشط", "Active") if person["active"] else t("موقوف", "Disabled")))
    rows = "".join(f"<div class='row'><span style='color:#7A8795'>{esc(k)}</span><span style='font-weight:600'>{esc(show(v))}</span></div>"
                   for k, v in fields)
    block(f"<div class='card' style='border-top:6px solid {NAVY}'><div style='font-size:1.4rem;font-weight:700'>"
          f"🪪 {esc(title)}</div>{rows}</div>")
    stat_cards([(t("المكالمات", "Calls"), s["calls"], BLUE), (t("متوسط الجودة", "Average QA"), show(s["qa"], "%"), GREEN),
                (t("رضا العملاء", "Satisfaction"), show(s["satisfaction"], "%"), GREEN),
                (t("العملاء", "Customers"), s["customers"], BLUE)])
    if boss:
        stat_cards([(t("مكالمات سلبية", "Negative"), s["negative"], "#E34D59"),
                    (t("غير محلولة", "Unresolved"), s["unresolved"], "#F2A23A"),
                    (t("متابعات معلقة", "Open follow-ups"), s["followups"], "#F2A23A"),
                    (t("طلب المدير", "Manager asked"), s["manager"], "#E34D59")])
    rates = stats.item_rates(calls)
    if rates:
        best, worst = max(rates, key=rates.get), min(rates, key=rates.get)
        st.success(t("نقطة القوة: ", "Strength: ") + f"{name(ITEMS, best)} ({rates[best]}%)")
        st.warning(t("تحتاج تحسين: ", "To improve: ") + f"{name(ITEMS, worst)} ({rates[worst]}%)")
    done = db.training_for(person["id"])
    st.progress(sum(bool(v["done_at"]) for v in done.values()) / len(LESSONS),
                text=t("التقدم في التدريب", "Training progress")
                + f" {sum(bool(v['done_at']) for v in done.values())}/{len(LESSONS)}")


def notes_for(user, calls):
    return [(c, n) for c in calls for n in db.notes(user, c["id"])]


def card_page(user):
    page_head(t("بطاقتي", "My card"), t("معلوماتك ومؤشراتك", "Your details and figures"))
    calls = db.calls_for(user)
    employee_card(db.get_user(user["id"]), calls)
    notes = notes_for(user, calls)
    if notes:
        st.subheader(t("آخر التعليقات على مكالماتي", "Latest notes on my calls"))
        for c, n in notes[-5:]:
            st.write(f"#{c['id']} · {n['author']}: {n['body']}")


def training(user):
    page_head(t("التدريب", "Training"), t("دروس قصيرة مع اختبار وتصحيح فوري", "Short lessons with instant feedback"))
    mine = db.training_for(user["id"])
    first = recommended(db.calls_for(user), mine)
    if first:
        st.info(t("ابدأ بهذي (حسب تقييماتك وتكليف المشرف): ", "Start with: ")
                + "، ".join(LESSONS[k][0 if lang() == "ar" else 1] for k in first[:3]))
    order = first + [k for k in LESSONS if k not in first]
    key = st.selectbox(t("اختر الدرس", "Lesson"), order, format_func=lambda k: (
        ("✅ " if mine.get(k, {}).get("done_at") else "📘 ") + LESSONS[k][0 if lang() == "ar" else 1]))
    _, _, text, phrases, quiz = LESSONS[key]
    with st.container(border=True):
        st.write(text)
        for p in phrases:
            block(f"<div class='bubble agent'>{esc(p)}</div>")
    with st.form(f"quiz_{key}"):
        answers = [st.radio(q, range(len(options)), index=None, format_func=options.__getitem__, key=f"{key}{i}")
                   for i, (q, options, _, _) in enumerate(quiz)]
        if st.form_submit_button(t("صحّح", "Check answers"), type="primary"):
            if None in answers:
                st.warning(t("جاوب على كل الأسئلة", "Answer every question"))
            else:
                right = 0
                for (q, options, correct, why), got in zip(quiz, answers):
                    right += got == correct
                    (st.success if got == correct else st.error)(f"{q} — {options[correct]}. {why}")
                score = round(100 * right / len(quiz))
                db.save_quiz(user, key, score)
                st.metric(t("نتيجتك", "Your score"), f"{score}%")
    if mine.get(key, {}).get("done_at"):
        st.caption(t("آخر نتيجة محفوظة: ", "Last saved score: ") + f"{mine[key]['score']}% · {mine[key]['done_at']}")
    st.caption(t("محتوى الدروس باللغة العربية.", "Lesson content is in Arabic."))


def evaluation(user):
    page_head(t("تقييمي", "My evaluation"), t("بطاقة الجودة من مكالماتك", "QA results from your calls"))
    calls = db.calls_for(user)
    scored = [c for c in calls if c["analysis"].get("qa_score") is not None]
    if not scored:
        st.info(t("يظهر تقييمك بعد تحليل أول تسجيل من صفحة رفع التسجيلات.",
                  "Your evaluation appears after your first analyzed recording."))
        return
    s = stats.summary(calls)
    stat_cards([(t("متوسط الجودة", "Average QA"), f"{s['qa']}%", GREEN), (t("مكالمات مقيمة", "Scored calls"), len(scored), BLUE),
                (t("مؤشر للتدريب", "Flagged for coaching"), s["coaching"], "#F2A23A")])
    rates = stats.item_rates(calls)
    a, b = st.columns(2)
    with a.container(border=True):
        st.subheader(t("الالتزام بكل بند", "Score per item"))
        df = pd.DataFrame({"item": [name(ITEMS, k) for k in rates], "%": list(rates.values())})
        chart(px.bar(df, x="%", y="item", orientation="h", range_x=[0, 100], labels={"item": ""}), 280, "my_items")
    with b.container(border=True):
        st.subheader(t("اتجاه تقييمي", "My trend"))
        df = pd.DataFrame([{"d": c["call_date"], "v": c["analysis"]["qa_score"]} for c in scored])
        df = df.groupby("d", as_index=False).v.mean()
        fig = px.line(df, x="d", y="v", markers=True, range_y=[0, 105], labels={"d": "", "v": "%"})
        fig.update_xaxes(type="category")
        chart(fig, 280, "my_trend")
    st.subheader(t("ملاحظات على مكالماتك", "Feedback on your calls"))
    for c in scored:
        if c["analysis"]["feedback"]:
            a, b = st.columns([5, 1])
            a.write(f"**#{c['id']}** · {c['analysis']['qa_score']}% · "
                    + "، ".join(f[lang()] for f in c["analysis"]["feedback"]))
            b.button(t("افتح", "Open"), key=f"ev{c['id']}", on_click=open_call, args=(c["id"],))


def recordings(user):
    page_head(t("تسجيلاتي", "My recordings"), t("استمع لمكالماتك وراجعها", "Listen to and review your calls"))
    calls = db.calls_for(user)
    if not calls:
        st.info(t("ما فيه تسجيلات بعد. ارفعها من صفحة رفع التسجيلات.", "No recordings yet."))
        return
    q = st.text_input(t("بحث بالعميل أو الكلام", "Search by customer or words"))
    found = [c for c in calls if q.lower() in f"{stats.customer_of(c)} {c['transcript']}".lower()]
    for c in found[:20]:
        a = c["analysis"]
        with st.expander(f"#{c['id']} · {c['call_date']} · {stats.customer_of(c) or t('عميل غير مسجل', 'Unknown customer')}"
                         f" · {clock(a.get('duration'))} · {name(SENTIMENTS, a['sentiment'])}"):
            if c["audio_path"] and os.path.exists(c["audio_path"]):
                st.audio(c["audio_path"])
                if c["source"] == "demo":
                    st.caption(t("صوت آلي تجريبي", "Synthetic demo voice"))
            else:
                st.caption(t("ما فيه ملف صوتي لهذي المكالمة", "No audio file"))
            st.write(a["summary_" + lang()])
            st.button(t("النص والتقييم", "Transcript and score"), key=f"rec{c['id']}", on_click=open_call, args=(c["id"],))
