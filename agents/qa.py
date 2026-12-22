"""جزء من Agent 1: تحديد المتحدثين وبطاقة الجودة (QA)."""
from analysis import norm
from .llm import ask_json

ITEMS = {
    "greeting": ("الترحيب", "Greeting"), "id_check": ("التحقق من الهوية", "ID check"),
    "explanation": ("شرح الخدمة", "Service explanation"), "disclaimers": ("إخلاء المسؤولية", "Required disclaimers"),
    "resolution": ("خطوات الحل", "Resolution steps"), "closing": ("الختام", "Closing"),
}
POINTS = {"completed": 1.0, "partial": 0.5, "incomplete": 0.0}
OUTCOMES = {"resolved": ("تم الحل", "Resolved"), "unresolved": ("لم يتم الحل", "Unresolved"),
            "escalated": ("تم التصعيد", "Escalated")}
DOC_LIMIT = 2500


def contains(quote, text):
    q = " ".join(filter(None, map(norm, str(quote).split())))
    return bool(q) and f" {q} " in f" {' '.join(filter(None, map(norm, text.split())))} "


def label_speakers(segments, llm=None):
    """Qwen يستنتج المتحدث من النص (مو من الصوت)، وتقدر تعدله من صفحة المكالمة."""
    out, previous = [], "agent"
    for k in range(0, len(segments), 40):
        batch = segments[k:k + 40]
        lines = "\n".join(f"{i}: {s['text']}" for i, s in enumerate(batch))

        def check(d, n=len(batch)):
            who = d["speakers"]
            if len(who) != n or any(w not in ("agent", "customer") for w in who):
                raise ValueError(f"need {n} values of agent/customer")
            return who

        who = ask_json(
            "هذي مقاطع متتالية من مكالمة خدمة عملاء. حدد المتحدث لكل مقطع: agent (الموظف) أو customer (العميل).\n"
            f"المقطع اللي قبلها كان: {previous}\n{lines}\n"
            f'أرجع JSON فقط: {{"speakers":[...]}} وفيها {len(batch)} قيمة بالترتيب.', check, llm)
        previous = who[-1]
        out += [{**s, "speaker": w} for s, w in zip(batch, who)]
    return out


def dead_air(segments, gap=3.0):
    """مجموع فترات الصمت الأطول من 3 ثواني."""
    if not segments or "start" not in segments[0]:
        return None
    return round(sum(max(0, b["start"] - a["end"]) for a, b in zip(segments, segments[1:])
                     if b["start"] - a["end"] >= gap), 1)


def _chunks(segments, size=600):
    part, words = [], 0
    for s in segments:
        part.append(s)
        words += len(s["text"].split())
        if words >= size:
            yield part
            part, words = [], 0
    if part:
        yield part


def evaluate(segments, docs="", llm=None):
    agent = " ".join(s["text"] for s in segments if s["speaker"] == "agent")
    rank = {"na": -1, "incomplete": 0, "partial": 1, "completed": 2}
    items = {k: {"status": "na", "evidence": ""} for k in ITEMS}
    feedback, outcome, intent, manager = [], "unresolved", {"ar": "", "en": ""}, False
    for part in _chunks(segments):
        text = "\n".join(f"{'الموظف' if s['speaker'] == 'agent' else 'العميل'}: {s['text']}" for s in part)

        def check(d):
            out = {}
            for key in ITEMS:
                item = d["items"][key]
                status = item["status"] if item["status"] in rank else "na"
                evidence = str(item.get("evidence", ""))
                # "تم" أو "جزئي" ما ينقبل إلا بعبارة قالها الموظف فعلاً
                if status in ("completed", "partial") and not contains(evidence, agent):
                    status, evidence = "incomplete", ""
                if key == "disclaimers" and not docs:
                    status = "na"            # بدون دليل إجراءات ما نعرف المطلوب
                out[key] = {"status": status, "evidence": evidence}
            fb = [{"ar": str(x["ar"]), "en": str(x["en"])} for x in d.get("feedback") or []]
            return out, fb, d["outcome"] if d["outcome"] in OUTCOMES else "unresolved", \
                {"ar": str(d["intent_ar"]), "en": str(d["intent_en"])}, str(d.get("manager_quote", ""))

        found, fb, outcome, part_intent, quote = ask_json(
            "أنت مقيّم جودة مكالمات. قيّم الموظف في النص التالي فقط.\n"
            + (f"إرشادات الشركة:\n{docs[:DOC_LIMIT]}\n" if docs else "") + f"المكالمة:\n{text}\n"
            f"البنود: {list(ITEMS)}. حالة كل بند: completed أو partial أو incomplete أو na (لا ينطبق).\n"
            "evidence = عبارة منسوخة حرفياً من كلام الموظف. feedback = حتى 3 ملاحظات للموظف.\n"
            f"outcome واحدة من {list(OUTCOMES)}. manager_quote = عبارة العميل لو طلب المدير، وإلا فاضي.\n"
            'أرجع JSON فقط: {"items":{"greeting":{"status":"","evidence":""},...},"feedback":[{"ar":"","en":""}],'
            '"outcome":"","intent_ar":"","intent_en":"","manager_quote":""}', check, llm)
        for key, value in found.items():
            if rank[value["status"]] > rank[items[key]["status"]]:
                items[key] = value
        feedback += fb
        intent = intent if intent["ar"] else part_intent
        manager = manager or contains(quote, " ".join(s["text"] for s in part if s["speaker"] == "customer"))
    scored = [POINTS[i["status"]] for i in items.values() if i["status"] in POINTS]
    return {"qa": items, "qa_score": round(100 * sum(scored) / len(scored)) if scored and agent else None,
            "feedback": feedback[:5], "outcome": outcome, "intent": intent, "manager_requested": manager}
