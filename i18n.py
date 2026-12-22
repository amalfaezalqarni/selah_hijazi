"""ترجمة عربي / إنجليزي."""
import streamlit as st


def lang():
    return st.session_state.get("lang", "ar")


def t(ar, en):
    return ar if lang() == "ar" else en


EMOTIONS = {
    "angry": ("غاضب", "Angry"), "frustrated": ("محبط", "Frustrated"), "worried": ("قلقان", "Worried"),
    "disappointed": ("خايب أمله", "Disappointed"), "dissatisfied": ("غير راضي", "Dissatisfied"),
    "confused": ("محتار", "Confused"), "neutral": ("محايد", "Neutral"), "satisfied": ("راضي", "Satisfied"),
    "happy": ("مبسوط", "Happy"), "relieved": ("مرتاح", "Relieved"),
}
CATEGORIES = {
    "delay": ("تأخير الخدمة", "Delays"), "payment": ("مشاكل الدفع", "Payment"),
    "refund": ("الاسترجاع", "Refunds"), "technical": ("مشاكل تقنية", "Technical"),
    "support": ("ضعف الدعم", "Poor support"), "staff": ("تعامل الموظفين", "Staff behaviour"),
    "quality": ("جودة الخدمة", "Service quality"), "price": ("الأسعار", "Pricing"),
    "other": ("أخرى", "Other"),
}
SENTIMENTS = {"negative": ("سلبي", "Negative"), "neutral": ("محايد", "Neutral"), "positive": ("إيجابي", "Positive")}
PRIORITIES = {"High": ("عالية", "High"), "Medium": ("متوسطة", "Medium"), "Low": ("منخفضة", "Low")}


def name(table, key):
    return t(*table.get(key, (key, key)))
