#!/usr/bin/env python3
"""
vulndemo - a deliberately insecure web app for a security demo / hackday.

EVERY LINE OF SECURITY LOGIC HERE IS INTENTIONALLY BROKEN.
Do not copy any of it into anything real. It binds to 127.0.0.1 on purpose.

Standard library only, so it runs with no install step:

    python3 app.py                 ->  http://127.0.0.1:8099
    PORT=9000 python3 app.py

Vulnerabilities are numbered VULN 01..VULN 13 here and in README.md.
"""

import base64
import hashlib
import html
import os
import pickle
import sqlite3
import subprocess
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "vulndemo.db")
PUBLIC_DIR = os.path.join(HERE, "public")

# VULN 11: hardcoded secrets committed to the repo.
SECRET_KEY = "s3cr3t-signing-key-do-not-commit"
ADMIN_BOOTSTRAP_PASSWORD = "sunshine"

CSS = """
:root{--ink:#16181d;--muted:#6b7280;--line:#e5e7eb;--accent:#b3261e}
*{box-sizing:border-box}
body{margin:0;font:16px/1.5 ui-sans-serif,system-ui,-apple-system,sans-serif;color:var(--ink);background:#fbfbfd}
header{display:flex;gap:.9rem;align-items:center;flex-wrap:wrap;padding:.8rem 1.2rem;border-bottom:1px solid var(--line);background:#fff;position:sticky;top:0}
header b{color:var(--accent);letter-spacing:.02em}
header a{color:var(--muted);text-decoration:none;font-size:.88rem}
header a:hover{color:var(--ink)}
header .who{margin-left:auto;font-size:.8rem;color:var(--muted)}
main{max-width:48rem;margin:2rem auto;padding:0 1.2rem}
h1{font-size:1.35rem;margin:.2rem 0 1rem}
h3{margin:.2rem 0 .4rem;font-size:1rem}
input,textarea,button{font:inherit;padding:.5rem .6rem;border:1px solid var(--line);border-radius:6px;background:#fff}
textarea{width:100%;min-height:4.5rem}
button{background:var(--ink);color:#fff;border-color:var(--ink);cursor:pointer}
form.stack{display:flex;flex-direction:column;gap:.55rem;max-width:22rem}
article{border:1px solid var(--line);border-radius:8px;padding:.8rem 1rem;margin:.7rem 0;background:#fff}
small{color:var(--muted)}
pre{background:#11131a;color:#e7e9ef;padding:.8rem;border-radius:8px;overflow:auto;font-size:.8rem;line-height:1.45}
code{font-size:.85rem;background:#eef0f4;padding:.1rem .3rem;border-radius:4px}
a{color:#0b57d0}
footer{max-width:48rem;margin:3rem auto 2rem;padding:0 1.2rem;color:var(--muted);font-size:.78rem}
.bad{color:var(--accent);font-weight:600}
.hint{color:var(--muted);font-size:.85rem}
"""


# --------------------------------------------------------------------------
# data layer
# --------------------------------------------------------------------------
def md5(text: str) -> str:
    # VULN 11: unsalted MD5 as a password hash.
    return hashlib.md5(text.encode()).hexdigest()


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def seed() -> None:
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                username TEXT, password TEXT, role TEXT, email TEXT
            );
            CREATE TABLE notes (
                id INTEGER PRIMARY KEY,
                owner TEXT, title TEXT, body TEXT, private INTEGER DEFAULT 0
            );
            CREATE TABLE secrets (
                id INTEGER PRIMARY KEY,
                owner TEXT, name TEXT, value TEXT
            );
            """
        )
        conn.executemany(
            "INSERT INTO users (username, password, role, email) VALUES (?,?,?,?)",
            [
                ("admin", md5(ADMIN_BOOTSTRAP_PASSWORD), "admin", "admin@vulndemo.local"),
                ("alice", md5("alice123"), "user", "alice@vulndemo.local"),
                ("bob", md5("hunter2"), "user", "bob@vulndemo.local"),
            ],
        )
        conn.executemany(
            "INSERT INTO notes (owner, title, body, private) VALUES (?,?,?,?)",
            [
                ("admin", "Bienvenida", "Esta app es vulnerable a proposito. Ver README.", 0),
                ("alice", "Compra", "leche, huevos, pan", 0),
                ("admin", "NO COMPARTIR", "Rotar la password del panel el lunes. PIN caja: 7788", 1),
                ("bob", "Diario", "Hoy he aprendido a forjar cookies de sesion.", 1),
            ],
        )
        conn.executemany(
            "INSERT INTO secrets (owner, name, value) VALUES (?,?,?)",
            [
                ("admin", "aws_access_key", "AKIA-VULNDEMO-FAKE-0001"),
                ("bob", "bank_pin", "4321"),
            ],
        )


def param(qs: dict, name: str, default: str = "") -> str:
    values = qs.get(name)
    return values[0] if values else default


# --------------------------------------------------------------------------
# html
# --------------------------------------------------------------------------
def page(title: str, body: str, who: str = "") -> str:
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} - vulndemo</title><style>{CSS}</style></head>
<body>
<header>
  <b>vulndemo</b>
  <a href="/">home</a>
  <a href="/search?q=">search</a>
  <a href="/note?id=1">note</a>
  <a href="/download?file=welcome.txt">download</a>
  <a href="/ping?host=127.0.0.1">ping</a>
  <a href="/import">import</a>
  <a href="/admin">admin</a>
  <a href="/reset">reset</a>
  <span class="who">{who}</span>
</header>
<main><h1>{title}</h1>
{body}
</main>
<footer>Intencionadamente vulnerable. Solo localhost. No desplegar nunca.</footer>
</body></html>"""


# --------------------------------------------------------------------------
# http
# --------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "vulndemo/0.1"

    # ---- plumbing -------------------------------------------------------
    def _send(self, code, body, content_type="text/html; charset=utf-8", headers=None):
        payload = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if payload:
            self.wfile.write(payload)

    def _who(self) -> str:
        session = self.session()
        if not session:
            return 'no session - <a href="/login">login</a>'
        user, role = session
        return f'{user} ({role}) - <a href="/logout">logout</a>'

    def session(self):
        # VULN 04: the whole session is a base64 blob the client fully controls,
        # with no signature and no server-side state. The role is taken on trust.
        raw = self.headers.get("Cookie", "")
        for part in raw.split(";"):
            key, _, value = part.strip().partition("=")
            if key == "auth" and value:
                try:
                    user, role = base64.b64decode(value).decode().split(":", 1)
                    return user, role
                except Exception:
                    return None
        return None

    def log_message(self, fmt, *args):
        print(f"[vulndemo] {self.address_string()} {fmt % args}")

    # ---- routing --------------------------------------------------------
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        route, q = parsed.path, urllib.parse.parse_qs(parsed.query)
        try:
            if route == "/":
                self.page_index()
            elif route == "/login":
                self._send(200, page("Login", self.login_form(), self._who()))
            elif route == "/logout":
                self._send(302, "", headers={"Location": "/", "Set-Cookie": "auth=; Path=/; Max-Age=0"})
            elif route == "/search":
                self.page_search(param(q, "q"))
            elif route == "/note":
                self.page_note(param(q, "id", "1"))
            elif route == "/download":
                self.page_download(param(q, "file", "welcome.txt"))
            elif route == "/ping":
                self.page_ping(param(q, "host", "127.0.0.1"))
            elif route == "/import":
                self.page_import(param(q, "data"))
            elif route == "/admin":
                self.page_admin()
            elif route == "/reset":
                # VULN 12: destructive action, no auth, no CSRF token, plain GET.
                seed()
                self._send(302, "", headers={"Location": "/"})
            else:
                self._send(404, page("404", '<p>No existe. <a href="/">volver</a></p>', self._who()))
        except BrokenPipeError:
            pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "replace")
        form = urllib.parse.parse_qs(raw)
        route = urllib.parse.urlparse(self.path).path
        try:
            if route == "/login":
                self.post_login(form)
            elif route == "/note":
                self.post_note(form)
            else:
                self._send(404, page("404", "<p>No existe.</p>", self._who()))
        except BrokenPipeError:
            pass

    # ---- pages ----------------------------------------------------------
    def page_index(self):
        with db() as conn:
            rows = conn.execute(
                "SELECT id, owner, title, body FROM notes WHERE private = 0 ORDER BY id"
            ).fetchall()
        cards = "".join(
            f'<article><h3><a href="/note?id={r["id"]}">{r["title"]}</a></h3>'
            f'<div>{r["body"]}</div><small>#{r["id"]} por {r["owner"]}</small></article>'
            for r in rows
        )
        body = f"""
<p class="hint">Demo de seguridad. Cada fallo esta numerado en el codigo y en el README.</p>
<h3>Notas publicas</h3>
{cards}
<h3>Anadir nota</h3>
{self.note_form()}
<h3>Endpoints</h3>
<ul>
  <li><a href="/login">/login</a> - SQL injection</li>
  <li><a href="/search?q=hola">/search?q=</a> - SQL injection + XSS reflejado</li>
  <li><a href="/note?id=3">/note?id=3</a> - IDOR + XSS almacenado</li>
  <li><a href="/download?file=welcome.txt">/download?file=</a> - path traversal</li>
  <li><a href="/ping?host=127.0.0.1">/ping?host=</a> - command injection</li>
  <li><a href="/import">/import?data=</a> - pickle = RCE</li>
  <li><a href="/admin">/admin</a> - cookie forjada</li>
</ul>"""
        self._send(200, page("vulndemo", body, self._who()))

    def login_form(self, error: str = "") -> str:
        msg = f'<p class="bad">{error}</p>' if error else ""
        return f"""{msg}
<form class="stack" method="post" action="/login">
  <input name="username" placeholder="usuario" autocomplete="off">
  <input name="password" type="password" placeholder="password">
  <button>Entrar</button>
</form>
<p class="hint">Credenciales de demo: admin / sunshine &middot; alice / alice123 &middot; bob / hunter2</p>"""

    def note_form(self) -> str:
        return """<form class="stack" method="post" action="/note">
  <input name="title" placeholder="titulo">
  <textarea name="body" placeholder="cuerpo (se renderiza sin escapar)"></textarea>
  <button>Publicar</button>
</form>"""

    def post_login(self, form):
        username = param(form, "username")
        password = param(form, "password")
        # VULN 01: string interpolation into SQL, straight from the request body.
        sql = (
            "SELECT id, username, role FROM users "
            f"WHERE username='{username}' AND password='{md5(password)}'"
        )
        try:
            with db() as conn:
                row = conn.execute(sql).fetchone()
        except sqlite3.Error as exc:
            # VULN 13: error + query echoed back to the client.
            self._send(500, page("SQL error", f"<pre>{html.escape(sql)}</pre><pre>{exc}</pre>", self._who()))
            return
        if not row:
            self._send(401, page("Login", self.login_form("Usuario o password incorrectos."), self._who()))
            return
        token = base64.b64encode(f'{row["username"]}:{row["role"]}'.encode()).decode()
        self._send(
            302, "",
            headers={"Location": "/", "Set-Cookie": f"auth={token}; Path=/"},
        )

    def post_note(self, form):
        title = param(form, "title") or "sin titulo"
        body = param(form, "body")
        session = self.session()
        owner = session[0] if session else "anonimo"
        # VULN 12: no CSRF token, no auth required, no input validation.
        with db() as conn:
            conn.execute(
                "INSERT INTO notes (owner, title, body, private) VALUES (?,?,?,0)",
                (owner, title, body),
            )
        self._send(302, "", headers={"Location": "/"})

    def page_search(self, q: str):
        # VULN 02: SQL injection in the LIKE clauses (UNION works).
        sql = (
            "SELECT id, owner, title, body, private FROM notes "
            f"WHERE title LIKE '%{q}%' OR body LIKE '%{q}%'"
        )
        try:
            with db() as conn:
                rows = conn.execute(sql).fetchall()
            cards = "".join(
                f'<article><h3>{r["title"]}</h3><div>{r["body"]}</div>'
                f'<small>#{r["id"]} por {r["owner"]} - private={r["private"]}</small></article>'
                for r in rows
            ) or '<p class="hint">Sin resultados.</p>'
        except sqlite3.Error as exc:
            cards = f'<p class="bad">SQL error</p><pre>{html.escape(sql)}</pre><pre>{exc}</pre>'
        body = f"""
<form method="get" action="/search">
  <input name="q" value="{q}" placeholder="buscar"> <button>Buscar</button>
</form>
{cards}"""
        # VULN 06: q is echoed back into the value attribute unescaped.
        self._send(200, page("Buscar", body, self._who()))

    def page_note(self, note_id: str):
        # VULN 03: raw interpolation in a numeric parameter (0 UNION SELECT ...).
        sql = f"SELECT id, owner, title, body, private FROM notes WHERE id={note_id}"
        try:
            with db() as conn:
                row = conn.execute(sql).fetchone()
        except sqlite3.Error as exc:
            self._send(500, page("SQL error", f"<pre>{html.escape(sql)}</pre><pre>{exc}</pre>", self._who()))
            return
        if not row:
            self._send(404, page("404", "<p>Nota no encontrada.</p>", self._who()))
            return
        # VULN 05: no ownership check - private notes are readable by id.
        # VULN 07: title/body rendered raw, so stored XSS executes.
        body = f"""<article><h3>{row["title"]}</h3><div>{row["body"]}</div>
<small>#{row["id"]} por {row["owner"]} - private={row["private"]}</small></article>
<h3>Comentar</h3>
{self.note_form()}"""
        self._send(200, page(f'Nota {row["id"]}', body, self._who()))

    def page_download(self, filename: str):
        # VULN 08: no normalization, no allowlist - ../../etc/hosts works.
        target = os.path.join(PUBLIC_DIR, filename)
        try:
            with open(target, "rb") as fh:
                content = fh.read()
        except OSError as exc:
            self._send(404, page("404", f"<pre>{html.escape(target)}\n{exc}</pre>", self._who()))
            return
        self._send(200, content, content_type="text/plain; charset=utf-8")

    def page_ping(self, host: str):
        # VULN 09: user input interpolated into a shell command.
        cmd = f"ping -c 1 {host}"
        try:
            proc = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
            out = (proc.stdout or "") + (proc.stderr or "")
        except subprocess.TimeoutExpired:
            out = "timeout"
        body = f"<p><code>{html.escape(cmd)}</code></p><pre>{html.escape(out)}</pre>"
        self._send(200, page("ping", body, self._who()))

    def page_import(self, data: str):
        if not data:
            body = """<p class="hint">Pega un blob base64 de un objeto pickle.
Genera uno con:</p>
<pre>python3 -c "import base64,pickle;print(base64.b64encode(pickle.dumps({'hola':'mundo'})).decode())"</pre>"""
            self._send(200, page("import", body, self._who()))
            return
        try:
            blob = base64.b64decode(data)
            # VULN 10: pickle on untrusted input = remote code execution.
            obj = pickle.loads(blob)
            result = html.escape(repr(obj))
        except Exception as exc:
            result = html.escape(f"{type(exc).__name__}: {exc}")
        self._send(200, page("import", f"<pre>{result}</pre>", self._who()))

    def page_admin(self):
        session = self.session()
        # VULN 04: the only check is a value the client sent in a cookie.
        if not session or session[1] != "admin":
            self._send(403, page("403", '<p class="bad">Solo admins.</p><p><a href="/login">login</a></p>', self._who()))
            return
        with db() as conn:
            users = conn.execute("SELECT id, username, password, role, email FROM users").fetchall()
            secrets = conn.execute("SELECT id, owner, name, value FROM secrets").fetchall()
        user_rows = "".join(
            f'<tr><td>{u["id"]}</td><td>{u["username"]}</td><td><code>{u["password"]}</code></td>'
            f'<td>{u["role"]}</td><td>{u["email"]}</td></tr>'
            for u in users
        )
        secret_rows = "".join(
            f'<tr><td>{s["owner"]}</td><td>{s["name"]}</td><td><code>{s["value"]}</code></td></tr>'
            for s in secrets
        )
        env_dump = "\n".join(f"{k}={v}" for k, v in sorted(os.environ.items()))
        # VULN 13: password hashes, secrets and the process env are rendered
        # for anyone who forges the cookie.
        body = f"""
<table border="1" cellpadding="6" cellspacing="0">
<tr><th>id</th><th>user</th><th>md5(password)</th><th>role</th><th>email</th></tr>{user_rows}
</table>
<h3>Secrets</h3>
<table border="1" cellpadding="6" cellspacing="0">
<tr><th>owner</th><th>name</th><th>value</th></tr>{secret_rows}
</table>
<h3>Entorno</h3>
<pre>SECRET_KEY={SECRET_KEY}
APP_DIR={HERE}
DB_PATH={DB_PATH}

{html.escape(env_dump)}</pre>"""
        self._send(200, page("Admin", body, self._who()))


def main():
    port = int(os.environ.get("PORT", "8099"))
    seed()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"vulndemo escuchando en http://127.0.0.1:{port}  (Ctrl+C para parar)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


if __name__ == "__main__":
    main()
