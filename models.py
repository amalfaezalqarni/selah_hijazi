"""تشغيل الموديلين: Whisper (صوت -> نص) و Qwen (صورة -> نص + تحليل) عبر Ollama."""
import base64, io, json, os, re
import numpy as np
import requests
import streamlit as st
from PIL import Image

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
QWEN_MODEL = os.getenv("QWEN_MODEL", "qwen3.5:4b")
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "large-v3-turbo")


def qwen(prompt, image=None):
    msg = {"role": "user", "content": prompt}
    if image:
        msg["images"] = [base64.b64encode(image).decode()]
    r = requests.post(f"{OLLAMA_URL}/api/chat", timeout=600, json={
        "model": QWEN_MODEL, "messages": [msg], "stream": False, "think": False,
        "options": {"temperature": 0, "num_ctx": 8192},
    })
    r.raise_for_status()
    data = r.json()
    if data.get("done_reason") == "length":
        raise ValueError("رد Qwen انقطع قبل ما يكتمل")
    return re.sub(r"<think>.*?</think>", "", data["message"]["content"], flags=re.S).strip()


@st.cache_resource(show_spinner="تحميل Whisper (أول مرة تاخذ وقت)...")
def load_whisper():
    from faster_whisper import WhisperModel
    return WhisperModel(WHISPER_MODEL, device="auto", compute_type="int8")


def transcribe(audio_bytes):
    """يرجع النص + توقيت كل كلمة. بدون VAD عشان ما يقص أي جزء."""
    segments, _ = load_whisper().transcribe(
        io.BytesIO(audio_bytes), language="ar", word_timestamps=True,
        vad_filter=False, condition_on_previous_text=False,
        initial_prompt="مكالمة عميل باللهجة الحجازية: دحين، إيش، أبغى، كدا، مرة، ليش.")
    lines, times = [], []
    for s in segments:
        lines.append(s.text.strip())
        times += [(w.word.strip(), w.start) for w in s.words or []]
    return "\n".join(lines), times


def transcribe_segments(audio_bytes):
    """مقاطع بتوقيت البداية والنهاية (لصفحة المكالمة)."""
    segments, info = load_whisper().transcribe(
        io.BytesIO(audio_bytes), language="ar", vad_filter=False, condition_on_previous_text=False,
        initial_prompt="مكالمة عميل باللهجة الحجازية: دحين، إيش، أبغى، كدا، مرة، ليش.")
    out = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()}
           for s in segments if s.text.strip()]
    return out, info.duration


def waveform(path, bars=90):
    """قمم الموجة الفعلية للملف (0..1)."""
    from faster_whisper.audio import decode_audio
    audio = np.abs(decode_audio(path, sampling_rate=8000))
    peaks = np.array([c.max() if len(c) else 0 for c in np.array_split(audio, bars)])
    return (peaks / (peaks.max() or 1)).tolist()


def split_image(img, max_h=1400):
    """يقسم السكرين شوت الطويلة عند أسطر فاضية (بدون تداخل ولا قص كلام)."""
    gray = np.asarray(img.convert("L"), dtype=float)
    cuts, top = [0], 0
    while img.height - top > max_h:
        window = gray[top + max_h // 2: top + max_h]
        flat = window.std(axis=1)
        best = np.where(flat <= flat.min() + 1)[0][-1]
        top += max_h // 2 + int(best)
        cuts.append(top)
    cuts.append(img.height)
    return [img.crop((0, a, img.width, b)) for a, b in zip(cuts, cuts[1:])]


def read_image(image_bytes):
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    out = []
    for part in split_image(img):
        buf = io.BytesIO()
        part.save(buf, "PNG")
        out.append(qwen(
            "انسخ كل النص الظاهر في صورة المحادثة حرفياً من فوق لتحت، كل رسالة في سطر. "
            "لا تصحح الإملاء ولا تحول اللهجة للفصحى ولا تحذف أو تلخص أي شي. "
            "إذا كلمة غير واضحة اكتب [غير واضح]. أرجع النص فقط.", buf.getvalue()))
    return "\n".join(out)
