"""من ملف صوتي إلى مكالمة محللة ومحفوظة."""
import hashlib, os
import db
from agents.call_analysis import analyze_recording
from models import transcribe_segments

AUDIO_DIR = os.path.join(os.path.dirname(os.path.abspath(db.PATH)), "audio")


def knowledge():
    return "\n".join(d["content"] for d in db.documents())


def process_recording(data, filename, owner_id, call_date, step=lambda ar, en: None):
    """يرجع (رقم المكالمة، هل كانت محللة من قبل)."""
    step("Whisper يفرّغ التسجيل...", "Whisper is transcribing...")
    segments, duration = transcribe_segments(data)
    transcript = "\n".join(s["text"] for s in segments)
    existing = db.find_call(owner_id, transcript)
    if existing:
        return existing["id"], True
    step("Agent 1 يحلل المكالمة ويقيّم الجودة...", "Agent 1 is analyzing and scoring the call...")
    analysis = analyze_recording(segments, duration, knowledge())
    os.makedirs(AUDIO_DIR, exist_ok=True)
    ext = os.path.splitext(filename)[1].lower()
    path = os.path.join(AUDIO_DIR, hashlib.sha256(data).hexdigest()[:24] + ext)   # اسم الملف ما يدخل في المسار
    with open(path, "wb") as f:
        f.write(data)
    return db.save_call(owner_id, transcript, "audio", analysis, call_date, path), False


def reanalyze(call, segments):
    """بعد تصحيح المتحدثين."""
    analysis = analyze_recording(segments, call["analysis"].get("duration"), knowledge())
    import json
    db.query("UPDATE calls SET analysis=? WHERE id=?", (json.dumps(analysis, ensure_ascii=False), call["id"]))
