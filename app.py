import streamlit as st
import db
from i18n import t
from ui import style
import demo
from views import calls, dashboard, knowledge, me, settings, team, tools, upload

st.set_page_config(page_title="SELAH", page_icon="🎧", layout="wide")
st.sidebar.markdown('<div class="brand">🎧 SELAH<small>INTELLIGENCE PLATFORM</small></div>', unsafe_allow_html=True)
choice = st.sidebar.radio("Language / اللغة", ["العربية", "English"], key="lang_choice")
st.session_state.lang = "ar" if choice == "العربية" else "en"
style()


def sign_in():
    if not db.has_users():
        st.subheader(t("أول تشغيل: أنشئ حساب المشرف", "First run: create the supervisor account"))
        with st.form("setup"):
            u = st.text_input(t("اسم المستخدم", "Username"))
            p = st.text_input(t("كلمة المرور (8 أحرف أو أكثر)", "Password (8+ characters)"), type="password")
            if st.form_submit_button(t("إنشاء", "Create")):
                try:
                    db.add_user(u, p, "supervisor")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
        if st.button(t("أو جرّب التطبيق ببيانات تجريبية", "Or try the app with demo data")):
            with st.spinner(t("نجهّز البيانات التجريبية...", "Preparing demo data...")):
                demo.load(with_supervisor=True)
            st.rerun()
        return
    st.subheader(t("تسجيل الدخول", "Sign in"))
    kind = st.radio(t("أدخل بصفتك", "Sign in as"), ["employee", "supervisor"], horizontal=True,
                    format_func=lambda r: t("👤 موظف", "👤 Employee") if r == "employee" else t("🧭 مشرف", "🧭 Supervisor"))
    with st.form("login"):
        u = st.text_input(t("اسم المستخدم", "Username"))
        p = st.text_input(t("كلمة المرور", "Password"), type="password")
        if st.form_submit_button(t("دخول", "Sign in"), type="primary"):
            user = db.login(u, p)
            if user and user["role"] == kind:
                st.session_state.user = user
                st.session_state.page = "home"
                st.rerun()
            st.error(t("بيانات الدخول غير صحيحة، أو الحساب ما يتبع هذا النوع أو موقوف",
                       "Wrong credentials, wrong account type, or the account is disabled"))
    if any(x["is_demo"] for x in db.users()):
        st.info(t(f"حسابات تجريبية: المشرف demo_admin والموظف sara — كلمة المرور {demo.PASSWORD}",
                  f"Demo accounts: supervisor demo_admin, employee sara. Password {demo.PASSWORD}"))


user = st.session_state.get("user")
if not user:
    sign_in()
    st.stop()

row = db.get_user(user["id"])      # لو المشرف أوقف الحساب أو غيّره، يتحدث فوراً
if not row or not row["active"]:
    st.session_state.clear()
    st.rerun()
user = {k: row[k] for k in ("id", "username", "role", "team")}
boss = user["role"] == "supervisor"
mine = {} if boss else {
    "card": ("🪪", t("بطاقتي", "My card"), me.card_page),
    "training": ("🎓", t("التدريب", "Training"), me.training),
    "evaluation": ("⭐", t("تقييمي", "My evaluation"), me.evaluation),
    "recordings": ("🎙️", t("تسجيلاتي", "My recordings"), me.recordings)}
boss_pages = {} if not boss else {
    "control": ("🧭", t("لوحة المشرف", "Control panel"), team.control),
    "customers": ("🧑‍🤝‍🧑", t("العملاء", "Customers"), team.customers)}
pages = {"home": ("📊", t("لوحة المعلومات", "Dashboard"), dashboard.home),
         **boss_pages, **mine,
         "calls": ("🎧", t("المكالمات", "Calls"), calls.listing),
         "upload": ("☁️", t("رفع التسجيلات", "Audio upload"), upload.render),
         "detail": ("✅", t("الجودة والتدريب", "QA & coaching"), calls.detail),
         "insights": ("💡", t("المشاكل والتوصيات", "Insights"), dashboard.insights_page),
         "knowledge": ("📚", t("قاعدة المعرفة", "Knowledge base"), knowledge.render),
         "settings": ("⚙️", t("الإعدادات", "Settings"), settings.render),
         "reports": ("📈", t("التقارير", "Reports"), dashboard.reports_page),
         **({"agents": ("👥", t("الموظفون", "Agents"), team.agents)} if boss else {}),
         "tools": ("🧪", t("أدوات التحليل", "Analysis tools"), tools.render)}
current = st.session_state.get("page", "home")
current = current if current in pages else "home"
for key, (icon, label, _) in pages.items():
    st.sidebar.button(f"{icon} {label}", key=f"nav_{key}", type="primary" if key == current else "secondary",
                      on_click=st.session_state.update, kwargs={"page": key})
role = t("المشرف", "Supervisor") if boss else t("موظف", "Employee")
st.sidebar.divider()
st.sidebar.write(f"👤 {user['username']} · {role}")
if st.sidebar.button(t("خروج", "Sign out")):
    st.session_state.clear()      # يمسح النصوص والنتائج عشان ما يشوفها المستخدم التالي
    st.rerun()

if any(x["is_demo"] for x in db.users()):
    st.caption(t("🧪 فيه بيانات تجريبية (مو حقيقية). المشرف يقدر يحذفها من الإعدادات.",
                 "🧪 Demo (not real) data is present. A supervisor can delete it in Settings."))
pages[current][2](user)
