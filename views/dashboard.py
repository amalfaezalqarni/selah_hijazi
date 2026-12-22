"""لوحة المعلومات والمشاكل والتوصيات والموظفين والتقارير. الموظف يشوف مكالماته فقط."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import db
import reports
from agents.insights import MIN_CALLS, build_insights, team_metrics
from agents.llm import AgentError
from agents.recommend import cached_report, make_report, signature
from i18n import CATEGORIES, EMOTIONS, PRIORITIES, SENTIMENTS, lang, name, t
from ui import BLUE, GREEN, RED, YELLOW, block, chart, esc, page_head
from views.calls import open_call


def get_insights(calls, scope):
    """Agent 2 مخزن مؤقتاً: ما يعاد إلا لو تغيرت المكالمات."""
    key = (tuple((c["id"], c["call_date"], str(c["analysis"])) for c in calls), str(pd.Timestamp.today().date()))
    saved = st.session_state.get(f"ins_{scope}")
    if not saved or saved[0] != key:
        with st.spinner(t("Agent 2 يبحث عن المشاكل المتكررة...", "Agent 2 is detecting recurring problems...")):
            saved = st.session_state[f"ins_{scope}"] = (key, build_insights(calls))
    return saved[1]


def home(user):
    """لوحة المعلومات: نفس ترتيب SELAH لكن من المكالمات المحللة."""
    page_head(t("لوحة المعلومات", "Dashboard"), t("المؤشرات والاتجاهات والتنبيهات", "Key metrics, trends and alerts"))
    every = db.calls_for(user)
    days = st.selectbox(t("النطاق الزمني", "Date range"), [7, 30, 0], index=1,
                        format_func=lambda d: t(f"آخر {d} يوم", f"Last {d} days") if d else t("الكل", "All time"))
    today = date.today()

    def window(start, end):
        return [c for c in every if start < date.fromisoformat(c["call_date"]) <= end]

    calls = window(today - timedelta(days=days), today) if days else every
    before = window(today - timedelta(days=2 * days), today - timedelta(days=days)) if days else []
    if not calls:
        st.info(t("ما فيه مكالمات في هذي الفترة. ابدأ من صفحة رفع التسجيلات.", "No calls yet. Start on Audio upload."))
        return

    def metrics(rows):
        if not rows:
            return None
        qa = [c["analysis"]["qa_score"] for c in rows if c["analysis"].get("qa_score") is not None]
        return {"sat": round(100 - sum(c["analysis"]["score"] for c in rows) / len(rows)),
                "qa": round(sum(qa) / len(qa)) if qa else None, "total": len(rows),
                "alerts": sum(bool(alerts_of(c)) for c in rows)}

    now, old = metrics(calls), metrics(before)
    cards = [("sat", t("رضا العملاء", "Customer satisfaction"), "%"), ("qa", t("متوسط تقييم الجودة", "Average QA score"), "%"),
             ("total", t("إجمالي المكالمات", "Total calls"), ""), ("alerts", t("التنبيهات الحرجة", "Critical alerts"), "")]
    for col, (key, title, unit) in zip(st.columns(4), cards):
        value = "—" if now[key] is None else f"{now[key]}{unit}"
        delta = now[key] - old[key] if old and now[key] is not None and old[key] is not None else None
        col.metric(title, value, delta, delta_color="inverse" if key == "alerts" else "normal", border=True)

    a, b, c = st.columns([1.2, .9, 1])
    with a.container(border=True):
        st.subheader(t("اتجاه رضا العملاء", "Satisfaction trend"))
        df = pd.DataFrame([{"d": x["call_date"], "v": 100 - x["analysis"]["score"]} for x in calls])
        df = df.groupby("d", as_index=False).v.mean()
        fig = px.line(df, x="d", y="v", markers=True, range_y=[0, 105], labels={"d": "", "v": "%"})
        fig.update_xaxes(type="category")
        chart(fig)
    with b.container(border=True):
        st.subheader(t("توزيع مشاعر المكالمات", "Sentiment distribution"))
        counts = Counter(x["analysis"]["sentiment"] for x in calls)
        keys = ["positive", "neutral", "negative"]
        fig = go.Figure(go.Pie(labels=[name(SENTIMENTS, k) for k in keys], values=[counts[k] for k in keys],
                               hole=.65, marker=dict(colors=[GREEN, YELLOW, RED]), sort=False))
        chart(fig)
    with c.container(border=True):
        st.subheader(t("أبرز الموضوعات", "Trending topics"))
        words = Counter(k for x in calls for k in x["analysis"]["keywords"]).most_common(12)
        top = words[0][1] if words else 1
        block("<div style='text-align:center;line-height:2.4'>" + " &nbsp; ".join(
            f"<span style='font-size:{13 + 14 * v / top:.0f}px;color:{BLUE if v == top else '#516276'}'>{esc(k)}</span>"
            for k, v in words) + "</div>")

    def ranking(box, title, rows, color):
        with box.container(border=True):
            st.subheader(title)
            block("".join(f"<div class='row'><span>{i}. {esc(n)}</span><b style='color:{color}'>{v:.0f}%</b></div>"
                          for i, (n, v) in enumerate(rows, 1)) or t("ما فيه بيانات كافية", "Not enough data"))

    per = defaultdict(list)
    for x in calls:
        if x["analysis"].get("qa_score") is not None:
            per[x["username"]].append(x["analysis"]["qa_score"])
    avg = sorted(((n, sum(v) / len(v)) for n, v in per.items() if len(v) >= MIN_CALLS), key=lambda r: -r[1])
    a, b, c = st.columns([1, 1, 1.25])
    if user["role"] == "supervisor":
        ranking(a, t("أفضل الموظفين أداءً", "Top agents (QA)"), [r for r in avg if r[1] >= 70][:4], GREEN)
        ranking(b, t("موظفون بحاجة إلى تدريب", "Agents to coach (QA)"), [r for r in avg if r[1] < 70][::-1][:4], RED)
        st.caption(t(f"الترتيب يظهر للموظف اللي عنده {MIN_CALLS} مكالمات مقيمة أو أكثر",
                     f"Ranking needs at least {MIN_CALLS} scored calls per agent"))
    with c.container(border=True):
        flagged = [(x, "، ".join(alerts_of(x))) for x in calls if alerts_of(x)]
        st.subheader(t("التنبيهات الحرجة", "Critical alerts") + f" ({len(flagged)})")
        for i, (x, why) in enumerate(flagged[:5]):
            st.button(f"⚠️ #{x['id']} · {why} · {x['call_date']}", key=f"al{i}", on_click=open_call, args=(x["id"],))
        if not flagged:
            st.caption(t("ما فيه تنبيهات", "No alerts"))


def alerts_of(call):
    a, out = call["analysis"], []
    if a["score"] >= 85:
        out.append(t("مشاعر سلبية حادة", "Extreme negative sentiment"))
    if a.get("manager_requested"):
        out.append(t("طلب المدير", "Asked for a manager"))
    return out


def problems_view(ins):
    if not ins["sufficient"]:
        st.warning(t(f"نحتاج {MIN_CALLS} مكالمات على الأقل قبل استخراج المشاكل المتكررة (عندك {ins['total']})",
                     f"At least {MIN_CALLS} calls are needed for insights (you have {ins['total']})"))
        return
    if not ins["recurring"]:
        st.info(t("ما فيه مشاكل متكررة", "No recurring problems"))
        return
    st.dataframe(pd.DataFrame([{
        t("المشكلة", "Problem"): p["title_" + lang()], t("التصنيف", "Category"): name(CATEGORIES, p["category"]),
        t("مكالمات", "Calls"): p["calls"],
        t("المشاعر", "Emotions"): ", ".join(f"{name(EMOTIONS, k)} ({v})" for k, v in p["emotions"].items()),
        t("متوسط الغضب", "Avg anger"): p["avg_score"],
        t("الاتجاه", "Trend"): t("⬆️ صاعد", "⬆️ Rising") if p["rising"] else "—",
        t("الخطورة", "Criticality"): p["criticality"], t("الأولوية", "Priority"): name(PRIORITIES, p["priority"]),
    } for p in ins["recurring"]]), hide_index=True, width="stretch")
    st.caption(t("الخطورة = الانتشار (50) + شدة الغضب (40) + الاتجاه الصاعد (10)",
                 "Criticality = frequency (50) + anger (40) + rising trend (10)"))
    if ins["trend"]:
        st.subheader(t("تكرار المشاكل عبر الأسابيع", "Problem frequency over time"))
        tr = pd.DataFrame(ins["trend"])
        tr["category"] = tr.category.map(lambda c: name(CATEGORIES, c))
        fig = px.line(tr, x="week", y="calls", color="category", markers=True,
                      labels={"week": t("الأسبوع", "Week"), "calls": t("مكالمات", "Calls"), "category": ""})
        fig.update_xaxes(type="category", categoryorder="category ascending")
        st.plotly_chart(fig, width="stretch")
        st.caption(t("الأسبوع الحالي ممكن يكون ناقص", "The current week may be incomplete"))


def recommendations_view(ins, scope):
    report, stale = cached_report(scope, ins)
    if st.button(t("ولّد التوصيات (Agent 3)", "Generate recommendations (Agent 3)"), type="primary",
                 key=f"rec_{scope}", disabled=not ins["recurring"] or not ins["sufficient"]):
        try:
            with st.spinner(t("Agent 3 يكتب التوصيات...", "Agent 3 is writing recommendations...")):
                report, stale = make_report(scope, ins), False
        except AgentError as e:
            st.error(str(e))
    if not ins["sufficient"] or not ins["recurring"]:
        st.info(t("التوصيات تظهر لما تتوفر بيانات كافية ومشاكل متكررة",
                  "Recommendations need enough calls and recurring problems"))
        return None
    if stale:
        st.warning(t("وصلت مكالمات جديدة، أعد توليد التوصيات", "Data changed; regenerate the recommendations"))
        return None
    if not report:
        return None
    st.subheader(t("ملخص الإدارة", "Management insights"))
    st.write(report["summary_" + lang()])
    for r in report["recommendations"]:
        icon = {"High": "🔴", "Medium": "🟡", "Low": "🟢"}[r["priority"]]
        with st.expander(f"{icon} {name(PRIORITIES, r['priority'])} · {r['problem_' + lang()]} ({r['calls']})",
                         expanded=r["priority"] == "High"):
            st.write(t("**للموظف:** ", "**Employee:** ") + r["action_employee_" + lang()])
            st.write(t("**للإدارة:** ", "**Management:** ") + r["action_management_" + lang()])
            st.write(t("**الأثر المتوقع:** ", "**Expected impact:** ") + r["impact_" + lang()])
    return report


def followups(user, calls):
    open_calls = [c for c in calls if c["analysis"]["negative_experience"] and not c["followed_up"]]
    if not open_calls:
        st.success(t("ما فيه مكالمات تحتاج متابعة", "Nothing needs follow-up"))
    for c in sorted(open_calls, key=lambda c: -c["analysis"]["score"])[:30]:
        a, b = st.columns([5, 1])
        who = f" · {c['username']}" if user["role"] == "supervisor" else ""
        a.error(f"#{c['id']}{who} · {c['call_date']} · {c['analysis']['summary_' + lang()]}")
        if b.button(t("تمت المتابعة", "Done"), key=f"fu{c['id']}"):
            db.mark_followed(user, c["id"])
            st.rerun()


def reports_view(ins, calls, scope):
    report, stale = cached_report(scope, ins)
    report = None if stale or not ins["sufficient"] else report
    rows = [{"id": c["id"], "date": c["call_date"], "employee": c["username"], "team": c["team"],
             "sentiment": c["analysis"]["sentiment"], "emotion": c["analysis"]["emotion"],
             "score": c["analysis"]["score"], "summary": c["analysis"]["summary_" + lang()],
             "complaints": " | ".join(x["title_" + lang()] for x in c["analysis"]["complaints"])} for c in calls]
    st.download_button(t("تنزيل المكالمات CSV", "Download calls CSV"), reports.to_csv(rows), "calls.csv", "text/csv")
    if report:
        st.download_button(t("تنزيل التوصيات CSV", "Download recommendations CSV"),
                           reports.to_csv(report["recommendations"]), "recommendations.csv", "text/csv")
    key = f"pdf_{scope}"
    stamp = (signature(ins), lang(), bool(report))
    if st.button(t("جهّز تقرير PDF", "Prepare PDF report"), key=f"mk_{scope}"):
        st.session_state[key] = (stamp, reports.to_pdf(ins, report))
    if key in st.session_state and st.session_state[key][0] == stamp:
        st.download_button(t("تنزيل PDF", "Download PDF"), st.session_state[key][1],
                           "cx_report.pdf", "application/pdf")


def users_admin():
    with st.form("new_user", clear_on_submit=True):
        u = st.text_input(t("اسم المستخدم", "Username"))
        p = st.text_input(t("كلمة المرور (8 أحرف أو أكثر)", "Password (8+ characters)"), type="password")
        role = st.selectbox(t("الدور", "Role"), ["employee", "supervisor"])
        team = st.text_input(t("الفريق", "Team"))
        if st.form_submit_button(t("إضافة", "Add user")):
            try:
                db.add_user(u, p, role, team)
                st.success(t("تمت الإضافة", "User added"))
            except ValueError as e:
                st.error(str(e))
    st.dataframe(pd.DataFrame(db.users()), hide_index=True, width="stretch")


def insights_page(user):
    page_head(t("المشاكل والتوصيات", "Insights & recommendations"), "Agent 2 · Agent 3")
    calls = db.calls_for(user)
    if not calls:
        st.info(t("ما فيه مكالمات محللة بعد", "No analyzed calls yet"))
        return
    scope = "org" if user["role"] == "supervisor" else f"user:{user['id']}"
    ins = get_insights(calls, scope)
    tabs = st.tabs([t("المشاكل والاتجاهات", "Problems & trends"), t("التوصيات", "Recommendations"),
                    t("تحتاج متابعة", "Follow-up")])
    with tabs[0]:
        problems_view(ins)
    with tabs[1]:
        recommendations_view(ins, scope)
    with tabs[2]:
        followups(user, calls)


def agents_page(user):
    if user["role"] != "supervisor":
        st.error("403")
        return
    page_head(t("الموظفون", "Agents"), t("الأداء والتدريب", "Performance and coaching"))
    calls = db.calls_for(user)
    if calls:
        st.caption(t("الفرق = نسبة المكالمات السلبية ناقص المتوقع لنفس أنواع المشاكل عند الآخرين. أقل من صفر أفضل.",
                     "Difference = negative rate minus the rate others get on the same problem types."))
        for title, key in ((t("الموظفين", "Employees"), "username"), (t("الفرق", "Teams"), "team")):
            st.subheader(title)
            rows = team_metrics(calls, key)
            for r in rows:
                qa = [c["analysis"]["qa_score"] for c in calls
                      if (c[key] or "-") == r["name"] and c["analysis"].get("qa_score") is not None]
                r["avg_qa_%"] = round(sum(qa) / len(qa)) if qa else None
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    with st.expander(t("إضافة مستخدم", "Add user")):
        users_admin()


def reports_page(user):
    page_head(t("التقارير والتصدير", "Reports & export"), "PDF · CSV")
    calls = db.calls_for(user)
    if not calls:
        st.info(t("ما فيه مكالمات محللة بعد", "No analyzed calls yet"))
        return
    scope = "org" if user["role"] == "supervisor" else f"user:{user['id']}"
    reports_view(get_insights(calls, scope), calls, scope)
    st.caption(t("تقرير المكالمة الواحدة تلقاه في صفحة المكالمة", "Single-call reports are on the call page"))
