import streamlit as st
import db
from i18n import t
from ui import style
from views import calls, dashboard, knowledge, tools, upload

st.set_page_config(page_title="SELAH", page_icon="🎧", layout="wide")
st.sidebar.markdown('<div class="brand">🎧 SELAH<small>INTELLIGENCE PLATFORM</small></div>', unsafe_allow_html=True)
choice = st.sidebar.radio("Language / اللغة", ["العربية", "English"],
                          index=0 if st.session_state.get("lang", "ar") == "ar" else 1)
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
        return
    with st.form("login"):
        u = st.text_input(t("اسم المستخدم", "Username"))
        p = st.text_input(t("كلمة المرور", "Password"), type="password")
        if st.form_submit_button(t("دخول", "Sign in"), type="primary"):
            user = db.login(u, p)
            if user:
                st.session_state.user = user
                st.rerun()
            st.error(t("بيانات الدخول غير صحيحة", "Wrong username or password"))


user = st.session_state.get("user")
if not user:
    sign_in()
    st.stop()

boss = user["role"] == "supervisor"
pages = {"home": ("📊", t("لوحة المعلومات", "Dashboard"), dashboard.home),
         "calls": ("🎧", t("المكالمات", "Calls"), calls.listing),
         "upload": ("☁️", t("رفع التسجيلات", "Audio upload"), upload.render),
         "detail": ("✅", t("الجودة والتدريب", "QA & coaching"), calls.detail),
         "insights": ("💡", t("المشاكل والتوصيات", "Insights"), dashboard.insights_page),
         "knowledge": ("📚", t("قاعدة المعرفة", "Knowledge base"), knowledge.render),
         "reports": ("📈", t("التقارير", "Reports"), dashboard.reports_page),
         **({"agents": ("👥", t("الموظفون", "Agents"), dashboard.agents_page)} if boss else {}),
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

pages[current][2](user)
