#!/usr/bin/env python3
"""Pothole-only civic reporting demo. Standard-library Python + SQLite."""
from __future__ import annotations

import hashlib
import html
import http.cookies
import json
import os
import re
import secrets
import sqlite3
import uuid
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("POTHOLE_DB", ROOT / "data" / "potholes.db"))
UPLOAD_DIR = Path(os.environ.get("POTHOLE_UPLOADS", ROOT / "uploads"))
PORT = int(os.environ.get("PORT", "8000"))
MAX_UPLOAD = 5 * 1024 * 1024
ALLOWED_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
STATUSES = ("Pending", "In Progress", "Resolved")


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def pw_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 240_000)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        salt_hex, digest_hex = encoded.split(":", 1)
        return secrets.compare_digest(pw_hash(password, bytes.fromhex(salt_hex)), f"{salt_hex}:{digest_hex}")
    except (ValueError, TypeError):
        return False


def initialize():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with db() as conn:
        conn.executescript((ROOT / "schema.sql").read_text())
        if not conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            conn.execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                         ("Demo Citizen", "citizen@demo.local", pw_hash("Citizen123!"), "citizen"))
            conn.execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                         ("Demo Officer", "admin@demo.local", pw_hash(os.environ.get("ADMIN_PASSWORD", "Rw-hcD2rw14TrSc")), "admin"))
            user_id = conn.execute("SELECT id FROM users WHERE email=?", ("citizen@demo.local",)).fetchone()[0]
            samples = [
                ("Pothole near the school gate", "A deep pothole is forming where children cross the road.", "12th Main Road, Green Park", 12.9716, 77.5946, "Pending"),
                ("Road surface damaged after rain", "A wide pothole is collecting water and is hard to see at night.", "Market Street, Ward 4", 12.9751, 77.6012, "In Progress"),
                ("Pothole at bus stop", "Several vehicles have swerved around this damaged patch.", "Lake Road bus stop", 12.9683, 77.5881, "Resolved"),
            ]
            for idx, row in enumerate(samples, 1):
                conn.execute("INSERT INTO reports(tracking_code,user_id,title,description,location,latitude,longitude,status) VALUES(?,?,?,?,?,?,?,?)",
                             (f"PTH-DEMO{idx:03d}", user_id, *row))


def e(value):
    return html.escape(str(value or ""), quote=True)


def page(title, body, user=None):
    nav = (f'<a href="/report">Report a pothole</a> · <a href="/my-reports">My reports</a> · '
           f'<a href="/admin">Officer dashboard</a> · <a href="/logout">Sign out ({e(user["name"])})</a>'
           if user else '<a href="/login">Sign in</a> · <a href="/register">Create account</a>')
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} · RoadWatch</title></head>
<body><header><p><strong>ROADWATCH</strong> · COMMUNITY POTHOLE REPORTING</p><nav>{nav}</nav><hr></header><main><p><small>ONE ISSUE TYPE: POTHOLES</small></p><h1>{e(title)}</h1>{body}</main><footer><hr><p>Community demo · Reports are visible to the reporting citizen and authorized officers.</p></footer></body></html>'''


def report_rows(rows, admin=False):
    if not rows:
        return "<p>No reports match this view yet.</p>"
    rendered = []
    for r in rows:
        photo = f'<p><a href="/uploads/{e(r["image_name"])}">View attached photo</a></p>' if r["image_name"] else ""
        coords = ""
        if r["latitude"] is not None and r["longitude"] is not None:
            coords = f'<p>Coordinates: {e(r["latitude"])}, {e(r["longitude"])}</p>'
        controls = ""
        if admin:
            options = "".join(f'<option value="{s}"{" selected" if r["status"] == s else ""}>{s}</option>' for s in STATUSES)
            controls = f'''<form method="post" action="/admin/update"><input type="hidden" name="id" value="{r["id"]}"><label>Update status <select name="status">{options}</select></label> <button>Save status</button></form>'''
        rendered.append(f'''<article><hr><h2>{e(r["title"])}</h2><p><strong>{e(r["tracking_code"])}</strong> · <strong>{e(r["status"])}</strong> · {e(r["created_at"])}</p>
<p>{e(r["description"])}</p><p>Location: {e(r["location"])}</p>{coords}{photo}{f'<p>Reported by {e(r["name"])}</p>' if admin else ''}{controls}</article>''')
    return "".join(rendered)


class App(BaseHTTPRequestHandler):
    server_version = "RoadWatchDemo/1.0"

    def send_html(self, content, status=200, headers=None):
        data = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, path, headers=None):
        self.send_response(303)
        self.send_header("Location", path)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def fields(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(min(length, MAX_UPLOAD + 100_000))
        ctype = self.headers.get("Content-Type", "")
        if ctype.startswith("multipart/form-data"):
            message = BytesParser(policy=default).parsebytes(
                b"Content-Type: " + ctype.encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + raw)
            result = {}
            for part in message.iter_parts():
                name = part.get_param("name", header="content-disposition")
                if not name:
                    continue
                payload = part.get_payload(decode=True) or b""
                result[name] = {"value": payload.decode("utf-8", "replace"),
                                "filename": part.get_filename(), "type": part.get_content_type(), "bytes": payload}
            return result
        return {k: {"value": v[0]} for k, v in parse_qs(raw.decode(), keep_blank_values=True).items()}

    def current_user(self):
        cookie = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
        token = cookie.get("rw_session")
        if not token:
            return None
        with db() as conn:
            return conn.execute("SELECT users.* FROM sessions JOIN users ON users.id=sessions.user_id WHERE sessions.token=?",
                                (token.value,)).fetchone()

    def require_user(self, admin=False):
        user = self.current_user()
        if not user:
            self.redirect("/login")
            return None
        if admin and user["role"] != "admin":
            self.send_html(page("Officer access required", '<p>This page is for authorized demo officers.</p><p><a href="/">Return home</a></p>', user), 403)
            return None
        return user

    def do_GET(self):
        path = urlparse(self.path).path
        user = self.current_user()
        if path == "/":
            with db() as conn:
                totals = conn.execute("SELECT COUNT(*) total, SUM(status='Resolved') resolved FROM reports").fetchone()
            body = f'''<p>Spot a pothole? Send a location and photo to the community queue, then follow every status change.</p><p><strong>{totals['total'] or 0}</strong> reports logged · <strong>{totals['resolved'] or 0}</strong> resolved</p>
<p><a href="{'/report' if user else '/login'}">Start a pothole report</a></p><h2>How it works</h2><ol><li>Describe the pothole and where it is.</li><li>Attach an optional photo and map coordinates.</li><li>Track it while an officer reviews and updates its status.</li></ol><p>For emergencies or immediate danger, contact local emergency services.</p>'''
            self.send_html(page("Safer streets start with one report", body, user)); return
        if path == "/login":
            self.send_html(page("Sign in", '<form method="post" action="/login"><p><label>Email<br><input name="email" type="email" required></label></p><p><label>Password<br><input name="password" type="password" required></label></p><button>Sign in</button></form><p>Demo citizen: citizen@demo.local / Citizen123!</p>')); return
        if path == "/register":
            self.send_html(page("Create a citizen account", '<form method="post" action="/register"><p><label>Name<br><input name="name" maxlength="80" required></label></p><p><label>Email<br><input name="email" type="email" maxlength="160" required></label></p><p><label>Password (8+ characters)<br><input name="password" type="password" minlength="8" required></label></p><button>Create account</button></form>')); return
        if path == "/report":
            if not (user := self.require_user()): return
            body = '''<p>Reports are limited to potholes. Please give a useful landmark or street address.</p><form method="post" action="/report" enctype="multipart/form-data"><p><label>Short title<br><input name="title" maxlength="100" required placeholder="e.g. Deep pothole near the library"></label></p><p><label>What did you see?<br><textarea name="description" rows="5" cols="50" maxlength="2000" required></textarea></label></p><p><label>Street / landmark / ward<br><input name="location" maxlength="200" required></label></p><fieldset><legend>Optional map coordinates</legend><label>Latitude <input name="latitude" type="number" step="any" min="-90" max="90"></label> <label>Longitude <input name="longitude" type="number" step="any" min="-180" max="180"></label><p><button type="button" id="gps">Use my current location</button> <span id="gpsmsg" role="status">Or type the coordinates.</span></p></fieldset><script>
(function(){
var b=document.getElementById("gps"),m=document.getElementById("gpsmsg");
b.onclick=function(){
if(!navigator.geolocation){m.textContent="Location is not available here. Type the coordinates.";return;}
m.textContent="Finding your location...";b.disabled=true;
navigator.geolocation.getCurrentPosition(function(p){
b.form.latitude.value=p.coords.latitude.toFixed(6);
b.form.longitude.value=p.coords.longitude.toFixed(6);
m.textContent="Location added, accurate to about "+Math.round(p.coords.accuracy)+" m.";b.disabled=false;
},function(){
m.textContent="Could not get your location. Allow location access or type the coordinates.";b.disabled=false;
},{enableHighAccuracy:true,timeout:15000});
};
})();
</script><p><label>Photo (JPEG, PNG, or WebP; up to 5 MB)<br><input name="photo" type="file" accept="image/jpeg,image/png,image/webp"></label></p><button>Submit pothole report</button></form>'''
            self.send_html(page("Report a pothole", body, user)); return
        if path == "/my-reports":
            if not (user := self.require_user()): return
            with db() as conn: rows = conn.execute("SELECT * FROM reports WHERE user_id=? ORDER BY created_at DESC,id DESC", (user["id"],)).fetchall()
            self.send_html(page("Your pothole reports", '<p><a href="/report">+ Submit a report</a></p>'+report_rows(rows), user)); return
        if path == "/admin":
            if not (user := self.require_user(admin=True)): return
            query = parse_qs(urlparse(self.path).query)
            status = query.get("status", [""])[0]
            with db() as conn:
                total = conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
                rows = conn.execute("SELECT reports.*,users.name FROM reports JOIN users ON users.id=reports.user_id" + (" WHERE status=?" if status in STATUSES else "") + " ORDER BY created_at DESC,id DESC", (status,) if status in STATUSES else ()).fetchall()
                counts = {s: conn.execute("SELECT COUNT(*) FROM reports WHERE status=?", (s,)).fetchone()[0] for s in STATUSES}
            filters = " · ".join(f'<a href="/admin?status={s}">{s} ({counts[s]})</a>' for s in STATUSES)
            self.send_html(page("Officer dashboard", f'<p>{total} total reports · {filters} · <a href="/admin">Show all</a></p>'+report_rows(rows, True), user)); return
        if path.startswith("/uploads/"):
            name = Path(path.removeprefix("/uploads/")).name
            if not re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp)", name): self.send_error(404); return
            file = UPLOAD_DIR / name
            if not file.is_file(): self.send_error(404); return
            data = file.read_bytes()
            self.send_response(200); self.send_header("Content-Type", {"jpg":"image/jpeg","png":"image/png","webp":"image/webp"}[file.suffix[1:]])
            self.send_header("Content-Length", str(len(data))); self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(data); return
        if path == "/logout":
            cookie = http.cookies.SimpleCookie(self.headers.get("Cookie", "")); token = cookie.get("rw_session")
            if token:
                with db() as conn: conn.execute("DELETE FROM sessions WHERE token=?", (token.value,))
            self.redirect("/", {"Set-Cookie": "rw_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"}); return
        self.send_error(404)

    def do_POST(self):
        path = urlparse(self.path).path
        fields = self.fields()
        value = lambda key: (fields.get(key) or {}).get("value", "").strip()
        if path == "/register":
            name, email, password = value("name"), value("email").lower(), value("password")
            if not name or len(name)>80 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email)>160 or len(password)<8:
                self.send_html(page("Check your details", '<p>Enter a name, valid email, and password of at least 8 characters.</p><p><a href="/register">Try again</a></p>'), 400); return
            try:
                with db() as conn: conn.execute("INSERT INTO users(name,email,password_hash) VALUES(?,?,?)", (name,email,pw_hash(password)))
            except sqlite3.IntegrityError:
                self.send_html(page("Email already registered", '<p><a href="/login">Sign in instead</a></p>'), 409); return
            self.redirect("/login"); return
        if path == "/login":
            with db() as conn: user = conn.execute("SELECT * FROM users WHERE email=? COLLATE NOCASE", (value("email"),)).fetchone()
            if not user or not verify_password(value("password"), user["password_hash"]):
                self.send_html(page("Sign in failed", '<p>Email or password was not recognized.</p><p><a href="/login">Try again</a></p>'), 401); return
            token = secrets.token_urlsafe(32)
            with db() as conn: conn.execute("INSERT INTO sessions(token,user_id) VALUES(?,?)", (token,user["id"]))
            self.redirect("/admin" if user["role"] == "admin" else "/my-reports", {"Set-Cookie": f"rw_session={token}; Path=/; HttpOnly; SameSite=Lax"}); return
        if path == "/report":
            if not (user := self.require_user()): return
            title, description, location = value("title"), value("description"), value("location")
            if not title or len(title)>100 or not description or len(description)>2000 or not location or len(location)>200:
                self.send_html(page("Check your report", '<p>Fill in each required field within its length limit.</p><p><a href="/report">Try again</a></p>', user),400); return
            lat, lon = value("latitude"), value("longitude")
            try:
                lat = float(lat) if lat else None; lon = float(lon) if lon else None
                if (lat is not None and not -90 <= lat <= 90) or (lon is not None and not -180 <= lon <= 180) or ((lat is None) != (lon is None)): raise ValueError()
            except ValueError:
                self.send_html(page("Check map coordinates", '<p>Provide both valid coordinates or leave both blank.</p><p><a href="/report">Try again</a></p>', user),400); return
            photo = fields.get("photo", {}); image_name = None
            if photo.get("filename") and photo.get("bytes"):
                payload, mime = photo["bytes"], photo["type"]
                if len(payload)>MAX_UPLOAD or mime not in ALLOWED_TYPES:
                    self.send_html(page("Photo not accepted", '<p>Choose a JPEG, PNG, or WebP image under 5 MB.</p><p><a href="/report">Try again</a></p>', user),400); return
                image_name = uuid.uuid4().hex + ALLOWED_TYPES[mime]
                (UPLOAD_DIR / image_name).write_bytes(payload)
            tracking = "PTH-" + secrets.token_hex(4).upper()
            with db() as conn:
                conn.execute("INSERT INTO reports(tracking_code,user_id,title,description,location,latitude,longitude,image_name) VALUES(?,?,?,?,?,?,?,?)",
                             (tracking,user["id"],title,description,location,lat,lon,image_name))
            self.redirect("/my-reports"); return
        if path == "/admin/update":
            if not (user := self.require_user(admin=True)): return
            try: report_id = int(value("id"))
            except ValueError: self.send_error(400); return
            status = value("status")
            if status not in STATUSES: self.send_error(400); return
            with db() as conn: conn.execute("UPDATE reports SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (status,report_id))
            self.redirect("/admin"); return
        self.send_error(404)

    def log_message(self, format, *args):
        print(f"{self.log_date_time_string()} {self.address_string()} {format % args}")


if __name__ == "__main__":
    initialize()
    print(f"RoadWatch demo running at http://localhost:{PORT}")
    print("Demo accounts: citizen@demo.local / Citizen123!")
    try:
        HTTPServer((os.environ.get("HOST", "0.0.0.0"), PORT), App).serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
