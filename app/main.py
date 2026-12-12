import os, re, json
<<<<<<< HEAD
import time
=======
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
from typing import Optional
from fastapi import FastAPI, Query, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from . import db, auth
<<<<<<< HEAD
import os, re, json, time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional
from fastapi import FastAPI, Query, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from . import db, auth
from .matcher import build_results, matches
from .live_search import live_search, search_store, clear_cache

ROOT = os.path.join(os.path.dirname(__file__), "..")
app = FastAPI(title="DronePriceHub")
db.init_db()
PLATFORMS = {"auto", "shopify", "woocommerce", "html", "custom_api"}

def page(name): return FileResponse(os.path.join(ROOT, "static", name))
@app.get("/")
def home(): return page("index.html")
@app.get("/login")
def login_page(): return page("auth.html")
@app.get("/signup")
def signup_page(): return page("auth.html")
@app.get("/admin")
def admin_page(): return page("admin.html")

# ---------- accounts ----------
class SignupIn(BaseModel):
    name: str = ""
    email: str
    password: str
class LoginIn(BaseModel):
    email: str
    password: str

def user_out(u): return {"id": u["id"], "name": u["name"], "email": u["email"], "is_admin": bool(u["is_admin"])}
def set_cookie(resp: Response, uid):
    # Render sets the RENDER environment variable and serves HTTPS, so the cookie is marked secure there
    resp.set_cookie("sid", auth.new_session(uid), httponly=True, samesite="lax",
                    secure=bool(os.environ.get("RENDER")), max_age=30 * 86400)

@app.post("/api/signup")
def signup(b: SignupIn, resp: Response):
    email = b.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): raise HTTPException(400, "Enter a valid email address")
    if len(b.password) < 8: raise HTTPException(400, "Password must be at least 8 characters")
    with db.connect() as c:
        if c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise HTTPException(400, "This email is already registered. Sign in instead.")
        admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
        if admin_email:                       # if ADMIN_EMAIL is set on Render, only that email becomes admin
            is_admin = email == admin_email
        else:                                 # otherwise the first account becomes admin
            is_admin = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"] == 0
        cur = c.execute("INSERT INTO users(email,name,pw_hash,is_admin,created) VALUES(?,?,?,?,strftime('%s','now'))",
                        (email, b.name.strip() or email.split("@")[0], auth.hash_pw(b.password), int(is_admin)))
        u = dict(c.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone())
    set_cookie(resp, u["id"])
    return {"user": user_out(u)}

@app.post("/api/login")
def login(b: LoginIn, resp: Response):
    with db.connect() as c:
        row = c.execute("SELECT * FROM users WHERE email=?", (b.email.strip().lower(),)).fetchone()
    if not row or not auth.check_pw(b.password, row["pw_hash"]):
        raise HTTPException(400, "Wrong email or password")
    set_cookie(resp, row["id"])
    return {"user": user_out(dict(row))}

@app.post("/api/logout")
def logout(request: Request, resp: Response):
    tok = request.cookies.get("sid")
    if tok:
        with db.connect() as c: c.execute("DELETE FROM sessions WHERE token=?", (tok,))
    resp.delete_cookie("sid")
    return {"ok": True}

@app.get("/api/me")
def me(request: Request):
    u = auth.current_user(request)
    return {"user": user_out(u) if u else None}

# ---------- search ----------
@app.get("/api/search")
def search(q: str = Query(..., min_length=2), sort: str = "price_asc", in_stock: bool = False, limit: int = 40):
    with db.connect() as c:
        stores = [dict(r) for r in c.execute("SELECT * FROM stores WHERE enabled=1")]
    rows, status = live_search(q, stores)            # all stores are searched live, at the same time
    now = time.time()
    for r in rows:
        r["stale"] = False
        r["last_checked"] = now
    # a store that failed or returned nothing: add its last saved prices (max 30 days old), marked as "saved"
    down = [n for n, st in status.items() if not st["ok"] or st["count"] == 0]
    if down:
        marks = ",".join("?" * len(down))
        with db.connect() as c:
            saved = [dict(r) for r in c.execute(
                f"SELECT * FROM listings WHERE store IN ({marks}) AND last_checked>?", (*down, now - 30 * 86400))]
        used = [dict(r, stale=True) for r in saved if matches(q, r["title"])]
        for r in used:
            status[r["store"]]["saved"] = status[r["store"]].get("saved", 0) + 1
        rows += used
    products = build_results(q, rows, limit, filter_rows=True, sort=sort, in_stock_only=in_stock)
    return {"query": q, "count": len(products), "products": products, "stores": status}

# ---------- saved searches ----------
class SavedIn(BaseModel):
    query: str
@app.get("/api/saved")
def saved_list(request: Request):
    u = auth.require_user(request)
    with db.connect() as c:
        return [r["query"] for r in c.execute("SELECT query FROM saved WHERE user_id=? ORDER BY id DESC", (u["id"],))]
@app.post("/api/saved")
def saved_add(b: SavedIn, request: Request):
    u = auth.require_user(request)
    with db.connect() as c:
        c.execute("INSERT OR IGNORE INTO saved(user_id,query) VALUES(?,?)", (u["id"], b.query.strip()[:80]))
    return {"ok": True}
@app.delete("/api/saved")
def saved_del(query: str, request: Request):
    u = auth.require_user(request)
    with db.connect() as c: c.execute("DELETE FROM saved WHERE user_id=? AND query=?", (u["id"], query))
    return {"ok": True}

# ---------- admin: stores + API keys ----------
class StoreIn(BaseModel):
    name: str
    base_url: str = ""
    platform: str = "auto"
    api_url: str = ""
    api_key: str = ""
    api_header: str = ""
    mapping: str = ""
    enabled: bool = True
    clear_key: bool = False

def store_out(r):
    r = dict(r); key = r.pop("api_key") or ""
    r["has_key"] = bool(key); r["key_hint"] = "••••" + key[-4:] if key else ""
    r["enabled"] = bool(r["enabled"])
    return r

def validate(b: StoreIn):
    if not b.name.strip(): raise HTTPException(400, "Store name is required")
    if b.platform not in PLATFORMS: raise HTTPException(400, "Unknown platform")
    if b.platform == "custom_api":
        if "{q}" not in b.api_url: raise HTTPException(400, "API URL must contain {q} where the search word goes")
    elif not b.base_url.startswith("http"): raise HTTPException(400, "Website URL must start with https://")
    if b.mapping.strip():
        try: json.loads(b.mapping)
        except Exception: raise HTTPException(400, "Field mapping is not valid JSON")

@app.get("/api/admin/stores")
def stores_list(request: Request):
    auth.require_admin(request)
    with db.connect() as c: return [store_out(r) for r in c.execute("SELECT * FROM stores ORDER BY id")]

@app.post("/api/admin/stores")
def stores_add(b: StoreIn, request: Request):
    auth.require_admin(request); validate(b)
    try:
        with db.connect() as c:
            c.execute("INSERT INTO stores(name,base_url,platform,api_url,api_key,api_header,mapping,enabled) VALUES(?,?,?,?,?,?,?,?)",
                      (b.name.strip(), b.base_url.strip(), b.platform, b.api_url.strip(), b.api_key.strip(), b.api_header.strip(), b.mapping.strip(), int(b.enabled)))
    except Exception:
        raise HTTPException(400, "A store with this name already exists")
    clear_cache(); return {"ok": True}

@app.put("/api/admin/stores/{sid}")
def stores_edit(sid: int, b: StoreIn, request: Request):
    auth.require_admin(request); validate(b)
    with db.connect() as c:
        old = c.execute("SELECT api_key FROM stores WHERE id=?", (sid,)).fetchone()
        if not old: raise HTTPException(404, "Store not found")
        key = "" if b.clear_key else (b.api_key.strip() or old["api_key"] or "")   # blank = keep existing key
        c.execute("UPDATE stores SET name=?,base_url=?,platform=?,api_url=?,api_key=?,api_header=?,mapping=?,enabled=? WHERE id=?",
                  (b.name.strip(), b.base_url.strip(), b.platform, b.api_url.strip(), key, b.api_header.strip(), b.mapping.strip(), int(b.enabled), sid))
    clear_cache(); return {"ok": True}

@app.delete("/api/admin/stores/{sid}")
def stores_del(sid: int, request: Request):
    auth.require_admin(request)
    with db.connect() as c: c.execute("DELETE FROM stores WHERE id=?", (sid,))
    clear_cache(); return {"ok": True}

@app.post("/api/admin/stores/{sid}/test")
def stores_test(sid: int, request: Request, q: str = "pocket"):
    auth.require_admin(request)
    with db.connect() as c: row = c.execute("SELECT * FROM stores WHERE id=?", (sid,)).fetchone()
    if not row: raise HTTPException(404, "Store not found")
    try:
        items = search_store(dict(row), q, use_cache=False)
        return {"ok": True, "count": len(items), "sample": [i["title"] for i in items[:3]]}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:200]}

@app.post("/api/admin/test-all")
def stores_test_all(request: Request, q: str = "battery"):
    """Tests every enabled store at once so you can see which ones work."""
    auth.require_admin(request)
    with db.connect() as c: rows = [dict(r) for r in c.execute("SELECT * FROM stores WHERE enabled=1")]
    def one(s):
        try:
            items = search_store(s, q, use_cache=False)
            return {"id": s["id"], "name": s["name"], "ok": True, "count": len(items), "sample": [i["title"] for i in items[:2]]}
        except Exception as e:
            return {"id": s["id"], "name": s["name"], "ok": False, "error": str(e)[:200]}
    with ThreadPoolExecutor(max_workers=max(1, min(len(rows), 20))) as ex:
        return list(ex.map(one, rows))

@app.get("/api/health")
def health(): return db.health()

app.mount("/static", StaticFiles(directory=os.path.join(ROOT, "static")), name="static")
=======
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
from .matcher import build_results, matches
from .live_search import live_search, search_store, clear_cache

ROOT = os.path.join(os.path.dirname(__file__), "..")
app = FastAPI(title="DronePriceHub")
db.init_db()
PLATFORMS = {"auto", "shopify", "woocommerce", "html", "custom_api"}

def page(name): return FileResponse(os.path.join(ROOT, "static", name))
@app.get("/")
def home(): return page("index.html")
@app.get("/login")
def login_page(): return page("auth.html")
@app.get("/signup")
def signup_page(): return page("auth.html")
@app.get("/admin")
def admin_page(): return page("admin.html")

# ---------- accounts ----------
class SignupIn(BaseModel):
    name: str = ""
    email: str
    password: str
class LoginIn(BaseModel):
    email: str
    password: str

def user_out(u): return {"id": u["id"], "name": u["name"], "email": u["email"], "is_admin": bool(u["is_admin"])}
def set_cookie(resp: Response, uid):
    resp.set_cookie("sid", auth.new_session(uid), httponly=True, samesite="lax", max_age=30 * 86400)

@app.post("/api/signup")
def signup(b: SignupIn, resp: Response):
    email = b.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): raise HTTPException(400, "Enter a valid email address")
    if len(b.password) < 8: raise HTTPException(400, "Password must be at least 8 characters")
    with db.connect() as c:
        if c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise HTTPException(400, "This email is already registered. Sign in instead.")
        first = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"] == 0   # first user becomes admin
        cur = c.execute("INSERT INTO users(email,name,pw_hash,is_admin,created) VALUES(?,?,?,?,strftime('%s','now'))",
                        (email, b.name.strip() or email.split("@")[0], auth.hash_pw(b.password), int(first)))
        u = dict(c.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone())
    set_cookie(resp, u["id"])
    return {"user": user_out(u)}

@app.post("/api/login")
def login(b: LoginIn, resp: Response):
    with db.connect() as c:
        row = c.execute("SELECT * FROM users WHERE email=?", (b.email.strip().lower(),)).fetchone()
    if not row or not auth.check_pw(b.password, row["pw_hash"]):
        raise HTTPException(400, "Wrong email or password")
    set_cookie(resp, row["id"])
    return {"user": user_out(dict(row))}

@app.post("/api/logout")
def logout(request: Request, resp: Response):
    tok = request.cookies.get("sid")
    if tok:
        with db.connect() as c: c.execute("DELETE FROM sessions WHERE token=?", (tok,))
    resp.delete_cookie("sid")
    return {"ok": True}

@app.get("/api/me")
def me(request: Request):
    u = auth.current_user(request)
    return {"user": user_out(u) if u else None}

# ---------- search ----------
@app.get("/api/search")
def search(q: str = Query(..., min_length=2), sort: str = "price_asc", in_stock: bool = False, limit: int = 40):
    with db.connect() as c:
        stores = [dict(r) for r in c.execute("SELECT * FROM stores WHERE enabled=1")]
    rows, status = live_search(q, stores)
    down = [n for n, st in status.items() if not st["ok"]]
    if down:   # a store is down: show its last saved prices
        with db.connect() as c:
            saved = [dict(r) for r in c.execute("SELECT * FROM listings")]
        rows += [r for r in saved if r["store"] in down and matches(q, r["title"])]
    products = build_results(q, rows, limit, filter_rows=False, sort=sort, in_stock_only=in_stock)
    return {"query": q, "count": len(products), "products": products, "stores": status}

# ---------- saved searches ----------
class SavedIn(BaseModel):
    query: str
@app.get("/api/saved")
def saved_list(request: Request):
    u = auth.require_user(request)
    with db.connect() as c:
        return [r["query"] for r in c.execute("SELECT query FROM saved WHERE user_id=? ORDER BY id DESC", (u["id"],))]
@app.post("/api/saved")
def saved_add(b: SavedIn, request: Request):
    u = auth.require_user(request)
    with db.connect() as c:
        c.execute("INSERT OR IGNORE INTO saved(user_id,query) VALUES(?,?)", (u["id"], b.query.strip()[:80]))
    return {"ok": True}
@app.delete("/api/saved")
def saved_del(query: str, request: Request):
    u = auth.require_user(request)
    with db.connect() as c: c.execute("DELETE FROM saved WHERE user_id=? AND query=?", (u["id"], query))
    return {"ok": True}

# ---------- admin: stores + API keys ----------
class StoreIn(BaseModel):
    name: str
    base_url: str = ""
    platform: str = "auto"
    api_url: str = ""
    api_key: str = ""
    api_header: str = ""
    mapping: str = ""
    enabled: bool = True
    clear_key: bool = False

def store_out(r):
    r = dict(r); key = r.pop("api_key") or ""
    r["has_key"] = bool(key); r["key_hint"] = "••••" + key[-4:] if key else ""
    r["enabled"] = bool(r["enabled"])
    return r

def validate(b: StoreIn):
    if not b.name.strip(): raise HTTPException(400, "Store name is required")
    if b.platform not in PLATFORMS: raise HTTPException(400, "Unknown platform")
    if b.platform == "custom_api":
        if "{q}" not in b.api_url: raise HTTPException(400, "API URL must contain {q} where the search word goes")
    elif not b.base_url.startswith("http"): raise HTTPException(400, "Website URL must start with https://")
    if b.mapping.strip():
        try: json.loads(b.mapping)
        except Exception: raise HTTPException(400, "Field mapping is not valid JSON")

@app.get("/api/admin/stores")
def stores_list(request: Request):
    auth.require_admin(request)
    with db.connect() as c: return [store_out(r) for r in c.execute("SELECT * FROM stores ORDER BY id")]

@app.post("/api/admin/stores")
def stores_add(b: StoreIn, request: Request):
    auth.require_admin(request); validate(b)
    try:
        with db.connect() as c:
            c.execute("INSERT INTO stores(name,base_url,platform,api_url,api_key,api_header,mapping,enabled) VALUES(?,?,?,?,?,?,?,?)",
                      (b.name.strip(), b.base_url.strip(), b.platform, b.api_url.strip(), b.api_key.strip(), b.api_header.strip(), b.mapping.strip(), int(b.enabled)))
    except Exception:
        raise HTTPException(400, "A store with this name already exists")
    clear_cache(); return {"ok": True}

@app.put("/api/admin/stores/{sid}")
def stores_edit(sid: int, b: StoreIn, request: Request):
    auth.require_admin(request); validate(b)
    with db.connect() as c:
        old = c.execute("SELECT api_key FROM stores WHERE id=?", (sid,)).fetchone()
        if not old: raise HTTPException(404, "Store not found")
        key = "" if b.clear_key else (b.api_key.strip() or old["api_key"] or "")   # blank = keep existing key
        c.execute("UPDATE stores SET name=?,base_url=?,platform=?,api_url=?,api_key=?,api_header=?,mapping=?,enabled=? WHERE id=?",
                  (b.name.strip(), b.base_url.strip(), b.platform, b.api_url.strip(), key, b.api_header.strip(), b.mapping.strip(), int(b.enabled), sid))
    clear_cache(); return {"ok": True}

@app.delete("/api/admin/stores/{sid}")
def stores_del(sid: int, request: Request):
    auth.require_admin(request)
    with db.connect() as c: c.execute("DELETE FROM stores WHERE id=?", (sid,))
    clear_cache(); return {"ok": True}

@app.post("/api/admin/stores/{sid}/test")
def stores_test(sid: int, request: Request, q: str = "pocket"):
    auth.require_admin(request)
    with db.connect() as c: row = c.execute("SELECT * FROM stores WHERE id=?", (sid,)).fetchone()
    if not row: raise HTTPException(404, "Store not found")
    try:
        items = search_store(dict(row), q, use_cache=False)
        return {"ok": True, "count": len(items), "sample": [i["title"] for i in items[:3]]}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:200]}

@app.get("/api/health")
def health(): return db.health()

app.mount("/static", StaticFiles(directory=os.path.join(ROOT, "static")), name="static")
