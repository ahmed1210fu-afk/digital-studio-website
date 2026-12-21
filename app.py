#!/usr/bin/env python3
"""Lightweight, dependency-free starter backend for the company website.
Production deployment still requires HTTPS, secure secret management, backups and security review.
"""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse
import sqlite3, secrets, hashlib, hmac, json, time, os, re, html
from http.cookies import SimpleCookie

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "company.db"
DB.parent.mkdir(exist_ok=True)
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))
SECRET_FILE = ROOT / "data" / ".secret"
if SECRET_FILE.exists():
    SECRET = SECRET_FILE.read_bytes()
else:
    SECRET = secrets.token_bytes(32)
    SECRET_FILE.write_bytes(SECRET)
    try: SECRET_FILE.chmod(0o600)
    except OSError: pass

def connect():
    c=sqlite3.connect(DB, timeout=15)
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    return c

def init_db():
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
        """)
        c.commit()

def pw_hash(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310000)
    return digest.hex(), salt.hex()

def esc(v): return html.escape(str(v), quote=True)
def valid_email(v): return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v))
def clean(v, maxlen=2000): return str(v or "").strip()[:maxlen]

class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a, directory=str(ROOT/"public"), **kw)
    def log_message(self, fmt, *args): print("%s - %s"%(self.address_string(),fmt%args))
    def send_json(self, code, obj, extra=None):
        data=json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","strict-origin-when-cross-origin")
        self.send_header("Cache-Control","no-store")
        if extra:
            for k,v in extra.items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(data)
    def body(self):
        try: n=int(self.headers.get("Content-Length","0"))
        except ValueError: return {}
        if n<0 or n>20000: return {}
        try: return json.loads(self.rfile.read(n) or b"{}")
        except Exception: return {}
    def cookie(self):
        jar=SimpleCookie()
        try: jar.load(self.headers.get("Cookie",""))
        except Exception: pass
        return jar
    def session(self):
        tok=self.cookie().get("sid")
        if not tok: return None
        raw=tok.value
        if "." not in raw: return None
        sid,sig=raw.rsplit(".",1)
        expected=hmac.new(SECRET,sid.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig,expected): return None
        try:
            uid,expiry=sid.split(":",1); uid=int(uid); expiry=int(expiry)
        except Exception: return None
        if expiry < int(time.time()): return None
        with connect() as c: return c.execute("SELECT id,username,role FROM admins WHERE id=?",(uid,)).fetchone()
    def csrf_ok(self):
        token=self.headers.get("X-CSRF-Token","")
        cookie=self.cookie().get("csrf")
        return bool(cookie and token and hmac.compare_digest(cookie.value,token))
    def do_GET(self):
        p=urlparse(self.path).path
        if p=="/api/health": return self.send_json(200,{"ok":True,"service":"company-site"})
        if p=="/api/admin/setup-status":
            with connect() as c: configured = c.execute("SELECT COUNT(*) FROM admins").fetchone()[0] > 0
            return self.send_json(200,{"configured":configured})
        if p=="/api/admin/me":
            u=self.session()
            return self.send_json(200,{"authenticated":bool(u),"user":dict(u) if u else None})
        if p=="/api/admin/requests":
            u=self.session()
            if not u: return self.send_json(401,{"error":"unauthorized"})
            with connect() as c: rows=c.execute("SELECT ref,name,phone,email,business,site_type,package,status,created_at FROM requests ORDER BY id DESC LIMIT 200").fetchall()
            return self.send_json(200,{"items":[dict(x) for x in rows]})
        if p=="/api/admin/messages":
            u=self.session()
            if not u: return self.send_json(401,{"error":"unauthorized"})
            with connect() as c: rows=c.execute("SELECT id,name,email,message,created_at FROM messages ORDER BY id DESC LIMIT 200").fetchall()
            return self.send_json(200,{"items":[dict(x) for x in rows]})
        if p=="/api/admin/summary":
            u=self.session()
            if not u: return self.send_json(401,{"error":"unauthorized"})
            with connect() as c:
                total=c.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
                new_count=c.execute("SELECT COUNT(*) FROM requests WHERE status='new'").fetchone()[0]
                messages=c.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            return self.send_json(200,{"requests":total,"new_requests":new_count,"messages":messages})
        if p=="/api/csrf":
            token=secrets.token_urlsafe(32)
            return self.send_json(200,{"token":token}, {"Set-Cookie":f"csrf={token}; SameSite=Strict; Path=/"})
        if p=="/": self.path="/index.html"
        return super().do_GET()
    def do_POST(self):
        p=urlparse(self.path).path; data=self.body()
        if p=="/api/requests":
            # Public endpoint: strict size/field validation and simple IP-based throttle.
            ip=self.client_address[0]
            now=int(time.time())
            if not rate_limit(ip,now): return self.send_json(429,{"error":"محاولات كثيرة. حاول لاحقاً."})
            name=clean(data.get("name"),100); phone=clean(data.get("phone"),30)
            email=clean(data.get("email"),150); business=clean(data.get("business"),60)
            site_type=clean(data.get("site_type"),80); package=clean(data.get("package"),100)
            budget=clean(data.get("budget"),60); deadline=clean(data.get("deadline"),60)
            details=clean(data.get("details"),2000)
            if not all([name,phone,email,business,site_type,details]) or not valid_email(email):
                return self.send_json(400,{"error":"راجع الحقول المطلوبة والبريد الإلكتروني."})
            if len(phone)<7: return self.send_json(400,{"error":"رقم الهاتف غير مكتمل."})
            ref="SQ-"+secrets.token_hex(4).upper()
            with connect() as c:
                c.execute("INSERT INTO requests(ref,name,phone,email,business,site_type,package,budget,deadline,details,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  (ref,name,phone,email,business,site_type,package,budget,deadline,details,now))
                c.commit()
            return self.send_json(201,{"ok":True,"reference":ref})
        if p=="/api/contact":
            name=clean(data.get("name"),100); email=clean(data.get("email"),150); msg=clean(data.get("message"),1500)
            if not name or not valid_email(email) or not msg: return self.send_json(400,{"error":"راجع البيانات المطلوبة."})
            with connect() as c:
                c.execute("INSERT INTO messages(name,email,message,created_at) VALUES(?,?,?,?)",(name,email,msg,int(time.time())))
                c.commit()
            return self.send_json(201,{"ok":True})
        if p=="/api/admin/setup":
            # One-time setup only. No default password is shipped.
            username=clean(data.get("username"),40); password=str(data.get("password") or "")
            with connect() as c:
                if c.execute("SELECT COUNT(*) FROM admins").fetchone()[0]:
                    return self.send_json(403,{"error":"تم إعداد حساب الإدارة بالفعل."})
                if not re.fullmatch(r"[A-Za-z0-9_.-]{4,40}",username) or len(password)<14:
                    return self.send_json(400,{"error":"اسم المستخدم 4 أحرف على الأقل وكلمة المرور 14 حرفاً على الأقل."})
                ph,salt=pw_hash(password)
                c.execute("INSERT INTO admins(username,password_hash,salt,role,created_at) VALUES(?,?,?,?,?)",(username,ph,salt,"owner",int(time.time())))
                c.commit()
            return self.send_json(201,{"ok":True,"message":"تم إنشاء حساب الإدارة. سجّل الدخول."})
        if p=="/api/admin/login":
            username=clean(data.get("username"),40); password=str(data.get("password") or "")
            with connect() as c: u=c.execute("SELECT * FROM admins WHERE username=?",(username,)).fetchone()
            if not u: return self.send_json(401,{"error":"بيانات الدخول غير صحيحة."})
            digest,_=pw_hash(password,bytes.fromhex(u["salt"]))
            if not hmac.compare_digest(digest,u["password_hash"]): return self.send_json(401,{"error":"بيانات الدخول غير صحيحة."})
            sid=f'{u["id"]}:{int(time.time())+8*3600}'
            sig=hmac.new(SECRET,sid.encode(),hashlib.sha256).hexdigest()
            cookie=f"sid={sid}.{sig}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800"
            return self.send_json(200,{"ok":True},{"Set-Cookie":cookie})
        if p=="/api/admin/logout":
            if not self.csrf_ok(): return self.send_json(403,{"error":"csrf"})
            return self.send_json(200,{"ok":True},{"Set-Cookie":"sid=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"})
        if p=="/api/admin/requests/status":
            u=self.session()
            if not u: return self.send_json(401,{"error":"unauthorized"})
            if not self.csrf_ok(): return self.send_json(403,{"error":"csrf"})
            ref=clean(data.get("ref"),30); status=clean(data.get("status"),30)
            allowed={"new","review","contacted","quoted","accepted","in_progress","completed","rejected","cancelled"}
            if status not in allowed: return self.send_json(400,{"error":"حالة غير صالحة."})
            with connect() as c:
                cur=c.execute("UPDATE requests SET status=? WHERE ref=?",(status,ref))
                if cur.rowcount: c.execute("INSERT INTO audit(admin_id,action,item,created_at) VALUES(?,?,?,?)",(u["id"],"request_status",ref,int(time.time())))
                c.commit()
            return self.send_json(200,{"ok":True}) if cur.rowcount else self.send_json(404,{"error":"الطلب غير موجود."})
        return self.send_json(404,{"error":"not found"})

_RATE={}
def rate_limit(ip,now):
    hits=[t for t in _RATE.get(ip,[]) if now-t<600]
    if len(hits)>=8: _RATE[ip]=hits; return False
    hits.append(now); _RATE[ip]=hits
    return True

if __name__=="__main__":
    init_db()
    print(f"Company website running at http://{HOST}:{PORT}")
    print("First visit /admin/setup to create the first administrator.")
    ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
