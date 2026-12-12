
"""Smart search + grouping.

Handles:
- Local and alternate product names using aliases.json
- Typo tolerance using fuzzy matching
- Spaced spellings such as "radio master"
- Grouping the same product across stores
"""

import re
import os
import json
import difflib

HERE = os.path.dirname(os.path.abspath(__file__))

# Generic words ignored when more specific words are present.
NOISE = {
    "the", "with", "and", "for", "of", "a", "in", "new", "buy",
    "online", "india", "original", "genuine", "price", "best",
    "radio", "controller", "transmitter", "remote", "rc", "tx",
    "fpv", "drone", "quad", "quadcopter", "2.4ghz", "2.4g",
    "24ghz", "hall", "gimbals", "gimbal", "sensor", "edgetx",
    "opentx", "protocol", "multi", "module", "built", "support",
    "version", "edition"
}

VARIANTS = {
    "elrs", "cc2500", "4in1", "crsf", "max", "m2", "mkii",
    "mk2", "lite", "pro", "v2", "v3", "analog", "digital", "hd"
}


def _load_aliases():
    """Load product aliases from aliases.json."""
    path = os.path.join(HERE, "..", "aliases.json")
    table = {}

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        for grp in data.get("groups", []):
            words = {
                str(w).lower().strip()
                for w in grp
                if w and str(w).strip()
            }

            for word in words:
                table.setdefault(word, set()).update(words)

    except (FileNotFoundError, json.JSONDecodeError, TypeError, OSError):
        pass

    return table


ALIASES = _load_aliases()


def tokens(text):
    """Convert text into searchable tokens."""
    text = str(text or "").lower()

    return [
        t.strip(".")
        for t in re.split(r"[\s\-_/(),|:;+]+", text)
        if t.strip(".")
    ]


def compact(text):
    """Remove separators to compare spaced and joined spellings."""
    return re.sub(r"[\s\-_/().,|:;+]+", "", str(text or "").lower())


def split_title(title):
    """Separate product name tokens and variant tokens."""
    toks = [t for t in tokens(title) if t not in NOISE]

    core = frozenset(t for t in toks if t not in VARIANTS)
    variants = frozenset(t for t in toks if t in VARIANTS)

    return core, variants


def _tok_match(qt, title_tokens):
    """Check exact, partial, plural, and fuzzy token matches."""

    for word in title_tokens:
        if word.startswith(qt):
            return True

        if len(word) >= 4 and qt in (word + "s", word + "es"):
            return True

    # Typo tolerance: radiomastr can match radiomaster.
    if len(qt) >= 4:
        for word in title_tokens:
            if abs(len(word) - len(qt)) <= 2:
                ratio = difflib.SequenceMatcher(
                    None, qt, word
                ).ratio()

                if ratio >= 0.82:
                    return True

    return False


def matches(query, title):
    """Check whether a product title matches the search query."""

    q_all = tokens(query)

    if not q_all:
        return False

    q = [t for t in q_all if t not in NOISE] or q_all
    title_tokens = tokens(title)

    # Match joined and spaced spellings.
    compact_query = compact(query)
    compact_title = compact(title)

    if len(compact_query) >= 4 and compact_query in compact_title:
        return True

    for query_token in q:
        alternatives = {query_token} | ALIASES.get(query_token, set())

        found = any(
            _tok_match(alt, title_tokens)
            or (
                " " in alt
                and compact(alt) in compact_title
            )
            for alt in alternatives
        )

        if not found:
            return False

    return True


def _jaccard(a, b):
    """Calculate Jaccard similarity between two sets."""
    union = a | b
    return len(a & b) / len(union) if union else 0


def _same(a_core, a_var, b_core, b_var):
    """Determine whether two titles represent the same product.

    Conflicting variants do not merge.
    Different numeric product models do not merge.
    A specification missing from one store's title is allowed.
    """

    if a_var and b_var and a_var != b_var:
        return False

    intersection = a_core & b_core

    if not intersection:
        return False

    da = {
        t for t in a_core - b_core
        if any(ch.isdigit() for ch in t)
    }

    db = {
        t for t in b_core - a_core
        if any(ch.isdigit() for ch in t)
    }

    # Pocket and Pocket 2 are different products.
    if any(t.isdigit() for t in da | db):
        return False

    # Conflicting specifications such as 4S and 6S.
    if da and db:
        return False

    smaller_size = min(len(a_core), len(b_core))

    if smaller_size == 0:
        return False

    return len(intersection) / smaller_size >= 0.7


def group(rows):
    """Group the same product from different stores."""

    groups = []

    for row in rows:
        core, var = split_title(row["title"])

        for g in groups:
            if any(
                _same(old_core, old_var, core, var)
                for old_core, old_var in g["members"]
            ):
                g["items"].append(row)
                g["members"].append((core, var))
                g["var"] |= var
                break

        else:
            groups.append({
                "members": [(core, var)],
                "var": set(var),
                "items": [row]
            })

    return groups


def _key(item):
    """Sort in-stock offers first, then fresh prices, then cheapest."""

    price = item.get("price")

    return (
        not bool(item.get("in_stock", False)),
        bool(item.get("stale", False)),
        price if price is not None else 1e12
    )


def build_results(
    query,
    rows,
    limit=40,
    filter_rows=True,
    sort="price_asc",
    in_stock_only=False
):
    """Build grouped product results with store offers."""

    if filter_rows:
        rows = [
            row for row in rows
            if matches(query, row.get("title", ""))
        ]

    output = []

    for g in group(rows):
        per_store = {}

        # Keep the best offer for each store.
        for row in g["items"]:
            store = row["store"]
            current = per_store.get(store)

            if current is None or _key(row) < _key(current):
                per_store[store] = row

        offers = sorted(
            per_store.values(),
            key=_key
        )

        in_stock = [
            offer for offer in offers
            if offer.get("in_stock", False)
            and offer.get("price") is not None
        ]

        # Prefer fresh prices. Use saved prices only when
        # no fresh in-stock price is available.
        fresh = [
            offer for offer in in_stock
            if not offer.get("stale", False)
        ]

        price_pool = fresh or in_stock

        best = price_pool[0] if price_pool else None

        prices = [
            offer["price"]
            for offer in price_pool
        ]

        product_name = min(
            (offer.get("title", "") for offer in offers),
            key=len,
            default=""
        )

        product_image = next(
            (
                offer.get("image")
                for offer in offers
                if offer.get("image")
            ),
            None
        )

        output.append({
            "name": product_name,
            "image": product_image,
            "variant": sorted(g["var"]),
            "best_price": best.get("price") if best else None,
            "best_store": best.get("store") if best else None,
            "max_save": (
                max(prices) - min(prices)
                if len(prices) > 1 else 0
            ),
            "in_stock_count": len(in_stock),
            "store_count": len(offers),

            "offers": [
                {
                    "store": offer.get("store"),
                    "title": offer.get("title"),
                    "price": offer.get("price"),
                    "in_stock": bool(offer.get("in_stock", False)),
                    "url": offer.get("url"),
                    "is_best": best is not None and offer is best,
                    "demo": bool(offer.get("is_demo", False)),
                    "stale": bool(offer.get("stale", False)),
                    "checked": offer.get("last_checked")
                }
                for offer in offers
            ]
        })

    # Identify the cheapest product overall.
    overall = min(
        (
            product for product in output
            if product["best_price"] is not None
        ),
        key=lambda product: product["best_price"],
        default=None
    )

    for product in output:
        product["is_overall_best"] = product is overall

    if in_stock_only:
        output = [
            product for product in output
            if product["in_stock_count"] > 0
        ]

    def price_key(product):
        price = product["best_price"]

        return (
            price is None,
            price if price is not None else 0
        )

    if sort == "price_desc":
        output.sort(
            key=lambda product: (
                product["best_price"] is None,
                -product["best_price"]
                if product["best_price"] is not None else 0
            )
        )

    elif sort == "stores":
        output.sort(
            key=lambda product: (
                -product["in_stock_count"],
                *price_key(product)
            )
        )

    elif sort == "name":
        output.sort(
            key=lambda product: product["name"].lower()
        )

    else:
        # Default: cheapest products first.
        output.sort(key=price_key)

    return output[:max(0, int(limit))]
