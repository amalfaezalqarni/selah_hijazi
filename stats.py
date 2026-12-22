"""أرقام الموظف والعملاء، كلها محسوبة من المكالمات المحفوظة (بدون موديل)."""
from collections import Counter
from analysis import norm
from agents.qa import ITEMS

STOP = {norm(w) for w in """في من على الى إلى عن مع ما مو لا لي لك له انا أنا انت أنت هو هي هم و أو او يا كل أي اي شي دي هذا هذي
كذا كدا اللي الي بس قد كان صار دحين مرة أبغى ابغى ابغا إيش ايش ليش كمان ممكن لو إن أن ثم بعد قبل عشان معايا عليا علي
ولا وما وانا ودحين كلموني أعرف اعرف تقول يعني طيب والله""".split()}


def top_words(calls, n=15):
    """أكثر الكلمات تكراراً في كلام العملاء."""
    count, shown = Counter(), {}
    for c in calls:
        for w in c["analysis"].get("words", []):
            w = w.strip("،؟?!.,:«»\"'()")
            key = norm(w)
            if len(key) > 2 and key not in STOP and not key.isdigit():
                count[key] += 1
                shown.setdefault(key, w)
    return [(shown[k], v) for k, v in count.most_common(n)]


def mean(values):
    return round(sum(values) / len(values)) if values else None


def item_rates(calls):
    """نسبة التزام الموظف بكل بند من بطاقة الجودة."""
    out = {}
    for key in ITEMS:
        got = [{"completed": 1, "partial": .5, "incomplete": 0}[c["analysis"]["qa"][key]["status"]] for c in calls
               if (c["analysis"].get("qa") or {}).get(key, {}).get("status") in ("completed", "partial", "incomplete")]
        if got:
            out[key] = round(100 * sum(got) / len(got))
    return out


def customer_of(call):
    return call.get("customer_name") or call.get("customer_phone") or ""


def summary(calls):
    a = [c["analysis"] for c in calls]
    return {
        "calls": len(calls),
        "qa": mean([x["qa_score"] for x in a if x.get("qa_score") is not None]),
        "satisfaction": mean([100 - x["score"] for x in a]),
        "customers": len({customer_of(c) for c in calls if customer_of(c)}),
        "negative": sum(x["sentiment"] == "negative" for x in a),
        "unresolved": sum(x.get("outcome") == "unresolved" for x in a),
        "escalated": sum(x.get("outcome") == "escalated" for x in a),
        "manager": sum(bool(x.get("manager_requested")) for x in a),
        "followups": sum(x["negative_experience"] and not c["followed_up"] for c, x in zip(calls, a)),
        "coaching": sum(bool(c["flagged"]) for c in calls),
    }
