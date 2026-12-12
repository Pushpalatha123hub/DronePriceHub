
"""
Database layer for DronePriceHub.

SQLite stores data in a local file:
data/droneprice.db

No separate database server is required.
"""

import os
import json
import sqlite3
import time


# --------------------------------------------------
# DATABASE PATH
# --------------------------------------------------

DB_PATH = os.environ.get(
    "DB_PATH",
    os.path.join(
        os.path.dirname(__file__),
        "..",
        "data",
        "droneprice.db"
    )
)


# --------------------------------------------------
# DATABASE TABLES
# --------------------------------------------------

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
    price REAL,
    in_stock INTEGER,
    checked_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_listings_title
ON listings(title);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    name TEXT,
    pw_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created REAL
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS stores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    base_url TEXT,
    platform TEXT NOT NULL DEFAULT 'auto',
    api_url TEXT,
    api_key TEXT,
    api_header TEXT,
    mapping TEXT,
    enabled INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS saved (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    query TEXT NOT NULL,
    UNIQUE(user_id, query)
);
"""


# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------

def connect():
    """Create and return a SQLite database connection."""

    db_directory = os.path.dirname(
        os.path.abspath(DB_PATH)
    )

    os.makedirs(db_directory, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    return conn


# --------------------------------------------------
# INITIALIZE DATABASE
# --------------------------------------------------

def init_db():
    """
    Create database tables and synchronize stores.json.

    Existing custom API store configurations are preserved.
    """

    with connect() as c:

        # Create tables.
        c.executescript(SCHEMA)

        # Find stores.json.
        stores_path = os.path.abspath(
            os.path.join(
                os.path.dirname(__file__),
                "..",
                "stores.json"
            )
        )

        try:
            with open(
                stores_path,
                "r",
                encoding="utf-8"
            ) as file:

                store_data = json.load(file)

            stores = store_data.get("stores", [])

            for store in stores:

                name = store.get("name")
                base_url = store.get("base_url")

                if not name or not base_url:
                    continue

                platform = store.get(
                    "platform",
                    "auto"
                )

                enabled = int(
                    bool(store.get("enabled", True))
                )

                # Add new stores.
                c.execute(
                    """
                    INSERT OR IGNORE INTO stores
                    (name, base_url, platform, enabled)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        name,
                        base_url,
                        platform,
                        enabled
                    )
                )

                # Update existing non-custom API stores.
                c.execute(
                    """
                    UPDATE stores
                    SET base_url = ?,
                        platform = ?
                    WHERE name = ?
                    AND platform != 'custom_api'
                    """,
                    (
                        base_url,
                        platform,
                        name
                    )
                )

                # Synchronize enabled status.
                if "enabled" in store:
                    c.execute(
                        """
                        UPDATE stores
                        SET enabled = ?
                        WHERE name = ?
                        """,
                        (
                            enabled,
                            name
                        )
                    )

            print(
                f"Database initialized. "
                f"{len(stores)} stores synchronized."
            )

        except FileNotFoundError:
            print(
                "Warning: stores.json not found. "
                "Database tables were created."
            )

        except json.JSONDecodeError as e:
            print(
                "Invalid stores.json format:",
                e
            )

        except Exception as e:
            print(
                "stores.json synchronization failed:",
                e
            )


# --------------------------------------------------
# INSERT OR UPDATE PRODUCT
# --------------------------------------------------

def upsert_listing(
    c,
    store,
    title,
    url,
    price,
    in_stock,
    image=None,
    is_demo=0
):
    """Insert a product or update an existing product."""

    now = time.time()

    c.execute(
        """
        INSERT INTO listings (
            store,
            title,
            url,
            image,
            price,
            in_stock,
            is_demo,
            last_checked
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)

        ON CONFLICT(url) DO UPDATE SET
            store = excluded.store,
            title = excluded.title,
            image = excluded.image,
            price = excluded.price,
            in_stock = excluded.in_stock,
            is_demo = excluded.is_demo,
            last_checked = excluded.last_checked
        """,
        (
            store,
            title,
            url,
            image,
            price,
            int(bool(in_stock)),
            int(bool(is_demo)),
            now
        )
    )

    # Get the product ID.
    result = c.execute(
        """
        SELECT id
        FROM listings
        WHERE url = ?
        """,
        (url,)
    ).fetchone()

    if result is None:
        raise RuntimeError(
            "Could not retrieve the saved listing."
        )

    listing_id = result["id"]

    # Save price history.
    c.execute(
        """
        INSERT INTO price_history (
            listing_id,
            price,
            in_stock,
            checked_at
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            listing_id,
            price,
            int(bool(in_stock)),
            now
        )
    )


# --------------------------------------------------
# DATABASE HEALTH CHECK
# --------------------------------------------------

def health():
    """Check whether the SQLite database is working."""

    try:
        with connect() as c:

            listing_count = c.execute(
                """
                SELECT COUNT(*) AS n
                FROM listings
                """
            ).fetchone()["n"]

            store_count = c.execute(
                """
                SELECT COUNT(DISTINCT store) AS n
                FROM listings
                """
            ).fetchone()["n"]

        return {
            "connected": True,
            "engine": "sqlite",
            "path": os.path.abspath(DB_PATH),
            "listings": listing_count,
            "stores": store_count
        }

    except Exception as e:

        return {
            "connected": False,
            "error": str(e)
        }
