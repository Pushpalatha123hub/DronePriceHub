"""Smart search + grouping.
Handles: local/alternate names (aliases.json), typos (fuzzy), spaced spellings ("radio master"),
and groups the same product across stores."""
import re, os, json, difflib

HERE = os.path.dirname(__file__)

# Generic words ignored when other, more specific words are present in the search
NOISE = {"the","with","and","for","of","a","in","new","buy","online","india","original","genuine","price","best",
         "radio","controller","transmitter","remote","rc","tx","fpv","drone","quad","quadcopter","2.4ghz","2.4g","24ghz",
         "hall","gimbals","gimbal","sensor","edgetx","opentx","protocol","multi","module","built","support","version","edition"}
VARIANTS = {"elrs","cc2500","4in1","crsf","max","m2","mkii","mk2","lite","pro","v2","v3","analog","digital","hd"}

def _load_aliases():
    path = os.path.join(HERE, "..", "aliases.json")
    table = {}
    try:
<<<<<<< HEAD
        with open(path, encoding="utf-8") as f:
            for grp in json.load(f)["groups"]:
                words = {w.lower() for w in grp}
                for w in words:
                    table.setdefault(w, set()).update(words)
=======
        for grp in json.load(open(path, encoding="utf-8"))["groups"]:
            words = {w.lower() for w in grp}
            for w in words:
                table.setdefault(w, set()).update(words)
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
    except Exception:
        pass
    return table
ALIASES = _load_aliases()

def tokens(text):
    text = text.lower()
    return [t.strip(".") for t in re.split(r"[\s\-_/(),|:;+]+", text) if t.strip(".")]

def compact(text):
    return re.sub(r"[\s\-_/().,|:;+]+", "", text.lower())

def split_title(title):
    toks = [t for t in tokens(title) if t not in NOISE]
    return frozenset(t for t in toks if t not in VARIANTS), frozenset(t for t in toks if t in VARIANTS)

def _tok_match(qt, title_tokens):
    for w in title_tokens:
        if w.startswith(qt) or (len(w) >= 4 and qt in (w + "s", w + "es")):
            return True
    if len(qt) >= 4:                                   # typo tolerance: "radiomastr" ~ "radiomaster"
        for w in title_tokens:
            if abs(len(w) - len(qt)) <= 2 and difflib.SequenceMatcher(None, qt, w).ratio() >= 0.82:
                return True
    return False

def matches(query, title):
    q_all = tokens(query)
    if not q_all:
        return False
    q = [t for t in q_all if t not in NOISE] or q_all   # ignore generic words if specific ones exist
    tt = tokens(title)
    if len(compact(query)) >= 4 and compact(query) in compact(title):   # "radio master" == "radiomaster"
        return True
    for qt in q:
        alts = {qt} | ALIASES.get(qt, set())
        if not any(_tok_match(a, tt) or (" " in a and compact(a) in compact(title)) for a in alts):
            return False
    return True

def _jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 0

def _same(a_core, a_var, b_core, b_var):
    """Same product if variants don't conflict and the names overlap strongly.
    Plain numbers must match, and conflicting specs (4S vs 6S) never merge; a spec one store omits (75C) is fine."""
    if a_var and b_var and a_var != b_var: return False
    inter = a_core & b_core
    if not inter: return False
    da = {t for t in a_core - b_core if any(ch.isdigit() for ch in t)}
    db_ = {t for t in b_core - a_core if any(ch.isdigit() for ch in t)}
    if any(t.isdigit() for t in da | db_): return False     # "Pocket" vs "Pocket 2": different product
    if da and db_: return False                            # "4S" vs "6S": different product
    return len(inter) / min(len(a_core), len(b_core)) >= 0.7

def group(rows):
    """Put the same product from different stores into one group (even if titles differ a little)."""
    groups = []
    for r in rows:
        core, var = split_title(r["title"])
        for g in groups:
            if any(_same(c, v, core, var) for c, v in g["members"]):
                g["items"].append(r); g["members"].append((core, var)); g["var"] |= var; break
        else:
            groups.append({"members": [(core, var)], "var": set(var), "items": [r]})
    return groups

def _key(x):
<<<<<<< HEAD
    # in stock first, then fresh (live) prices before saved ones, then cheapest
    return (not x["in_stock"], bool(x.get("stale")), x["price"] if x["price"] is not None else 1e12)
=======
    return (not x["in_stock"], x["price"] if x["price"] is not None else 1e12)
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552

def build_results(query, rows, limit=40, filter_rows=True, sort="price_asc", in_stock_only=False):
    if filter_rows:
        rows = [r for r in rows if matches(query, r["title"])]
    out = []
    for g in group(rows):
        per_store = {}
        for r in g["items"]:
            cur = per_store.get(r["store"])
            if cur is None or _key(r) < _key(cur):
                per_store[r["store"]] = r
<<<<<<< HEAD
        offers = sorted(per_store.values(), key=lambda o: (not o["in_stock"], o["price"] if o["price"] is not None else 1e12))
        in_stock = [o for o in offers if o["in_stock"] and o["price"] is not None]
        fresh = [o for o in in_stock if not o.get("stale")]
        pool = fresh or in_stock                      # a saved (old) price is only "best" if no live price exists
        best = pool[0] if pool else None
        prices = [o["price"] for o in pool]
=======
        offers = sorted(per_store.values(), key=_key)
        in_stock = [o for o in offers if o["in_stock"] and o["price"] is not None]
        best = in_stock[0] if in_stock else None
        prices = [o["price"] for o in in_stock]
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
        out.append({
            "name": min((o["title"] for o in offers), key=len),
            "image": next((o["image"] for o in offers if o["image"]), None),
            "variant": sorted(g["var"]),
            "best_price": best["price"] if best else None,
            "best_store": best["store"] if best else None,
            "max_save": (max(prices) - min(prices)) if len(prices) > 1 else 0,
            "in_stock_count": len(in_stock), "store_count": len(offers),
            "offers": [{"store": o["store"], "title": o["title"], "price": o["price"], "in_stock": bool(o["in_stock"]),
<<<<<<< HEAD
                        "url": o["url"], "is_best": best is not None and o is best, "demo": bool(o.get("is_demo")),
                        "stale": bool(o.get("stale")), "checked": o.get("last_checked")} for o in offers],
=======
                        "url": o["url"], "is_best": best is not None and o is best, "demo": bool(o["is_demo"])} for o in offers],
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
        })
    overall = min((p for p in out if p["best_price"] is not None), key=lambda p: p["best_price"], default=None)
    for p in out:
        p["is_overall_best"] = p is overall
    if in_stock_only:
        out = [p for p in out if p["in_stock_count"] > 0]
    price = lambda p: (p["best_price"] is None, p["best_price"] or 0)
    if sort == "price_desc":
        out.sort(key=lambda p: (p["best_price"] is None, -(p["best_price"] or 0)))
    elif sort == "stores":
        out.sort(key=lambda p: (-p["in_stock_count"],) + price(p))
    elif sort == "name":
        out.sort(key=lambda p: p["name"].lower())
    else:                                   # price_asc: cheapest first (default)
        out.sort(key=price)
<<<<<<< HEAD
    return out[:limit]
=======
    return out[:limit]
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
