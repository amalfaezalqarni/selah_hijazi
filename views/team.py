"""صفحات المشرف: لوحة التحكم، العملاء، الموظفين (بطاقات، بيانات، تقارير)."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import pandas as pd
import plotly.express as px
import streamlit as st
import db
import reports
import stats
from i18n import CATEGORIES, SENTIMENTS, lang, name, t
from lessons import LESSONS
from ui import BLUE, GREEN, RED, YELLOW, block, chart, esc, page_head, stat_cards
from views import dashboard
from views.me import employee_card, show


def guard(user):
    if user["role"] != "supervisor":
        st.error("403")
        st.stop()


def person_name(u):
    return u["full_name"] or u["username"]


def employees():
    return [u for u in db.users() if u["role"] == "employee"]


def words_view(calls, key):
    words = stats.top_words(calls)
    if not words:
        st.caption(t("ما فيه بيانات", "No data"))
        return
    df = pd.DataFrame(words, columns=["word", "n"])
    fig = px.bar(df[::-1], x="n", y="word", orientation="h", labels={"word": "", "n": t("التكرار", "Count")})
    chart(fig, 380, key)


def performance(people, calls):
    rows = []
    for u in people:
        mine = [c for c in calls if c["user_id"] == u["id"]]
        s = stats.summary(mine)
        rows.append({"id": u["id"], "name": person_name(u), "team": u["team"], "calls": s["calls"],
                     "customers": s["customers"], "qa": s["qa"], "satisfaction": s["satisfaction"],
                     "negative": s["negative"], "unresolved": s["unresolved"], "followups": s["followups"]})
    return rows


HEAD = {"name": ("الموظف", "Employee"), "team": ("الفريق", "Team"), "calls": ("المكالمات", "Calls"),
        "customers": ("العملاء", "Customers"), "qa": ("الجودة %", "QA %"), "satisfaction": ("الرضا %", "Satisfaction %"),
        "negative": ("سلبية", "Negative"), "unresolved": ("غير محلولة", "Unresolved"),
        "followups": ("متابعات", "Follow-ups")}


def control(user):
    guard(user)
    page_head(t("لوحة المشرف", "Control panel"), t("أداء الموظفين والعملاء", "Employee and customer overview"))
    people, every = employees(), db.calls_for(user)
    everything = t("الكل", "All")
    a, b, c, d = st.columns(4)
    days = a.selectbox(t("الفترة", "Period"), [7, 30, 0], index=1,
                       format_func=lambda n: t(f"آخر {n} يوم", f"Last {n} days") if n else everything)
    group = b.selectbox(t("الفريق", "Team"), [everything] + sorted({u["team"] for u in people if u["team"]}))
    chosen = c.multiselect(t("الموظفين", "Employees"), [u["id"] for u in people],
                           format_func={u["id"]: person_name(u) for u in people}.get, placeholder=everything)
    order = d.selectbox(t("رتّب حسب", "Sort by"), ["qa", "satisfaction", "calls", "negative", "followups", "name"],
                        format_func=lambda k: t(*HEAD[k]))
    low_first = st.toggle(t("الأقل أولاً", "Lowest first"))
    people = [u for u in people if (group == everything or u["team"] == group) and (not chosen or u["id"] in chosen)]
    ids = {u["id"] for u in people}
    since = str(date.today() - timedelta(days=days)) if days else ""
    calls = [x for x in every if x["user_id"] in ids and x["call_date"] > since]
    if not people:
        st.info(t("أضف موظفين من صفحة الموظفين", "Add employees on the Agents page"))
        return
    s = stats.summary(calls)
    stat_cards([(t("الموظفين", "Employees"), len(people), BLUE), (t("المكالمات", "Calls"), s["calls"], BLUE),
                (t("العملاء", "Customers"), s["customers"], BLUE), (t("متوسط الجودة", "Average QA"), show(s["qa"], "%"), GREEN),
                (t("الرضا", "Satisfaction"), show(s["satisfaction"], "%"), GREEN),
                (t("متابعات معلقة", "Open follow-ups"), s["followups"], RED)])
    rows = performance(people, calls)
    missing = [r for r in rows if r[order] is None]
    rows = sorted((r for r in rows if r[order] is not None), key=lambda r: r[order],
                  reverse=not low_first and order != "name") + missing
    st.subheader(t("أداء الموظفين", "Employee performance"))
    table = pd.DataFrame(rows).drop(columns="id").rename(columns={k: t(*v) for k, v in HEAD.items()})
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button(t("تنزيل الجدول CSV", "Download CSV"), reports.to_csv(table), "team.csv", "text/csv")
    if not calls:
        return
    a, b = st.columns(2)
    with a.container(border=True):
        st.subheader(t("الجودة والرضا لكل موظف", "QA and satisfaction by employee"))
        df = pd.DataFrame([{"e": r["name"], "m": t(*HEAD[k]), "v": r[k]} for r in rows for k in ("qa", "satisfaction")
                           if r[k] is not None])
        chart(px.bar(df, x="e", y="v", color="m", barmode="group", range_y=[0, 100],
                     labels={"e": "", "v": "%", "m": ""}), 300, "ctl_perf")
        st.subheader(t("مشاعر العملاء", "Customer sentiment"))
        counts = Counter(x["analysis"]["sentiment"] for x in calls)
        df = pd.DataFrame({"s": [name(SENTIMENTS, k) for k in SENTIMENTS], "n": [counts[k] for k in SENTIMENTS]})
        chart(px.pie(df, names="s", values="n", hole=.6, color="s", color_discrete_map={
            name(SENTIMENTS, "positive"): GREEN, name(SENTIMENTS, "neutral"): YELLOW,
            name(SENTIMENTS, "negative"): RED}), 260, "ctl_pie")
    with b.container(border=True):
        st.subheader(t("أكثر الكلمات تكراراً عند العملاء", "Words customers repeat most"))
        words_view(calls, "ctl_words")
        st.subheader(t("أكثر الشكاوى", "Top complaints"))
        cats = Counter(x["category"] for c in calls for x in c["analysis"]["complaints"]).most_common(6)
        block("".join(f"<div class='row'><span>{esc(name(CATEGORIES, k))}</span><b>{v}</b></div>" for k, v in cats)
              or "—")


def customers(user):
    guard(user)
    page_head(t("العملاء", "Customers"), t("العملاء اللي يجون عند كل موظف", "Customers handled by each employee"))
    calls, people = db.calls_for(user), {u["id"]: person_name(u) for u in employees()}
    if not calls:
        st.info(t("ما فيه مكالمات بعد", "No calls yet"))
        return
    everything = t("الكل", "All")
    a, b, c = st.columns(3)
    who = a.selectbox(t("الموظف", "Employee"), [0, *people], format_func=lambda i: people.get(i, everything))
    q = b.text_input(t("بحث باسم أو جوال العميل", "Search customer name or phone"))
    mood = c.selectbox(t("المشاعر", "Sentiment"), [everything, *SENTIMENTS],
                       format_func=lambda k: name(SENTIMENTS, k) if k in SENTIMENTS else k)
    found = [x for x in calls if (not who or x["user_id"] == who)
             and q.lower() in f"{x['customer_name']} {x['customer_phone']}".lower()
             and (mood == everything or x["analysis"]["sentiment"] == mood)]
    groups = defaultdict(list)
    for x in found:
        groups[(x["user_id"], stats.customer_of(x) or t("غير مسجل", "Unknown"))].append(x)
    st.dataframe(pd.DataFrame([{
        t("العميل", "Customer"): customer, t("الموظف", "Employee"): people.get(uid, "—"),
        t("المكالمات", "Calls"): len(rows), t("آخر تواصل", "Last call"): max(r["call_date"] for r in rows),
        t("الرضا %", "Satisfaction %"): stats.summary(rows)["satisfaction"],
        t("آخر موضوع", "Latest topic"): max(rows, key=lambda r: r["call_date"])["analysis"]["summary_" + lang()]}
        for (uid, customer), rows in sorted(groups.items(), key=lambda g: -len(g[1]))]), hide_index=True, width="stretch")
    if found:
        with st.expander(t("تعديل بيانات مكالمة / نقلها لموظف", "Edit call details or move it")):
            call = st.selectbox(t("المكالمة", "Call"), found,
                                format_func=lambda x: f"#{x['id']} · {x['username']} · {stats.customer_of(x)}")
            with st.form(f"call_{call['id']}"):
                n = st.text_input(t("اسم العميل", "Customer name"), call["customer_name"])
                p = st.text_input(t("جوال العميل", "Customer phone"), call["customer_phone"])
                ids = list(people)
                owner = st.selectbox(t("الموظف", "Employee"), ids, format_func=people.get,
                                     index=ids.index(call["user_id"]) if call["user_id"] in ids else 0)
                if st.form_submit_button(t("حفظ", "Save")):
                    try:
                        db.update_call(user, call["id"], customer_name=n, customer_phone=p, user_id=owner)
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))
    st.subheader(t("أكثر الكلمات تكراراً (حسب الفرز)", "Most repeated words (filtered)"))
    words_view(found, "cus_words")


def pick(label, key):
    people = {u["id"]: u for u in employees()}
    if not people:
        st.info(t("ما فيه موظفين", "No employees"))
        return None
    uid = st.selectbox(label, list(people), format_func=lambda i: person_name(people[i]), key=key)
    return people[uid]


def cards_tab(user):
    person = pick(t("اختر الموظف", "Employee"), "card_pick")
    if not person:
        return
    calls = [c for c in db.calls_for(user) if c["user_id"] == person["id"]]
    employee_card(person, calls, boss=True)
    with st.form(f"private_{person['id']}"):
        note = st.text_area(t("ملاحظة خاصة بالمشرف (الموظف ما يشوفها)", "Private supervisor note"), person["private_note"])
        if st.form_submit_button(t("حفظ الملاحظة", "Save note")):
            db.update_user(user, person["id"], private_note=note)
            st.rerun()
    done = db.training_for(person["id"])
    lesson = st.selectbox(t("كلّفه بدرس", "Assign a lesson"), list(LESSONS),
                          format_func=lambda k: LESSONS[k][0 if lang() == "ar" else 1])
    if st.button(t("تكليف", "Assign")):
        db.assign_lesson(user, person["id"], lesson)
        st.rerun()
    if done:
        st.dataframe(pd.DataFrame([{t("الدرس", "Lesson"): LESSONS[k][0 if lang() == "ar" else 1],
                                    t("النتيجة", "Score"): v["score"], t("تاريخ الإنجاز", "Done"): v["done_at"],
                                    t("كلفه", "Assigned by"): v["assigned_by"]} for k, v in done.items() if k in LESSONS]),
                     hide_index=True, width="stretch")


def manage_tab(user):
    q = st.text_input(t("بحث في الموظفين", "Search employees"), key="mg_q")
    everyone = [u for u in db.users() if q.lower() in " ".join(str(v) for v in u.values()).lower()]
    cols = ["id", "username", "full_name", "role", "team", "job_title", "shift", "phone", "email", "active"]
    st.dataframe(pd.DataFrame(everyone, columns=cols), hide_index=True, width="stretch")
    if not everyone:
        return
    by_id = {u["id"]: u for u in everyone}
    uid = st.selectbox(t("عدّل بيانات", "Edit"), list(by_id), format_func=lambda i: person_name(by_id[i]))
    u, me = by_id[uid], uid == user["id"]
    with st.form(f"edit_{uid}"):
        a, b = st.columns(2)
        values = {key: box.text_input(label, u[key]) for box, key, label in (
            (a, "username", t("اسم المستخدم", "Username")), (b, "full_name", t("الاسم الكامل", "Full name")),
            (a, "job_title", t("المسمى الوظيفي", "Job title")), (b, "team", t("الفريق", "Team")),
            (a, "shift", t("الوردية", "Shift")), (b, "join_date", t("تاريخ الانضمام", "Join date")),
            (a, "phone", t("الجوال", "Phone")), (b, "email", t("البريد", "Email")))}
        values["role"] = a.selectbox(t("الدور", "Role"), ["employee", "supervisor"],
                                     index=["employee", "supervisor"].index(u["role"]), disabled=me)
        values["active"] = int(b.checkbox(t("الحساب نشط", "Account active"), bool(u["active"]), disabled=me))
        password = st.text_input(t("كلمة مرور جديدة (اتركها فاضية لو ما تبغى تغيرها)", "New password (optional)"),
                                 type="password")
        if st.form_submit_button(t("حفظ التعديلات", "Save changes"), type="primary"):
            try:
                if password and len(password) < 8:
                    raise ValueError(t("كلمة المرور 8 أحرف أو أكثر", "Password needs 8+ characters"))
                db.update_user(user, uid, **values)
                if password:
                    db.set_password(user, uid, password)
                st.success(t("انحفظت", "Saved"))
            except ValueError as e:
                st.error(str(e))
    if not me:
        ok = st.checkbox(t("أبغى أحذف الحساب وكل مكالماته نهائياً", "Permanently delete this account and its calls"),
                         key=f"delok{uid}")
        if st.button(t("حذف الموظف", "Delete employee"), disabled=not ok):
            db.delete_user(user, uid)
            st.rerun()


def report_tab(user):
    person = pick(t("تقرير الموظف", "Employee report"), "rep_pick")
    if not person:
        return
    calls = [c for c in db.calls_for(user) if c["user_id"] == person["id"]]
    if not calls:
        st.info(t("ما فيه مكالمات لهذا الموظف", "No calls for this employee"))
        return
    s = stats.summary(calls)
    stat_cards([(t("المكالمات", "Calls"), s["calls"], BLUE), (t("الجودة", "QA"), show(s["qa"], "%"), GREEN),
                (t("الرضا", "Satisfaction"), show(s["satisfaction"], "%"), GREEN), (t("سلبية", "Negative"), s["negative"], RED)])
    table = pd.DataFrame([{t("رقم", "ID"): c["id"], t("التاريخ", "Date"): c["call_date"],
                           t("العميل", "Customer"): stats.customer_of(c), t("الجودة", "QA"): c["analysis"].get("qa_score"),
                           t("المشاعر", "Sentiment"): name(SENTIMENTS, c["analysis"]["sentiment"]),
                           t("الملخص", "Summary"): c["analysis"]["summary_" + lang()]} for c in calls])
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button(t("تنزيل تقرير الموظف CSV", "Download report CSV"), reports.to_csv(table),
                       f"employee_{person['id']}.csv", "text/csv")
    st.subheader(t("أكثر كلمات عملائه", "His or her customers' top words"))
    words_view(calls, "rep_words")


def agents(user):
    guard(user)
    tabs = st.tabs([t("الأداء", "Performance"), t("بطاقات الموظفين", "Employee cards"),
                    t("إدارة البيانات", "Manage data"), t("تقرير موظف", "Employee report")])
    with tabs[0]:
        dashboard.agents_page(user)      # الواجهة الأصلية كما هي
    with tabs[1]:
        cards_tab(user)
    with tabs[2]:
        manage_tab(user)
    with tabs[3]:
        report_tab(user)
