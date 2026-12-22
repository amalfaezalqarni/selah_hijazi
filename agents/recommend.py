"""Agent 3: توصيات وتقرير إدارة من مخرجات Agent 2 فقط (ما يقرأ المكالمات مرة ثانية)."""
import hashlib, json
import db
from .insights import MIN_CALLS
from .llm import AgentError, ask_json, need_text

FIELDS = ["action_employee_ar", "action_employee_en", "action_management_ar", "action_management_en",
          "impact_ar", "impact_en"]


def signature(insights):
    return hashlib.sha256(json.dumps(insights, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def recommend(insights, llm=None):
    if not insights["sufficient"]:
        raise AgentError(f"البيانات غير كافية: نحتاج {MIN_CALLS} مكالمات على الأقل / "
                         f"Not enough data: at least {MIN_CALLS} analyzed calls are needed")
    top = insights["recurring"][:6]
    facts = [{"id": i, "category": p["category"], "problem": p["title_ar"], "calls": p["calls"],
              "negative_calls": p["negative_calls"], "rising": p["rising"]} for i, p in enumerate(top)]
    stats = {k: insights[k] for k in ("total", "sentiments", "avg_score")}

    def check(d):
        items = {int(r["id"]): r for r in d["recommendations"]}
        if set(items) != set(range(len(top))):
            raise ValueError("one recommendation per problem id")
        return {"summary_ar": need_text(d, "summary_ar"), "summary_en": need_text(d, "summary_en"),
                "recommendations": [
                    {**{k: need_text(items[i], k) for k in FIELDS},
                     # الأولوية والأرقام من Agent 2، مو من الموديل
                     "problem_ar": p["title_ar"], "problem_en": p["title_en"], "category": p["category"],
                     "priority": p["priority"], "calls": p["calls"]}
                    for i, p in enumerate(top)]}

    return ask_json(
        "أنت مستشار تجربة عملاء. اعتمد فقط على هذي الأرقام ولا تضف أرقام أو أحداث من عندك.\n"
        f"الملخص: {json.dumps(stats)}\nالمشاكل المتكررة: {json.dumps(facts, ensure_ascii=False)}\n"
        "لكل مشكلة: إجراء عملي للموظف، وإجراء للإدارة، والأثر المتوقع (وصفي بدون نسب). "
        "واكتب summary عن أداء تجربة العملاء العام.\n"
        'أرجع JSON فقط: {"summary_ar":"","summary_en":"","recommendations":[{"id":0,'
        + ",".join(f'"{k}":""' for k in FIELDS) + "}]}", check, llm)


def cached_report(scope, insights):
    sig, body = db.get_report(scope)
    return (body, sig != signature(insights)) if body else (None, False)


def make_report(scope, insights, llm=None):
    sig, body = db.get_report(scope)
    if body and sig == signature(insights):
        return body
    body = recommend(insights, llm)
    db.save_report(scope, signature(insights), body)
    return body
