import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import auth, db
from .live_search import clear_cache, live_search, search_store
from .matcher import build_results, matches

ROOT = os.path.join(os.path.dirname(__file__), "..")
app = FastAPI(title="DronePriceHub")

db.init_db()

PLATFORMS = {"auto", "shopify", "woocommerce", "html", "custom_api"}


def page(name: str):
    return FileResponse(os.path.join(ROOT, "static", name))


@app.get("/")
def home():
    return page("index.html")


@app.get("/login")
def login_page():
    return page("auth.html")


@app.get("/signup")
def signup_page():
    return page("auth.html")


@app.get("/admin")
def admin_page():
    return page("admin.html")


# ---------------------------------------------------------------------
# Accounts and authentication
# ---------------------------------------------------------------------

class SignupIn(BaseModel):
    name: str = ""
    email: str
    password: str


class LoginIn(BaseModel):
    email: str
    password: str


def user_out(user):
    return {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "is_admin": bool(user["is_admin"]),
    }


def set_cookie(response: Response, user_id: int):
    response.set_cookie(
        "sid",
        auth.new_session(user_id),
        httponly=True,
        samesite="lax",
        secure=bool(os.environ.get("RENDER")),
        max_age=30 * 86400,
    )


@app.post("/api/signup")
def signup(body: SignupIn, response: Response):
    email = body.email.strip().lower()

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "Enter a valid email address")

    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")

    with db.connect() as connection:
        existing = connection.execute(
            "SELECT 1 FROM users WHERE email=?",
            (email,)
        ).fetchone()

        if existing:
            raise HTTPException(
                400,
                "This email is already registered. Sign in instead."
            )

        admin_email = os.environ.get(
            "ADMIN_EMAIL", ""
        ).strip().lower()

        if admin_email:
            is_admin = email == admin_email
        else:
            is_admin = (
                connection.execute(
                    "SELECT COUNT(*) n FROM users"
                ).fetchone()["n"] == 0
            )

        cursor = connection.execute(
            """INSERT INTO users
               (email, name, pw_hash, is_admin, created)
               VALUES(?,?,?,?,strftime('%s','now'))""",
            (
                email,
                body.name.strip() or email.split("@")[0],
                auth.hash_pw(body.password),
                int(is_admin),
            ),
        )

        user = dict(
            connection.execute(
                "SELECT * FROM users WHERE id=?",
                (cursor.lastrowid,)
            ).fetchone()
        )

    set_cookie(response, user["id"])

    return {"user": user_out(user)}


@app.post("/api/login")
def login(body: LoginIn, response: Response):
    email = body.email.strip().lower()

    with db.connect() as connection:
        row = connection.execute(
            "SELECT * FROM users WHERE email=?",
            (email,)
        ).fetchone()

    if not row or not auth.check_pw(
        body.password,
        row["pw_hash"]
    ):
        raise HTTPException(400, "Wrong email or password")

    set_cookie(response, row["id"])

    return {"user": user_out(dict(row))}


@app.post("/api/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get("sid")

    if token:
        with db.connect() as connection:
            connection.execute(
                "DELETE FROM sessions WHERE token=?",
                (token,)
            )

    response.delete_cookie("sid")

    return {"ok": True}


@app.get("/api/me")
def me(request: Request):
    user = auth.current_user(request)

    return {
        "user": user_out(user) if user else None
    }


# ---------------------------------------------------------------------
# Product search
# ---------------------------------------------------------------------

@app.get("/api/search")
def search(
    q: str = Query(..., min_length=2),
    sort: str = "price_asc",
    in_stock: bool = False,
    limit: int = Query(40, ge=1, le=100),
):
    with db.connect() as connection:
        stores = [
            dict(row)
            for row in connection.execute(
                "SELECT * FROM stores WHERE enabled=1"
            )
        ]

    rows, status = live_search(q, stores)
    now = time.time()

    for row in rows:
        row["stale"] = False
        row["last_checked"] = now

    unavailable_stores = [
        name
        for name, store_status in status.items()
        if not store_status.get("ok")
        or store_status.get("count", 0) == 0
    ]

    if unavailable_stores:
        placeholders = ",".join(
            "?" for _ in unavailable_stores
        )

        with db.connect() as connection:
            saved_rows = [
                dict(row)
                for row in connection.execute(
                    f"""SELECT * FROM listings
                        WHERE store IN ({placeholders})
                        AND last_checked>?""",
                    (*unavailable_stores, now - 30 * 86400),
                )
            ]

        saved_matches = [
            dict(row, stale=True)
            for row in saved_rows
            if matches(q, row["title"])
        ]

        for row in saved_matches:
            store_name = row["store"]

            if store_name in status:
                status[store_name]["saved"] = (
                    status[store_name].get("saved", 0) + 1
                )

        rows.extend(saved_matches)

    products = build_results(
        q,
        rows,
        limit,
        filter_rows=True,
        sort=sort,
        in_stock_only=in_stock,
    )

    return {
        "query": q,
        "count": len(products),
        "products": products,
        "stores": status,
    }


# ---------------------------------------------------------------------
# Saved searches
# ---------------------------------------------------------------------

class SavedIn(BaseModel):
    query: str


@app.get("/api/saved")
def saved_list(request: Request):
    user = auth.require_user(request)

    with db.connect() as connection:
        rows = connection.execute(
            "SELECT query FROM saved WHERE user_id=? ORDER BY id DESC",
            (user["id"],)
        )

        return [row["query"] for row in rows]


@app.post("/api/saved")
def saved_add(body: SavedIn, request: Request):
    user = auth.require_user(request)
    query = body.query.strip()[:80]

    if not query:
        raise HTTPException(400, "Search query cannot be empty")

    with db.connect() as connection:
        connection.execute(
            "INSERT OR IGNORE INTO saved(user_id, query) VALUES(?,?)",
            (user["id"], query)
        )

    return {"ok": True}


@app.delete("/api/saved")
def saved_del(query: str, request: Request):
    user = auth.require_user(request)

    with db.connect() as connection:
        connection.execute(
            "DELETE FROM saved WHERE user_id=? AND query=?",
            (user["id"], query)
        )

    return {"ok": True}


# ---------------------------------------------------------------------
# Admin: store management and API keys
# ---------------------------------------------------------------------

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


def store_out(row):
    result = dict(row)
    key = result.pop("api_key", "") or ""

    result["has_key"] = bool(key)
    result["key_hint"] = "••••" + key[-4:] if key else ""
    result["enabled"] = bool(result["enabled"])

    return result


def validate_store(body: StoreIn):
    if not body.name.strip():
        raise HTTPException(400, "Store name is required")

    if body.platform not in PLATFORMS:
        raise HTTPException(400, "Unknown platform")

    if body.platform == "custom_api":
        if "{q}" not in body.api_url:
            raise HTTPException(
                400,
                "API URL must contain {q} where the search word goes"
            )
    elif not body.base_url.strip().startswith(
        ("http://", "https://")
    ):
        raise HTTPException(
            400,
            "Website URL must start with http:// or https://"
        )

    if body.mapping.strip():
        try:
            parsed_mapping = json.loads(body.mapping)

            if not isinstance(parsed_mapping, dict):
                raise ValueError("Mapping must be a JSON object")

        except (json.JSONDecodeError, ValueError):
            raise HTTPException(
                400,
                "Field mapping must be a valid JSON object"
            )


@app.get("/api/admin/stores")
def stores_list(request: Request):
    auth.require_admin(request)

    with db.connect() as connection:
        rows = connection.execute(
            "SELECT * FROM stores ORDER BY id"
        )

        return [store_out(row) for row in rows]


@app.post("/api/admin/stores")
def stores_add(body: StoreIn, request: Request):
    auth.require_admin(request)
    validate_store(body)

    try:
        with db.connect() as connection:
            connection.execute(
                """INSERT INTO stores
                   (name, base_url, platform, api_url, api_key,
                    api_header, mapping, enabled)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (
                    body.name.strip(),
                    body.base_url.strip(),
                    body.platform,
                    body.api_url.strip(),
                    body.api_key.strip(),
                    body.api_header.strip(),
                    body.mapping.strip(),
                    int(body.enabled),
                ),
            )

    except Exception as exc:
        if "unique" in str(exc).lower():
            raise HTTPException(
                400,
                "A store with this name already exists"
            )
        raise

    clear_cache()

    return {"ok": True}


@app.put("/api/admin/stores/{sid}")
def stores_edit(
    sid: int,
    body: StoreIn,
    request: Request
):
    auth.require_admin(request)
    validate_store(body)

    with db.connect() as connection:
        old = connection.execute(
            "SELECT api_key FROM stores WHERE id=?",
            (sid,)
        ).fetchone()

        if not old:
            raise HTTPException(404, "Store not found")

        key = (
            ""
            if body.clear_key
            else (body.api_key.strip() or old["api_key"] or "")
        )

        connection.execute(
            """UPDATE stores
               SET name=?, base_url=?, platform=?, api_url=?,
                   api_key=?, api_header=?, mapping=?, enabled=?
               WHERE id=?""",
            (
                body.name.strip(),
                body.base_url.strip(),
                body.platform,
                body.api_url.strip(),
                key,
                body.api_header.strip(),
                body.mapping.strip(),
                int(body.enabled),
                sid,
            ),
        )

    clear_cache()

    return {"ok": True}


@app.delete("/api/admin/stores/{sid}")
def stores_del(sid: int, request: Request):
    auth.require_admin(request)

    with db.connect() as connection:
        result = connection.execute(
            "DELETE FROM stores WHERE id=?",
            (sid,)
        )

        if result.rowcount == 0:
            raise HTTPException(404, "Store not found")

    clear_cache()

    return {"ok": True}


@app.post("/api/admin/stores/{sid}/test")
def stores_test(
    sid: int,
    request: Request,
    q: str = "pocket"
):
    auth.require_admin(request)

    with db.connect() as connection:
        row = connection.execute(
            "SELECT * FROM stores WHERE id=?",
            (sid,)
        ).fetchone()

    if not row:
        raise HTTPException(404, "Store not found")

    try:
        items = search_store(
            dict(row),
            q,
            use_cache=False
        )

        return {
            "ok": True,
            "count": len(items),
            "sample": [
                item["title"]
                for item in items[:3]
            ],
        }

    except Exception as exc:
        return {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}"[:200]
        }


@app.post("/api/admin/test-all")
def stores_test_all(
    request: Request,
    q: str = "battery"
):
    """Test every enabled store concurrently."""

    auth.require_admin(request)

    with db.connect() as connection:
        stores = [
            dict(row)
            for row in connection.execute(
                "SELECT * FROM stores WHERE enabled=1"
            )
        ]

    def test_one(store):
        try:
            items = search_store(
                store,
                q,
                use_cache=False
            )

            return {
                "id": store["id"],
                "name": store["name"],
                "ok": True,
                "count": len(items),
                "sample": [
                    item["title"]
                    for item in items[:2]
                ],
            }

        except Exception as exc:
            return {
                "id": store["id"],
                "name": store["name"],
                "ok": False,
                "error": str(exc)[:200],
            }

    with ThreadPoolExecutor(
        max_workers=max(1, min(len(stores), 20))
    ) as executor:
        return list(executor.map(test_one, stores))


# ---------------------------------------------------------------------
# Health check and static files
# ---------------------------------------------------------------------

@app.get("/api/health")
def health():
    return db.health()


app.mount(
    "/static",
    StaticFiles(
        directory=os.path.join(ROOT, "static")
    ),
    name="static"
)