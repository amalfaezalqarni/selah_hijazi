"""التخزين في SQLite + الحسابات. كل استعلام للمكالمات يمر على صلاحية المستخدم."""
import hashlib, hmac, json, os, secrets, sqlite3
from contextlib import closing
from datetime import date, datetime

PATH = os.getenv("HIJAZI_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "hijazi.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, pw TEXT, role TEXT
  CHECK(role IN ('employee','supervisor')), team TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS calls(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), call_date TEXT,
  source TEXT, transcript TEXT, text_hash TEXT, analysis TEXT, followed_up INTEGER DEFAULT 0,
  UNIQUE(user_id, text_hash));
CREATE TABLE IF NOT EXISTS reports(scope TEXT PRIMARY KEY, signature TEXT, body TEXT);
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, call_id INTEGER, author TEXT, at TEXT, body TEXT);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, name TEXT, type TEXT, uploaded TEXT, content TEXT);
CREATE TABLE IF NOT EXISTS training(user_id INTEGER, lesson TEXT, assigned_by TEXT DEFAULT '', score INTEGER,
  done_at TEXT DEFAULT '', PRIMARY KEY(user_id, lesson));
CREATE TABLE IF NOT EXISTS uploads(id INTEGER PRIMARY KEY, user_id INTEGER, name TEXT, size INTEGER,
  uploaded TEXT, status TEXT, call_id INTEGER, error TEXT DEFAULT '');
"""
NEW_COLUMNS = {"audio_path": "TEXT DEFAULT ''", "flagged": "INTEGER DEFAULT 0", "created": "TEXT DEFAULT ''",
               "customer_name": "TEXT DEFAULT ''", "customer_phone": "TEXT DEFAULT ''"}
PROFILE = ("full_name", "team", "job_title", "phone", "email", "shift", "join_date", "private_note", "timezone")
USER_COLUMNS = {**{c: "TEXT DEFAULT ''" for c in PROFILE if c != "team"},
                "active": "INTEGER DEFAULT 1", "is_demo": "INTEGER DEFAULT 0"}


def query(sql, args=()):
    with closing(sqlite3.connect(PATH, timeout=30)) as con:
        con.row_factory = sqlite3.Row
        con.executescript(SCHEMA)
        have = {r["name"] for r in con.execute("PRAGMA table_info(calls)")}
        for column, kind in NEW_COLUMNS.items():
            if column not in have:
                con.execute(f"ALTER TABLE calls ADD COLUMN {column} {kind}")
        have = {r["name"] for r in con.execute("PRAGMA table_info(users)")}
        for column, kind in USER_COLUMNS.items():
            if column not in have:
                con.execute(f"ALTER TABLE users ADD COLUMN {column} {kind}")
        with con:
            return [dict(r) for r in con.execute(sql, args).fetchall()]


def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 300_000).hex()


def has_users():
    return bool(query("SELECT 1 FROM users LIMIT 1"))


def add_user(username, password, role, team=""):
    username = username.strip()
    if not username or len(password) < 8:
        raise ValueError("username required, password at least 8 characters")
    salt = secrets.token_hex(16)
    try:
        query("INSERT INTO users(username,pw,role,team) VALUES(?,?,?,?)",
              (username, f"{salt}${_hash(password, salt)}", role, team.strip()))
    except sqlite3.IntegrityError:
        raise ValueError("username already exists or invalid role")


def login(username, password):
    rows = query("SELECT * FROM users WHERE username=?", (username.strip(),))
    if not rows:
        return None
    salt, digest = rows[0]["pw"].split("$")
    if not hmac.compare_digest(digest, _hash(password, salt)) or not rows[0]["active"]:
        return None
    return {k: rows[0][k] for k in ("id", "username", "role", "team")}


def users():
    cols = ", ".join(("id", "username", "role", "active", "is_demo", *PROFILE))
    return query(f"SELECT {cols} FROM users ORDER BY username")


def get_user(user_id):
    return next((u for u in users() if u["id"] == user_id), None)


def _boss(user):
    if user["role"] != "supervisor":
        raise PermissionError("supervisor only")


def update_user(actor, user_id, **fields):
    """المشرف يعدل كل بيانات الموظف. لا يقدر يوقف نفسه أو يغير دوره."""
    _boss(actor)
    allowed = {k: v for k, v in fields.items() if k in (*PROFILE, "username", "role", "active")}
    if user_id == actor["id"]:
        allowed.pop("role", None)
        allowed.pop("active", None)
    if "username" in allowed:
        allowed["username"] = allowed["username"].strip()
        if not allowed["username"]:
            raise ValueError("username required")
    if not allowed:
        return
    try:
        query(f"UPDATE users SET {', '.join(k + '=?' for k in allowed)} WHERE id=?", (*allowed.values(), user_id))
    except sqlite3.IntegrityError:
        raise ValueError("username already exists or invalid role")


def set_password(actor, user_id, password):
    """المشرف لأي حساب، والمستخدم لحسابه فقط."""
    if actor["id"] != user_id:
        _boss(actor)
    if len(password) < 8:
        raise ValueError("password at least 8 characters")
    salt = secrets.token_hex(16)
    query("UPDATE users SET pw=? WHERE id=?", (f"{salt}${_hash(password, salt)}", user_id))


def set_timezone(user, value):
    query("UPDATE users SET timezone=? WHERE id=?", (value, user["id"]))


def delete_user(actor, user_id):
    """حذف نهائي للحساب وكل مكالماته."""
    _boss(actor)
    if user_id == actor["id"]:
        raise ValueError("you cannot delete your own account")
    query("DELETE FROM notes WHERE call_id IN (SELECT id FROM calls WHERE user_id=?)", (user_id,))
    for table in ("calls", "uploads", "training"):
        query(f"DELETE FROM {table} WHERE user_id=?", (user_id,))
    query("DELETE FROM users WHERE id=?", (user_id,))


def update_call(actor, call_id, **fields):
    """المشرف: اسم العميل وجواله ونقل المكالمة لموظف ثاني."""
    _boss(actor)
    allowed = {k: v for k, v in fields.items() if k in ("customer_name", "customer_phone", "user_id")}
    if allowed:
        try:
            query(f"UPDATE calls SET {', '.join(k + '=?' for k in allowed)} WHERE id=?", (*allowed.values(), call_id))
        except sqlite3.IntegrityError:
            raise ValueError("this employee already has the same call")


def set_customer(call_id, name, phone):
    query("UPDATE calls SET customer_name=?, customer_phone=? WHERE id=?", (name.strip(), phone.strip(), call_id))


def training_for(user_id):
    return {r["lesson"]: r for r in query("SELECT * FROM training WHERE user_id=?", (user_id,))}


def assign_lesson(actor, user_id, lesson):
    _boss(actor)
    query("INSERT OR IGNORE INTO training(user_id,lesson) VALUES(?,?)", (user_id, lesson))
    query("UPDATE training SET assigned_by=? WHERE user_id=? AND lesson=?", (actor["username"], user_id, lesson))


def save_quiz(user, lesson, score):
    query("INSERT OR IGNORE INTO training(user_id,lesson) VALUES(?,?)", (user["id"], lesson))
    query("UPDATE training SET score=?, done_at=? WHERE user_id=? AND lesson=?",
          (score, str(date.today()), user["id"], lesson))


def text_hash(text):
    return hashlib.sha256(" ".join(text.split()).encode()).hexdigest()


def find_call(user_id, text):
    rows = query("SELECT * FROM calls WHERE user_id=? AND text_hash=?", (user_id, text_hash(text)))
    return _decode(rows)[0] if rows else None


def save_call(user_id, transcript, source, analysis, call_date=None, audio_path=""):
    query("INSERT OR IGNORE INTO calls(user_id,call_date,source,transcript,text_hash,analysis,audio_path,created) "
          "VALUES(?,?,?,?,?,?,?,?)",
          (user_id, str(call_date or date.today()), source, transcript, text_hash(transcript),
           json.dumps(analysis, ensure_ascii=False), audio_path, datetime.now().strftime("%H:%M")))
    return find_call(user_id, transcript)["id"]


def _decode(rows):
    for r in rows:
        r["analysis"] = json.loads(r["analysis"])
    return rows


def calls_for(user):
    """المشرف يشوف الكل، والموظف يشوف مكالماته فقط."""
    sql = "SELECT c.*, u.username, u.team FROM calls c JOIN users u ON u.id=c.user_id"
    if user["role"] == "supervisor":
        return _decode(query(sql + " ORDER BY call_date DESC, c.id DESC"))
    return _decode(query(sql + " WHERE c.user_id=? ORDER BY call_date DESC, c.id DESC", (user["id"],)))


def mark_followed(user, call_id):
    if user["role"] == "supervisor":
        query("UPDATE calls SET followed_up=1 WHERE id=?", (call_id,))
    else:
        query("UPDATE calls SET followed_up=1 WHERE id=? AND user_id=?", (call_id, user["id"]))


def get_report(scope):
    rows = query("SELECT * FROM reports WHERE scope=?", (scope,))
    return (rows[0]["signature"], json.loads(rows[0]["body"])) if rows else (None, None)


def save_report(scope, signature, body):
    query("INSERT OR REPLACE INTO reports VALUES(?,?,?)", (scope, signature, json.dumps(body, ensure_ascii=False)))


def can_see(user, call_id):
    return any(c["id"] == call_id for c in calls_for(user))


def set_flag(user, call_id, flagged):
    if user["role"] == "supervisor":
        query("UPDATE calls SET flagged=? WHERE id=?", (int(flagged), call_id))


def add_note(user, call_id, at, body):
    if can_see(user, call_id) and body.strip():
        query("INSERT INTO notes(call_id,author,at,body) VALUES(?,?,?,?)", (call_id, user["username"], at, body.strip()))


def notes(user, call_id):
    return query("SELECT * FROM notes WHERE call_id=? ORDER BY at", (call_id,)) if can_see(user, call_id) else []


def documents():
    return query("SELECT * FROM documents ORDER BY id DESC")


def add_document(user, name, kind, content):
    if user["role"] != "supervisor":
        raise PermissionError("supervisor only")
    query("INSERT INTO documents(name,type,uploaded,content) VALUES(?,?,?,?)", (name, kind, str(date.today()), content))


def delete_document(user, doc_id):
    if user["role"] == "supervisor":
        query("DELETE FROM documents WHERE id=?", (doc_id,))


def log_upload(user_id, name, size, status, call_id=None, error=""):
    query("INSERT INTO uploads(user_id,name,size,uploaded,status,call_id,error) VALUES(?,?,?,?,?,?,?)",
          (user_id, name, size, str(date.today()), status, call_id, error))


def uploads_for(user):
    if user["role"] == "supervisor":
        return query("SELECT * FROM uploads ORDER BY id DESC LIMIT 50")
    return query("SELECT * FROM uploads WHERE user_id=? ORDER BY id DESC LIMIT 50", (user["id"],))
