"""اختبارات الثلاث Agents والصلاحيات بموديل وهمي (ما تحتاج Ollama).
    pytest -q"""
import json, os, sys, tempfile
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["HIJAZI_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
import pytest
import db
from agents.call_analysis import analyze_call, analyze_recording
from agents.qa import ITEMS
from agents.insights import build_insights, team_metrics
from agents.llm import AgentError
from agents.recommend import FIELDS, make_report, recommend

TEXT = "الطلب تأخر ساعتين مرة زعلان"


def scorer(text):
    return text.split(), [80.0] * len(text.split()), 80.0, ""


def llm1(prompt):
    return json.dumps({"emotion": "angry", "keywords": ["تأخر", "مو موجودة"], "summary_ar": "ملخص", "summary_en": "s",
                       "complaints": [{"category": "delay", "title_ar": "تأخر الطلب", "title_en": "Late order",
                                       "evidence": "تأخر ساعتين"},
                                      {"category": "refund", "title_ar": "مختلقة", "title_en": "made up",
                                       "evidence": "ما انقال"}]}, ensure_ascii=False)


def call(i, user="a", days=0):
    return {"id": i, "username": user, "call_date": str(date.today() - timedelta(days=days)),
            "analysis": analyze_call(TEXT, llm1, scorer)}


def test_agent1_drops_invented_content():
    a = analyze_call(TEXT, llm1, scorer)
    assert [c["category"] for c in a["complaints"]] == ["delay"]
    assert a["keywords"] == ["تأخر"] and a["sentiment"] == "negative"


def test_agent1_rejects_bad_output():
    with pytest.raises(AgentError):
        analyze_call(TEXT, lambda p: "مو json", scorer)


def test_agent2_counts_and_trend():
    ins = build_insights([call(i) for i in range(6)], llm1)
    p = ins["recurring"][0]
    assert p["calls"] == 6 and p["rising"] and p["priority"] == "High"
    assert not build_insights([call(1)], llm1)["sufficient"]


def test_fair_metrics_need_enough_calls():
    rows = team_metrics([call(i) for i in range(6)] + [call(9, "b")])
    assert [r["difference"] for r in rows if r["name"] == "b"] == [None]


def test_agent3_and_cache():
    few = build_insights([call(1)], llm1)
    with pytest.raises(AgentError):
        recommend(few)
    ins = build_insights([call(i) for i in range(6)], llm1)
    calls = []

    def llm3(prompt):
        calls.append(1)
        return json.dumps({"summary_ar": "م", "summary_en": "s",
                           "recommendations": [{"id": 0, **{k: "x" for k in FIELDS}}]})

    assert make_report("org", ins, llm3)["recommendations"][0]["calls"] == 6
    make_report("org", ins, llm3)
    assert len(calls) == 1


def test_access_control_and_dedup():
    db.add_user("boss", "password123", "supervisor")
    db.add_user("e1", "password123", "employee")
    db.add_user("e2", "password123", "employee")
    boss, e1, e2 = (db.login(u, "password123") for u in ("boss", "e1", "e2"))
    assert db.login("e1", "wrong-password") is None
    a = analyze_call(TEXT, llm1, scorer)
    db.save_call(e1["id"], TEXT, "audio", a)
    db.save_call(e1["id"], TEXT, "audio", a)
    assert len(db.calls_for(boss)) == 1 and len(db.calls_for(e1)) == 1 and db.calls_for(e2) == []
    db.mark_followed(e2, db.calls_for(e1)[0]["id"])
    assert not db.calls_for(e1)[0]["followed_up"]


def qa_llm(prompt):
    if "حدد المتحدث" in prompt:
        return json.dumps({"speakers": ["agent", "customer"]})
    if "مقيّم جودة" in prompt:
        items = {k: {"status": "incomplete", "evidence": ""} for k in ITEMS}
        items["greeting"] = {"status": "completed", "evidence": "حياك الله"}
        items["closing"] = {"status": "completed", "evidence": "عبارة ما انقالت"}
        return json.dumps({"items": items, "feedback": [], "outcome": "unresolved", "intent_ar": "تأخير",
                           "intent_en": "delay", "manager_quote": "أبغى المدير"}, ensure_ascii=False)
    return llm1(prompt)


def test_recording_speakers_and_qa():
    segs = [{"start": 0, "end": 2, "text": "حياك الله معك سعد"}, {"start": 8, "end": 12, "text": TEXT}]
    a = analyze_recording(segs, 12, llm=qa_llm, scorer=scorer)
    assert a["words"] == TEXT.split()                       # مشاعر العميل فقط
    assert a["qa"]["greeting"]["status"] == "completed"
    assert a["qa"]["closing"]["status"] == "incomplete"     # دليل مختلق ينرفض
    assert a["qa"]["disclaimers"]["status"] == "na" and a["qa_score"] == 20
    assert a["dead_air"] == 6 and not a["manager_requested"]
