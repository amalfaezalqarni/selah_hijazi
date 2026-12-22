"""Agent 2: يجمع مخرجات Agent 1. الأرقام تنحسب بالكود (مو من الموديل) عشان ما تنخترع.
Qwen يستخدم فقط لتجميع العناوين المتشابهة داخل كل تصنيف."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from .llm import AgentError, ask_json

MIN_CALLS = 5       # أقل عدد مكالمات قبل ما نطلع استنتاجات
MIN_REPEAT = 2      # المشكلة "متكررة" لو ظهرت في مكالمتين أو أكثر


def group_titles(titles, llm=None):
    """يرجع {العنوان: العنوان الموحد}. لو فشل، كل عنوان يبقى لحاله."""
    identity = {x: x for x in titles}
    if len(titles) < 2:
        return identity
    numbered = "\n".join(f"{i}: {x}" for i, x in enumerate(titles))

    def check(d):
        ids = [i for g in d["groups"] for i in g]
        if sorted(ids) != list(range(len(titles))):
            raise ValueError("every index must appear exactly once")
        return {titles[i]: titles[g[0]] for g in d["groups"] for i in g}

    try:
        return ask_json("اجمع عناوين الشكاوى اللي تقصد نفس المشكلة بالضبط:\n" + numbered +
                        '\nأرجع JSON فقط: {"groups":[[0,2],[1]]} وكل رقم يظهر مرة وحدة.', check, llm)
    except AgentError:
        return identity


def build_insights(calls, llm=None, today=None):
    today = today or date.today()
    by_category = defaultdict(list)
    for call in calls:
        for c in call["analysis"]["complaints"]:
            by_category[c["category"]].append((call, c))

    problems = []
    for category, items in by_category.items():
        mapping = group_titles(list(dict.fromkeys(c["title_ar"] for _, c in items)), llm)
        grouped = defaultdict(dict)
        for call, c in items:
            grouped[mapping[c["title_ar"]]].setdefault(call["id"], (call, c))
        for found in grouped.values():
            rows = [x[0] for x in found.values()]
            first = next(iter(found.values()))[1]
            dates = [date.fromisoformat(r["call_date"]) for r in rows]
            recent = sum(today - timedelta(days=7) < d <= today for d in dates)
            previous = sum(today - timedelta(days=14) < d <= today - timedelta(days=7) for d in dates)
            avg = sum(r["analysis"]["score"] for r in rows) / len(rows)
            negative = sum(r["analysis"]["sentiment"] == "negative" for r in rows)
            rising = recent >= 3 and recent > previous
            # الخطورة 0-100: انتشار 50% + شدة الغضب 40% + اتجاه صاعد 10
            criticality = round(50 * len(rows) / len(calls) + 0.4 * avg + (10 if rising else 0), 1)
            priority = "High" if criticality >= 50 and len(rows) >= 2 else "Medium" if criticality >= 35 else "Low"
            problems.append({
                "category": category, "title_ar": first["title_ar"], "title_en": first["title_en"],
                "calls": len(rows), "call_ids": sorted(found), "negative_calls": negative,
                "avg_score": round(avg, 1), "emotions": dict(Counter(r["analysis"]["emotion"] for r in rows)),
                "recent_7d": recent, "previous_7d": previous, "rising": rising,
                "criticality": criticality, "priority": priority,
            })
    problems.sort(key=lambda p: -p["criticality"])
    n = len(calls)
    sentiments = Counter(c["analysis"]["sentiment"] for c in calls)
    weekly = Counter()
    for call in calls:
        d = date.fromisoformat(call["call_date"])
        for c in {x["category"] for x in call["analysis"]["complaints"]}:
            weekly[(str(d - timedelta(days=(d.weekday() + 1) % 7)), c)] += 1   # الأسبوع يبدأ الأحد
    return {
        "total": n, "sufficient": n >= MIN_CALLS,
        "sentiments": {k: sentiments.get(k, 0) for k in ("positive", "neutral", "negative")},
        "avg_score": round(sum(c["analysis"]["score"] for c in calls) / n, 1) if n else None,
        "emotions": dict(Counter(c["analysis"]["emotion"] for c in calls)),
        "problems": problems,
        "recurring": [p for p in problems if p["calls"] >= MIN_REPEAT],
        "trend": [{"week": w, "category": c, "calls": v} for (w, c), v in sorted(weekly.items())],
    }


def team_metrics(calls, key="username"):
    """مقارنة عادلة: نسبة السلبي الفعلية مقابل المتوقعة حسب نوع المشاكل اللي استلمها الشخص."""
    def cats(call):
        return {c["category"] for c in call["analysis"]["complaints"]} or {"none"}

    base = defaultdict(list)
    for call in calls:
        for c in cats(call):
            base[c].append((call["id"], call["analysis"]["sentiment"] == "negative"))
    groups = defaultdict(list)
    for call in calls:
        groups[call[key] or "-"].append(call)
    rows = []
    for who, mine in sorted(groups.items()):
        ids = {c["id"] for c in mine}
        expected = []
        for call in mine:           # المتوقع من مكالمات الآخرين فقط
            rates = []
            for cat in cats(call):
                others = [neg for i, neg in base[cat] if i not in ids]
                if others:
                    rates.append(sum(others) / len(others))
            if rates:
                expected.append(sum(rates) / len(rates))
        observed = sum(c["analysis"]["sentiment"] == "negative" for c in mine) / len(mine)
        fair = len(mine) >= MIN_CALLS and len(expected) >= MIN_CALLS
        exp = 100 * sum(expected) / len(expected) if expected else None
        rows.append({"name": who, "calls": len(mine), "negative_%": round(100 * observed, 1),
                     "expected_%": round(exp, 1) if fair else None,
                     "difference": round(100 * observed - exp, 1) if fair else None})
    return rows
