"""رفع التسجيلات: ملف أو أكثر، ويتحلل كل ملف فعلياً."""
from datetime import date
import pandas as pd
import streamlit as st
import db
from agents.llm import AgentError
from i18n import t
from pipeline import process_recording
from ui import page_head


def render(user):
    page_head(t("رفع التسجيلات", "Audio upload"), t("WAV و MP3 و M4A", "WAV, MP3, M4A"))
    owner = user["id"]
    if user["role"] == "supervisor":
        people = {u["id"]: u["username"] for u in db.users() if u["role"] == "employee"}
        if not people:
            st.warning(t("أضف موظفين أولاً من صفحة الموظفين", "Add employees first on the Agents page"))
            return
        owner = st.selectbox(t("موظف المكالمة", "Agent on the call"), list(people), format_func=people.get)
    day = st.date_input(t("تاريخ المكالمة", "Call date"), date.today(), max_value=date.today())
    files = st.file_uploader(t("اسحب الملفات هنا", "Drop audio files here"), type=["wav", "mp3", "m4a"],
                             accept_multiple_files=True)
    if files and st.button(t("ابدأ التحليل", "Analyze"), type="primary"):
        for f in files:
            with st.status(f.name, expanded=True) as status:
                try:
                    call_id, existed = process_recording(f.getvalue(), f.name, owner, day,
                                                         lambda ar, en: st.write(t(ar, en)))
                    db.log_upload(owner, f.name, f.size, "processed", call_id)
                    note = t(" (محللة من قبل)", " (already analyzed)") if existed else ""
                    status.update(label=f"✅ {f.name} → #{call_id}{note}", state="complete")
                except (AgentError, Exception) as e:
                    db.log_upload(owner, f.name, f.size, "failed", error=str(e))
                    st.error(str(e))
                    status.update(label=f"❌ {f.name}", state="error")
    rows = db.uploads_for(user)
    if rows:
        st.subheader(t("الملفات المرفوعة", "Uploaded files"))
        st.dataframe(pd.DataFrame([{
            t("اسم الملف", "File"): r["name"], t("التاريخ", "Date"): r["uploaded"],
            t("الحجم MB", "Size MB"): round(r["size"] / 1e6, 2),
            t("الحالة", "Status"): t("تمت المعالجة", "Processed") if r["status"] == "processed" else t("فشل", "Failed"),
            t("المكالمة", "Call"): r["call_id"], t("الخطأ", "Error"): r["error"]} for r in rows]),
            hide_index=True, width="stretch")
