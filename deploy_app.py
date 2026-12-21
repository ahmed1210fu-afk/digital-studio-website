"""Production-oriented WSGI deployment app for DIGITAL STUDIO.
Keeps the same SQLite tables used by the local starter app.
"""
from flask import Flask, request, jsonify, send_from_directory, make_response
from urllib.parse import urlsplit
from pathlib import Path
import sqlite3, os, secrets, hashlib, hmac, time, re, html

ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR", str(ROOT / "data"))).expanduser()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB = Path(os.environ.get("DATABASE_PATH", str(DATA_DIR / "company.db"))).expanduser()
SECRET_FILE = DATA_DIR / ".secret"
if SECRET_FILE.exists():
    SECRET = SECRET_FILE.read_bytes()
else:
    SECRET = secrets.token_bytes(32)
    SECRET_FILE.write_bytes(SECRET)
    try: SECRET_FILE.chmod(0o600)
    except OSError: pass

app = Flask(__name__, static_folder="public", static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 20000
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "1").lower() not in ("0", "false", "no")
SESSION_TTL = 8 * 60 * 60


DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

class HybridRow(tuple):
    """A row that supports both row[0] and row['column'] access."""
    def __new__(cls, columns, values):
        obj = super().__new__(cls, values)
        obj._columns = tuple(columns)
        obj._mapping = dict(zip(columns, values))
        return obj

    def __getitem__(self, key):
        if isinstance(key, str):
            return self._mapping[key]
        return super().__getitem__(key)

    def keys(self):
        return self._columns

def postgres_row_factory(cursor):
    columns = [column.name for column in cursor.description]
    return lambda values: HybridRow(columns, values)

class PostgresConnection:
    def __init__(self, raw):
        self.raw = raw

    @staticmethod
    def _sql(query):
        # The app's parameterized SQL uses SQLite-style '?' placeholders only.
        return query.replace("?", "%s")

    def execute(self, query, params=()):
        query = query.replace("BEGIN IMMEDIATE", "BEGIN")
        return self.raw.execute(self._sql(query), params)

    def executescript(self, script):
        for statement in script.split(";"):
            statement = statement.strip()
            if statement:
                self.execute(statement)

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def __enter__(self):
        self.raw.__enter__()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return self.raw.__exit__(exc_type, exc_value, traceback)

def connect():
    if DATABASE_URL:
        try:
            import psycopg
            from psycopg.rows import tuple_row
        except ImportError as exc:
            raise RuntimeError(
                "DATABASE_URL is set but psycopg is not installed. "
                "Install requirements.txt before starting the app."
            ) from exc
        raw = psycopg.connect(
            DATABASE_URL,
            row_factory=postgres_row_factory,
            connect_timeout=10,
            application_name="digital-studio"
        )
        return PostgresConnection(raw)

    c = sqlite3.connect(DB, timeout=20)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA journal_mode=WAL")
    return c

def init_db():
    if DATABASE_URL:
        schema = """
        CREATE TABLE IF NOT EXISTS admins(
          id BIGSERIAL PRIMARY KEY, username TEXT UNIQUE NOT NULL,
          password_hash TEXT NOT NULL, salt TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'owner',
          created_at BIGINT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS requests(
          id BIGSERIAL PRIMARY KEY, ref TEXT UNIQUE NOT NULL,
          name TEXT NOT NULL, phone TEXT NOT NULL, email TEXT NOT NULL,
          business TEXT NOT NULL, site_type TEXT NOT NULL, package TEXT NOT NULL DEFAULT '',
          budget TEXT NOT NULL DEFAULT '', deadline TEXT NOT NULL DEFAULT '',
          details TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new',
          created_at BIGINT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages(
          id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL,
          message TEXT NOT NULL, created_at BIGINT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit(
          id BIGSERIAL PRIMARY KEY, admin_id BIGINT,
          action TEXT NOT NULL, item TEXT NOT NULL, created_at BIGINT NOT NULL,
          FOREIGN KEY(admin_id) REFERENCES admins(id)
        );
        CREATE TABLE IF NOT EXISTS admin_sessions(
          token_hash TEXT PRIMARY KEY, admin_id BIGINT NOT NULL,
          expires_at BIGINT NOT NULL, created_at BIGINT NOT NULL,
          FOREIGN KEY(admin_id) REFERENCES admins(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS security_events(
          id BIGSERIAL PRIMARY KEY, event_key TEXT NOT NULL,
          window_start BIGINT NOT NULL, hits INTEGER NOT NULL,
          UNIQUE(event_key, window_start)
        );
        """
        with connect() as c:
            c.executescript(schema)
            c.commit()
    else:
        with connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS admins(
              id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
              password_hash TEXT NOT NULL, salt TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'owner',
              created_at INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS requests(
              id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT UNIQUE NOT NULL,
              name TEXT NOT NULL, phone TEXT NOT NULL, email TEXT NOT NULL,
              business TEXT NOT NULL, site_type TEXT NOT NULL, package TEXT NOT NULL DEFAULT '',
              budget TEXT NOT NULL DEFAULT '', deadline TEXT NOT NULL DEFAULT '',
              details TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new',
              created_at INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS messages(
              id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL,
              message TEXT NOT NULL, created_at INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS audit(
              id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER,
              action TEXT NOT NULL, item TEXT NOT NULL, created_at INTEGER NOT NULL,
              FOREIGN KEY(admin_id) REFERENCES admins(id));
            CREATE TABLE IF NOT EXISTS admin_sessions(
              token_hash TEXT PRIMARY KEY, admin_id INTEGER NOT NULL,
              expires_at INTEGER NOT NULL, created_at INTEGER NOT NULL,
              FOREIGN KEY(admin_id) REFERENCES admins(id) ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS security_events(
              id INTEGER PRIMARY KEY AUTOINCREMENT, event_key TEXT NOT NULL,
              window_start INTEGER NOT NULL, hits INTEGER NOT NULL,
              UNIQUE(event_key, window_start));
            """)
            c.commit()

def pw_hash(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310000)
    return digest.hex(), salt.hex()

def clean(v, maxlen=2000):
    return str(v or "").strip()[:maxlen]

def valid_email(v):
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v))

def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}

def json_error(message, code):
    return jsonify({"error": message}), code

def csrf_cookie_value():
    return request.cookies.get("csrf", "")

def origin_ok():
    origin = request.headers.get("Origin")
    if not origin:
        return True
    return urlsplit(origin).netloc.lower() == request.host.lower()

def csrf_ok():
    token = request.headers.get("X-CSRF-Token", "")
    cookie = csrf_cookie_value()
    return bool(token and cookie and hmac.compare_digest(token, cookie) and origin_ok())

def issue_cookie(resp, name, value, max_age, httponly):
    resp.set_cookie(name, value, max_age=max_age, path="/",
                    secure=COOKIE_SECURE, httponly=httponly, samesite="Strict")
    return resp

def current_admin():
    raw = request.cookies.get("sid", "")
    if not raw or len(raw) > 200:
        return None
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    now = int(time.time())
    with connect() as c:
        row = c.execute("""SELECT a.id,a.username,a.role,s.token_hash
                           FROM admin_sessions s JOIN admins a ON a.id=s.admin_id
                           WHERE s.token_hash=? AND s.expires_at>?""",
                        (token_hash, now)).fetchone()
    return row

def rate_allowed(key, limit, window):
    now = int(time.time())
    start = now - (now % window)
    with connect() as c:
        row = c.execute("SELECT hits FROM security_events WHERE event_key=? AND window_start=?",
                        (key, start)).fetchone()
        if row and row["hits"] >= limit:
            return False
        c.execute("""INSERT INTO security_events(event_key,window_start,hits) VALUES(?,?,1)
                     ON CONFLICT(event_key,window_start) DO UPDATE SET hits=hits+1""",
                  (key, start))
        c.execute("DELETE FROM security_events WHERE window_start < ?", (now - 86400,))
        c.commit()
    return True

@app.after_request
def security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    resp.headers["Cache-Control"] = "no-store" if request.path.startswith("/api/") else "public, max-age=300"
    # Avoid a restrictive CSP until inline styles/scripts in the existing public pages are audited.
    return resp

@app.get("/")
def home():
    return send_from_directory(app.static_folder, "index.html")

@app.get("/api/health")
def health():
    return jsonify({"ok": True, "service": "digital-studio"})

@app.get("/api/csrf")
def get_csrf():
    token = secrets.token_urlsafe(32)
    resp = make_response(jsonify({"token": token}))
    issue_cookie(resp, "csrf", token, 3600, False)
    return resp

@app.get("/api/admin/setup-status")
def setup_status():
    with connect() as c:
        configured = c.execute("SELECT COUNT(*) FROM admins").fetchone()[0] > 0
    return jsonify({"configured": configured})

@app.get("/api/admin/me")
def admin_me():
    u = current_admin()
    return jsonify({"authenticated": bool(u),
                    "user": ({"id": u["id"], "username": u["username"], "role": u["role"]} if u else None)})

@app.get("/api/admin/requests")
def admin_requests():
    if not current_admin(): return json_error("unauthorized", 401)
    with connect() as c:
        rows = c.execute("""SELECT ref,name,phone,email,business,site_type,package,status,created_at
                            FROM requests ORDER BY id DESC LIMIT 200""").fetchall()
    return jsonify({"items": [dict(x) for x in rows]})

@app.get("/api/admin/messages")
def admin_messages():
    if not current_admin(): return json_error("unauthorized", 401)
    with connect() as c:
        rows = c.execute("""SELECT id,name,email,message,created_at FROM messages
                            ORDER BY id DESC LIMIT 200""").fetchall()
    return jsonify({"items": [dict(x) for x in rows]})

@app.get("/api/admin/summary")
def admin_summary():
    if not current_admin(): return json_error("unauthorized", 401)
    with connect() as c:
        total = c.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
        new_count = c.execute("SELECT COUNT(*) FROM requests WHERE status='new'").fetchone()[0]
        messages = c.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    return jsonify({"requests": total, "new_requests": new_count, "messages": messages})

@app.post("/api/requests")
def create_request():
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()
    if not rate_allowed("request:" + ip, 8, 600):
        return json_error("محاولات كثيرة. حاول لاحقاً.", 429)
    d = body()
    name=clean(d.get("name"),100); phone=clean(d.get("phone"),30)
    email=clean(d.get("email"),150); business=clean(d.get("business"),60)
    site_type=clean(d.get("site_type"),80); package=clean(d.get("package"),100)
    budget=clean(d.get("budget"),60); deadline=clean(d.get("deadline"),60)
    details=clean(d.get("details"),2000)
    if not all([name,phone,email,business,site_type,details]) or not valid_email(email):
        return json_error("راجع الحقول المطلوبة والبريد الإلكتروني.", 400)
    if len(phone) < 7: return json_error("رقم الهاتف غير مكتمل.", 400)
    now=int(time.time()); ref="DS-"+secrets.token_hex(4).upper()
    with connect() as c:
        c.execute("""INSERT INTO requests(ref,name,phone,email,business,site_type,package,budget,deadline,details,created_at)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                  (ref,name,phone,email,business,site_type,package,budget,deadline,details,now))
        c.commit()
    return jsonify({"ok":True,"reference":ref}), 201

@app.post("/api/contact")
def contact():
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()
    if not rate_allowed("contact:" + ip, 10, 600):
        return json_error("محاولات كثيرة. حاول لاحقاً.", 429)
    d=body(); name=clean(d.get("name"),100); email=clean(d.get("email"),150)
    msg=clean(d.get("message"),1500)
    if not name or not valid_email(email) or not msg:
        return json_error("راجع البيانات المطلوبة.",400)
    with connect() as c:
        c.execute("INSERT INTO messages(name,email,message,created_at) VALUES(?,?,?,?)",
                  (name,email,msg,int(time.time())))
        c.commit()
    return jsonify({"ok":True}),201

@app.post("/api/admin/setup")
def setup_admin():
    if not csrf_ok(): return json_error("تعذر التحقق من الطلب. حدّث الصفحة وحاول مجدداً.",403)
    d=body(); username=clean(d.get("username"),40); password=str(d.get("password") or "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{4,40}",username) or len(password)<14:
        return json_error("اسم المستخدم 4 أحرف على الأقل وكلمة المرور 14 حرفاً على الأقل.",400)
    ph,salt=pw_hash(password); now=int(time.time())
    try:
        with connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT COUNT(*) FROM admins").fetchone()[0]:
                c.rollback()
                return json_error("تم إعداد حساب الإدارة بالفعل.",403)
            c.execute("INSERT INTO admins(username,password_hash,salt,role,created_at) VALUES(?,?,?,?,?)",
                      (username,ph,salt,"owner",now))
            c.commit()
    except Exception as exc:
        if not (isinstance(exc, sqlite3.IntegrityError) or exc.__class__.__name__ == "UniqueViolation"):
            raise
        return json_error("تعذر إنشاء الحساب. جرّب اسم مستخدم آخر.",400)
    return jsonify({"ok":True,"message":"تم إنشاء حساب الإدارة. سجّل الدخول."}),201

@app.post("/api/admin/login")
def login():
    if not csrf_ok(): return json_error("تعذر التحقق من الطلب. حدّث الصفحة وحاول مجدداً.",403)
    d=body(); username=clean(d.get("username"),40); password=str(d.get("password") or "")
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()
    if not rate_allowed("login:" + ip + ":" + username.lower(), 5, 900):
        return json_error("محاولات دخول كثيرة. انتظر قليلاً ثم حاول مجدداً.",429)
    with connect() as c:
        u=c.execute("SELECT * FROM admins WHERE username=?",(username,)).fetchone()
    if not u:
        # Keep unknown usernames on a similar password-hash path.
        pw_hash(password, b"0123456789abcdef")
        return json_error("بيانات الدخول غير صحيحة.",401)
    digest,_=pw_hash(password,bytes.fromhex(u["salt"]))
    if not hmac.compare_digest(digest,u["password_hash"]):
        return json_error("بيانات الدخول غير صحيحة.",401)
    token=secrets.token_urlsafe(48); token_hash=hashlib.sha256(token.encode()).hexdigest()
    expiry=int(time.time())+SESSION_TTL
    with connect() as c:
        c.execute("DELETE FROM admin_sessions WHERE expires_at<=?",(int(time.time()),))
        c.execute("INSERT INTO admin_sessions(token_hash,admin_id,expires_at,created_at) VALUES(?,?,?,?)",
                  (token_hash,u["id"],expiry,int(time.time())))
        c.commit()
    resp=make_response(jsonify({"ok":True}))
    issue_cookie(resp,"sid",token,SESSION_TTL,True)
    return resp

@app.post("/api/admin/logout")
def logout():
    if not csrf_ok(): return json_error("csrf",403)
    raw=request.cookies.get("sid","")
    if raw:
        token_hash=hashlib.sha256(raw.encode()).hexdigest()
        with connect() as c:
            c.execute("DELETE FROM admin_sessions WHERE token_hash=?",(token_hash,)); c.commit()
    resp=make_response(jsonify({"ok":True}))
    issue_cookie(resp,"sid","",0,True)
    return resp

@app.post("/api/admin/requests/status")
def update_status():
    u=current_admin()
    if not u: return json_error("unauthorized",401)
    if not csrf_ok(): return json_error("csrf",403)
    d=body(); ref=clean(d.get("ref"),30); status=clean(d.get("status"),30)
    allowed={"new","review","contacted","quoted","accepted","in_progress","completed","rejected","cancelled"}
    if status not in allowed: return json_error("حالة غير صالحة.",400)
    with connect() as c:
        cur=c.execute("UPDATE requests SET status=? WHERE ref=?",(status,ref))
        if cur.rowcount:
            c.execute("INSERT INTO audit(admin_id,action,item,created_at) VALUES(?,?,?,?)",
                      (u["id"],"request_status",ref,int(time.time())))
        c.commit()
    return (jsonify({"ok":True}) if cur.rowcount else json_error("الطلب غير موجود.",404))

@app.errorhandler(404)
def not_found(_):
    if request.path.startswith("/api/"): return json_error("not found",404)
    return "Not found",404

init_db()
