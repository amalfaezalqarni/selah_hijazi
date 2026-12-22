"""بيانات تجريبية جاهزة (مو حقيقية) عشان الصفحات ما تكون فاضية. تتميز بعلامة is_demo وتنحذف من الإعدادات."""
import hashlib, json, os, random, shutil, subprocess, wave
from datetime import date, timedelta
import db

PASSWORD = "Demo@12345"
HERE = os.path.dirname(os.path.abspath(__file__))
AUDIO = os.path.join(HERE, "demo_audio")

# اسم المستخدم، الاسم، المسمى، الفريق، الوردية، مستوى الأداء (0 ضعيف .. 2 ممتاز)
PEOPLE = [("sara", "سارة الحربي", "موظفة خدمة عملاء", "الدعم الفني", "صباحية", 2),
          ("omar", "عمر حداد", "موظف خدمة عملاء", "الدعم الفني", "مسائية", 1),
          ("lina", "لينا أحمد", "موظفة خدمة عملاء", "الفواتير", "صباحية", 1),
          ("rania", "رانيا صالح", "موظفة خدمة عملاء", "الفواتير", "مسائية", 0)]
CUSTOMERS = ["عبدالله المدني", "نورة السحيمي", "خالد الجهني", "مها الأحمدي", "فيصل العوفي", "هند الرحيلي",
             "ياسر المطيري", "أمل الصاعدي"]

# التصنيف، العنوان، كلام العميل، دليل الشكوى، كلمات مهمة، الغضب، المشاعر، الهدف، شرح، حل
SCENARIOS = [
 ("technical", "انقطاع الإنترنت", "Internet outage", "النت مقطوع من الصباح ودحين مرة محتاجه للدوام", "النت مقطوع", ["النت", "مقطوع"], 82, "frustrated", "شكوى فنية", "المشكلة من الشبكة في الحي والفريق يشتغل عليها", "رفعت لك بلاغ عاجل ويتصلون عليك خلال ساعتين"),
 ("payment", "مبلغ زايد في الفاتورة", "Overcharge", "الفاتورة جاتني زايدة مرة وانا ما غيرت الباقة", "الفاتورة جاتني زايدة", ["الفاتورة", "الباقة"], 76, "angry", "استفسار فواتير", "الزيادة بسبب خدمة إضافية انضافت على الحساب", "ألغيت الخدمة ورفعت طلب استرجاع المبلغ"),
 ("delay", "تأخر الفني", "Technician delay", "لي ثلاثة أيام مستني الفني وما أحد جا ولا اتصل", "مستني الفني", ["الفني", "مستني"], 88, "angry", "تأخير الخدمة", "الموعد تأخر بسبب ضغط الطلبات", "حجزت لك موعد بكرة الصباح وبأكده لك برسالة"),
 ("refund", "تأخر الاسترجاع", "Refund delay", "طلبت استرجاع المبلغ من أسبوعين ودحين ما وصلني شي", "ما وصلني شي", ["استرجاع", "المبلغ"], 72, "dissatisfied", "متابعة استرجاع", "طلبك معتمد وباقي تحويل البنك", "يوصلك خلال ثلاثة أيام عمل وأرسل لك رقم المتابعة"),
 ("technical", "التطبيق ما يفتح", "App not opening", "التطبيق ما يفتح معايا ويطلع لي خطأ كل ما أدخل", "التطبيق ما يفتح", ["التطبيق", "خطأ"], 55, "confused", "مساعدة تقنية", "نحتاج نحدث التطبيق ونعيد تسجيل الدخول", "جربها دحين وأنا معك على الخط"),
 ("price", "سعر الباقة مرتفع", "Plan price", "سعر الباقة صار غالي وأبغى شي أرخص", "صار غالي", ["الباقة", "غالي"], 52, "dissatisfied", "تغيير الباقة", "فيه باقة أقل بنفس السرعة تناسب استخدامك", "حولتك عليها وتبدأ من الفاتورة الجاية"),
 ("support", "ما فيه رد على البلاغ", "No reply to ticket", "فتحت بلاغ من يومين وما أحد رد علي", "ما أحد رد علي", ["بلاغ", "رد"], 74, "frustrated", "متابعة بلاغ", "البلاغ عند القسم المختص", "صعدت البلاغ ويوصلك الرد اليوم"),
 ("other", "استفسار عن الدوام", "Opening hours", "ممكن أعرف مواعيد دوام الفرع في المدينة", "", ["الدوام", "الفرع"], 25, "neutral", "استفسار", "الفرع يفتح من الأحد إلى الخميس من ثمانية إلى أربعة", "أرسلت لك الموقع برسالة"),
 ("quality", "شكر على الخدمة", "Thanks", "الله يعطيكم العافية الخدمة صارت ممتازة والنت سريع", "", ["ممتازة", "النت"], 12, "happy", "شكر", "يسعدنا هذا الكلام", "لو احتجت أي شي حنا موجودين"),
 ("payment", "خصم مكرر", "Double charge", "انخصم المبلغ من بطاقتي مرتين أبغى حل دحين أو كلموني المدير", "انخصم المبلغ من بطاقتي مرتين", ["المبلغ", "مرتين", "المدير"], 91, "angry", "خصم مكرر", "واضح عندي عملية مكررة", "رفعت طلب عكس العملية وبيتصل عليك المشرف"),
]
FEEDBACK = {
    "greeting": ("ابدأ بالترحيب وعرّف بنفسك", "Start with a greeting and your name"),
    "id_check": ("تحقق من هوية العميل قبل فتح الحساب", "Verify identity before opening the account"),
    "explanation": ("اشرح سبب المشكلة بوضوح", "Explain the cause clearly"),
    "resolution": ("وضّح خطوات الحل والمدة المتوقعة", "Give the steps and the expected time"),
    "closing": ("اختم بالسؤال عن أي طلب ثاني", "Close by asking if anything else is needed"),
}
MISSING = {2: [(), (), ("closing",)], 1: [("closing",), ("id_check",), ()],
           0: [("greeting", "id_check"), ("id_check", "closing"), ("greeting", "explanation", "closing")]}


def lines_for(i, missing):
    s = SCENARIOS[i]
    agent = {"greeting": "حياك الله معك خدمة العملاء كيف أقدر أخدمك", "id_check": "ممكن رقم الجوال المسجل عشان أتأكد من الحساب",
             "explanation": s[8], "resolution": s[9], "closing": "تأمر على شي ثاني الله يسعدك"}
    out = [("agent", "greeting"), ("customer", None), ("agent", "id_check"), ("agent", "explanation"),
           ("agent", "resolution"), ("agent", "closing")]
    return [(who, s[2] if who == "customer" else agent[key]) for who, key in out if key not in missing], agent


def audio_name(i, missing):
    return f"s{i}_{'-'.join(sorted(missing)) or 'full'}.mp3"


def make_audio():
    """يولّد الأصوات الآلية (يحتاج espeak-ng و ffmpeg). الملفات مرفقة جاهزة."""
    os.makedirs(AUDIO, exist_ok=True)
    for i in range(len(SCENARIOS)):
        for missing in {m for v in MISSING.values() for m in v}:
            parts = []
            for n, (who, text) in enumerate(lines_for(i, missing)[0]):
                wav = os.path.join(AUDIO, f"_{n}.wav")
                subprocess.run(["espeak-ng", "-v", "ar", "-s", "140", "-p", "60" if who == "customer" else "40",
                                "-w", wav, text], check=True)
                parts.append(wav)
            with wave.open(os.path.join(AUDIO, "_all.wav"), "wb") as out:
                for n, wav in enumerate(parts):
                    with wave.open(wav) as w:
                        if n == 0:
                            out.setparams(w.getparams())
                        out.writeframes(w.readframes(w.getnframes()))
            times, t0 = [], 0.0
            for wav in parts:
                with wave.open(wav) as w:
                    length = w.getnframes() / w.getframerate()
                times.append([round(t0, 2), round(t0 + length, 2)])
                t0 += length
            name = audio_name(i, missing)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(AUDIO, "_all.wav"),
                            "-b:a", "32k", os.path.join(AUDIO, name)], check=True)
            with open(os.path.join(AUDIO, name + ".json"), "w") as f:
                json.dump(times, f)
            for p in parts + [os.path.join(AUDIO, "_all.wav")]:
                if os.path.exists(p):
                    os.remove(p)


def analysis_for(i, missing):
    cat, ar, en, said, evidence, keys, score, emotion, intent, *_ = SCENARIOS[i]
    lines, agent = lines_for(i, missing)
    try:
        with open(os.path.join(AUDIO, audio_name(i, missing) + ".json")) as f:
            times = json.load(f)
    except OSError:
        times = [[n * 5.0, n * 5.0 + 4] for n in range(len(lines))]
    segments = [{"start": a, "end": b, "text": text, "speaker": who} for (who, text), (a, b) in zip(lines, times)]
    qa = {k: {"status": "incomplete" if k in missing else "completed", "evidence": "" if k in missing else v}
          for k, v in agent.items()}
    qa["disclaimers"] = {"status": "na", "evidence": ""}
    done = [v for v in qa.values() if v["status"] != "na"]
    words = said.split()
    sentiment = "negative" if score >= 70 else "neutral" if score >= 40 else "positive"
    return {"score": score, "sentiment": sentiment, "negative_experience": score >= 70, "emotion": emotion,
            "complaints": [{"category": cat, "title_ar": ar, "title_en": en, "evidence": evidence}] if evidence else [],
            "keywords": keys, "summary_ar": f"{ar}: {said}", "summary_en": en, "words": words,
            "scores": [float(score)] * len(words), "segments": segments, "duration": segments[-1]["end"],
            "dead_air": 0, "qa": qa, "qa_score": round(100 * sum(v["status"] == "completed" for v in done) / len(done)),
            "feedback": [{"ar": FEEDBACK[k][0], "en": FEEDBACK[k][1]} for k in missing],
            "outcome": "escalated" if "المدير" in said else "unresolved" if score >= 80 else "resolved",
            "intent": {"ar": intent, "en": en}, "manager_requested": "المدير" in said}, "\n".join(x[1] for x in lines)


def load(with_supervisor=False):
    from pipeline import AUDIO_DIR
    taken = {u["username"] for u in db.users()}
    if with_supervisor and "demo_admin" not in taken:
        db.add_user("demo_admin", PASSWORD, "supervisor")
    for p, (username, full, job, group, shift, level) in enumerate(PEOPLE):
        if username in taken:       # ما نلمس حساب حقيقي بنفس الاسم
            continue
        db.add_user(username, PASSWORD, "employee", group)
        uid = next(u["id"] for u in db.users() if u["username"] == username)
        db.query("UPDATE users SET full_name=?, job_title=?, shift=?, join_date=?, phone=?, email=?, is_demo=1 WHERE id=?",
                 (full, job, shift, str(date.today() - timedelta(days=200 + 90 * p)), f"050000000{p}",
                  f"{username}@example.com", uid))
        rng = random.Random(p)
        for n, i in enumerate(rng.sample(range(len(SCENARIOS)), 8)):
            missing = MISSING[level][n % 3]
            analysis, transcript = analysis_for(i, missing)
            path, src = "", os.path.join(AUDIO, audio_name(i, missing))
            if os.path.exists(src):
                os.makedirs(AUDIO_DIR, exist_ok=True)
                path = os.path.join(AUDIO_DIR, "demo_" + audio_name(i, missing))
                shutil.copyfile(src, path)
            call = db.save_call(uid, transcript, "demo", analysis, date.today() - timedelta(days=rng.randrange(25)), path)
            who = (i + p) % len(CUSTOMERS)
            db.set_customer(call, CUSTOMERS[who], f"05500000{who:02d}")
    if with_supervisor:
        db.query("UPDATE users SET is_demo=1, full_name='مشرف تجريبي' WHERE username='demo_admin'")


def remove():
    ids = "SELECT id FROM users WHERE is_demo=1"
    db.query(f"DELETE FROM notes WHERE call_id IN (SELECT id FROM calls WHERE user_id IN ({ids}))")
    for table in ("calls", "uploads", "training"):
        db.query(f"DELETE FROM {table} WHERE user_id IN ({ids})")
    db.query("DELETE FROM reports")
    db.query("DELETE FROM users WHERE is_demo=1")
