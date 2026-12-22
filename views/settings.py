"""الإعدادات (مرجعة من الواجهة الأصلية): اللغة والمنطقة الزمنية، ومعها كلمة المرور."""
import streamlit as st
import db
import demo
from i18n import lang, t
from ui import page_head

ZONES = ["Asia/Riyadh", "UTC"]


def set_language():
    st.session_state.lang_choice = "العربية" if st.session_state.set_lang == "ar" else "English"


def render(user):
    page_head(t("الإعدادات", "Settings"), t("إدارة تفضيلات مساحة العمل", "Manage your workspace preferences"))
    with st.container(border=True):
        st.subheader(t("إعدادات اللغة والمنطقة", "Language & regional preferences"))
        st.session_state.set_lang = lang()
        st.selectbox(t("لغة الواجهة", "Interface language"), ["ar", "en"], key="set_lang",
                     format_func={"ar": "العربية", "en": "English"}.get, on_change=set_language)
        saved = db.get_user(user["id"])["timezone"]
        zone = st.selectbox(t("المنطقة الزمنية", "Time zone"), ZONES, index=ZONES.index(saved) if saved in ZONES else 0)
        if zone != saved:
            db.set_timezone(user, zone)
        st.caption(t("المنطقة الزمنية تنحفظ كتفضيل، وأوقات المكالمات تتسجل بوقت الجهاز.",
                     "The time zone is stored as a preference; call times use the computer clock."))
    with st.form("password", clear_on_submit=True):
        st.subheader(t("تغيير كلمة المرور", "Change password"))
        new = st.text_input(t("كلمة المرور الجديدة (8 أحرف أو أكثر)", "New password (8+ characters)"), type="password")
        if st.form_submit_button(t("حفظ", "Save")):
            try:
                db.set_password(user, user["id"], new)
                st.success(t("تم التغيير", "Password changed"))
            except ValueError as e:
                st.error(str(e))
    if user["role"] == "supervisor":
        with st.container(border=True):
            st.subheader(t("البيانات التجريبية", "Demo data"))
            if any(u["is_demo"] for u in db.users()):
                ok = st.checkbox(t("متأكد من الحذف", "Yes, delete it"))
                if st.button(t("حذف البيانات التجريبية", "Delete demo data"), disabled=not ok):
                    demo.remove()
                    st.rerun()
            elif st.button(t("أضف بيانات تجريبية", "Add demo data")):
                demo.load(with_supervisor=False)
                st.rerun()
