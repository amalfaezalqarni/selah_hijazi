"""قاعدة المعرفة: إجراءات وإرشادات يستخدمها تقييم الجودة."""
import io
import streamlit as st
import db
from agents.qa import DOC_LIMIT
from i18n import t
from ui import page_head


def extract(f):
    ext = f.name.rsplit(".", 1)[-1].lower()
    data = io.BytesIO(f.getvalue())
    if ext == "pdf":
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(data).pages)
    if ext == "docx":
        from docx import Document
        return "\n".join(p.text for p in Document(data).paragraphs)
    return f.getvalue().decode("utf-8")


def render(user):
    page_head(t("إدارة قاعدة المعرفة", "Knowledge base"), t("إجراءات وإرشادات المكالمات", "SOPs and guidelines"))
    if user["role"] == "supervisor":
        with st.form("doc", clear_on_submit=True):
            f = st.file_uploader(t("ملف المستند", "Document file"), type=["pdf", "docx", "txt"])
            if st.form_submit_button(t("إضافة مستند", "Add document"), type="primary") and f:
                try:
                    content = extract(f).strip()
                    if not content:
                        raise ValueError(t("ما قدرت أستخرج نص من الملف", "No text found in the file"))
                    db.add_document(user, f.name, f.name.rsplit(".", 1)[-1].upper(), content)
                except Exception as e:
                    st.error(str(e))
    docs = db.documents()
    for d in docs:
        a, b = st.columns([6, 1])
        a.write(f"📄 **{d['name']}** · {d['type']} · {d['uploaded']}")
        if user["role"] == "supervisor" and b.button(t("حذف", "Remove"), key=f"del{d['id']}"):
            db.delete_document(user, d["id"])
            st.rerun()
    if not docs:
        st.info(t("ما فيه مستندات. بدونها ما يتقيم بند إخلاء المسؤولية.",
                  "No documents. Disclaimers are not scored without them."))
    elif sum(len(d["content"]) for d in docs) > DOC_LIMIT:
        st.warning(t(f"التقييم يقرأ أول {DOC_LIMIT} حرف فقط (الأحدث أولاً)، فاختصر الإرشادات",
                     f"Only the first {DOC_LIMIT} characters are used (newest first)"))
