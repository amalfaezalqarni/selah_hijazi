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
CREATE TABLE IF NOT EXISTS uploads(id INTEGER PRIMARY KEY, user_id INTEGER, name TEXT, size INTEGER,
  uploaded TEXT, status TEXT, call_id INTEGER, error TEXT DEFAULT '');
"""
NEW_COLUMNS = {"audio_path": "TEXT DEFAULT ''", "flagged": "INTEGER DEFAULT 0", "created": "TEXT DEFAULT ''"}


def query(sql, args=()):
    with closing(sqlite3.connect(PATH, timeout=30)) as con:
        con.row_factory = sqlite3.Row
        con.executescript(SCHEMA)
        have = {r["name"] for r in con.execute("PRAGMA table_info(calls)")}
        for column, kind in NEW_COLUMNS.items():
            if column not in have:
                con.execute(f"ALTER TABLE calls ADD COLUMN {column} {kind}")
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
    if not hmac.compare_digest(digest, _hash(password, salt)):
        return None
    return {k: rows[0][k] for k in ("id", "username", "role", "team")}


def users():
    return query("SELECT id,username,role,team FROM users ORDER BY username")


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
