"""مقياس الغضب من 0 إلى 100 لكل كلمة."""
import json, re
from collections import defaultdict
import streamlit as st
from models import qwen


def norm(w):
    w = re.sub(r"[\u064B-\u0652\u0640]", "", w)
    w = re.sub(r"[^\w]", "", w)
    return w.translate(str.maketrans("أإآىة", "اااير"[:4] + "ه"))


def label_score(sentiment, intensity):
    """تحويل تصنيف الداتا الجاهز إلى درجة 0-100."""
    i = 3 if intensity != intensity else float(intensity)
    if sentiment == "Negative":
        return 65 + (i - 1) * 8.75
    if sentiment == "Positive":
        return 35 - (i - 1) * 7
    return 50.0


@st.cache_data
def lexicon(df):
    """قاموس تقريبي مستخرج من الداتا: متوسط درجة الرسائل اللي ظهرت فيها الكلمة."""
    total, count = defaultdict(float), defaultdict(int)
    for text, s, i in df[["text", "sentiment", "emotion_intensity"]].dropna(subset=["sentiment"]).itertuples(index=False):
        for w in {norm(x) for x in text.split()}:
            total[w] += label_score(s, i)
            count[w] += 1
    return {w: (total[w] + 50 * 5) / (count[w] + 5) for w in total}


def _qwen_scores(words):
    numbered = "\n".join(f"{i}: {w}" for i, w in enumerate(words))
    out = qwen(
        "أنت محلل مشاعر عملاء للهجة الحجازية. النص: " + " ".join(words) +
        "\nأعط كل كلمة درجة من 0 إلى 100 حسب سياقها: 0-39 رضا، 40-69 عادي أو محايد، 70-100 غضب أو زعل. "
        "انتبه للنفي والسخرية. أعط أيضاً درجة عامة للنص كامل وسبب قصير."
        f"\nالكلمات ({len(words)}):\n{numbered}\n"
        'أرجع JSON فقط: {"scores":[رقم لكل كلمة بالترتيب],"overall":رقم,"reason":"..."}')
    data = json.loads(re.search(r"\{.*\}", out, re.S).group())
    scores = [max(0.0, min(100.0, float(x))) for x in data["scores"]]
    if len(scores) != len(words):
        raise ValueError(f"Qwen رجع {len(scores)} درجة لـ {len(words)} كلمة")
    return scores, max(0.0, min(100.0, float(data["overall"]))), str(data.get("reason", ""))


@st.cache_data(show_spinner=False)
def qwen_analyze(text):
    words = text.split()
    scores, overall, reasons = [], 0.0, []
    for k in range(0, len(words), 30):          # دفعات عشان المكالمات الطويلة
        chunk = words[k:k + 30]
        s, o, r = _qwen_scores(chunk)
        scores += s
        overall += o * len(chunk)
        reasons.append(r)
    return words, scores, overall / len(words), " / ".join(reasons)


def analyze(text, df):
    words = text.split()
    try:
        with st.spinner("Qwen يحلل كلمة كلمة..."):
            return (*qwen_analyze(text), "Qwen")
    except Exception as e:
        lex = lexicon(df)
        scores = [lex.get(norm(w), 50.0) for w in words]
        strong = [s for s in scores if abs(s - 50) > 10] or scores
        return words, scores, sum(strong) / len(strong), "", f"تقدير تقريبي من الداتا (Qwen ما اشتغل: {e})"
