import hashlib, hmac, secrets, time
from fastapi import Request, HTTPException
from . import db

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex()

def check_pw(pw, stored):
    salt, h = stored.split("$")
    return hmac.compare_digest(hash_pw(pw, salt).split("$")[1], h)

def new_session(user_id):
    tok = secrets.token_urlsafe(32)
    with db.connect() as c:
        c.execute("INSERT INTO sessions(token,user_id,created) VALUES(?,?,?)", (tok, user_id, time.time()))
    return tok

def current_user(request: Request):
    tok = request.cookies.get("sid")
    if not tok: return None
    with db.connect() as c:
        row = c.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.created>?",
                        (tok, time.time() - 30 * 86400)).fetchone()
    return dict(row) if row else None

def require_user(request: Request):
    u = current_user(request)
    if not u: raise HTTPException(401, "Please sign in")
    return u

def require_admin(request: Request):
    u = require_user(request)
    if not u["is_admin"]: raise HTTPException(403, "Admin only")
    return u
