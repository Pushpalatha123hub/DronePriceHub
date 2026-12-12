"""Database layer. SQLite = a single file (data/droneprice.db), no server needed.
To move to PostgreSQL later, replace connect() with psycopg and keep the same SQL."""
import os, json, sqlite3, time

DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "..", "data", "droneprice.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  store TEXT NOT NULL,
  title TEXT NOT NULL,
  url TEXT NOT NULL UNIQUE,
  image TEXT,
  price REAL,
  in_stock INTEGER NOT NULL DEFAULT 0,
  is_demo INTEGER NOT NULL DEFAULT 0,
  last_checked REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS price_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id INTEGER NOT NULL REFERENCES listings(id),
  price REAL, in_stock INTEGER, checked_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_listings_title ON listings(title);
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL, name TEXT,
  pw_hash TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0, created REAL
);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS stores (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, base_url TEXT,
  platform TEXT NOT NULL DEFAULT 'auto', api_url TEXT, api_key TEXT, api_header TEXT,
  mapping TEXT, enabled INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS saved (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, query TEXT NOT NULL, UNIQUE(user_id, query)
);
"""

def connect():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with connect() as c:
        c.executescript(SCHEMA)
<<<<<<< HEAD
        # On every start, sync stores.json into the database:
        # new stores are added, and URLs of existing stores are updated.
        path = os.path.join(os.path.dirname(__file__), "..", "stores.json")
        try:
            with open(path, encoding="utf-8") as f:
                stores = json.load(f)["stores"]
            for st in stores:
                plat = st.get("platform", "auto")
                c.execute("INSERT OR IGNORE INTO stores(name,base_url,platform,enabled) VALUES(?,?,?,?)",
                          (st["name"], st["base_url"], plat, int(st.get("enabled", True))))
                c.execute("UPDATE stores SET base_url=?, platform=? WHERE name=? AND platform!='custom_api'",
                          (st["base_url"], plat, st["name"]))
                if "enabled" in st:
                    c.execute("UPDATE stores SET enabled=? WHERE name=?", (int(st["enabled"]), st["name"]))
        except Exception as e:
            print("stores.json sync failed:", e)
=======
        if c.execute("SELECT COUNT(*) n FROM stores").fetchone()["n"] == 0:   # first run: load stores.json
            path = os.path.join(os.path.dirname(__file__), "..", "stores.json")
            try:
                for st in json.load(open(path))["stores"]:
                    c.execute("INSERT OR IGNORE INTO stores(name,base_url,platform) VALUES(?,?,?)",
                              (st["name"], st["base_url"], st.get("platform", "auto")))
            except Exception:
                pass
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552

def upsert_listing(c, store, title, url, price, in_stock, image=None, is_demo=0):
    now = time.time()
    c.execute("""INSERT INTO listings(store,title,url,image,price,in_stock,is_demo,last_checked)
                 VALUES(?,?,?,?,?,?,?,?)
                 ON CONFLICT(url) DO UPDATE SET title=excluded.title, image=excluded.image,
                 price=excluded.price, in_stock=excluded.in_stock, last_checked=excluded.last_checked""",
              (store, title, url, image, price, int(bool(in_stock)), is_demo, now))
    lid = c.execute("SELECT id FROM listings WHERE url=?", (url,)).fetchone()["id"]
    c.execute("INSERT INTO price_history(listing_id,price,in_stock,checked_at) VALUES(?,?,?,?)",
              (lid, price, int(bool(in_stock)), now))

def health():
    """Used by /api/health to prove the DB connection works."""
    try:
        with connect() as c:
            n = c.execute("SELECT COUNT(*) n FROM listings").fetchone()["n"]
            s = c.execute("SELECT COUNT(DISTINCT store) n FROM listings").fetchone()["n"]
        return {"connected": True, "engine": "sqlite", "path": os.path.abspath(DB_PATH), "listings": n, "stores": s}
    except Exception as e:
<<<<<<< HEAD
        return {"connected": False, "error": str(e)}
=======
        return {"connected": False, "error": str(e)}
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
