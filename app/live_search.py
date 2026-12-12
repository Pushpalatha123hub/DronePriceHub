<<<<<<< HEAD
"""Live multi-store search. Every enabled store (from the database) is searched at the same time,
and only drone / FPV parts are kept.
Platforms: auto | shopify | woocommerce | html (any store's normal search page) | custom_api (JSON API)."""
import re, json, time, html as htmllib, requests
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FutTimeout
from . import db
from .drone_filter import is_drone_part, has_drone_context, trusted_names

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36 DronePriceHub/1.0",
      "Accept-Language": "en-IN,en;q=0.9"}
TIMEOUT, CACHE_TTL, DEADLINE = 9, 1800, 28      # per request, cache seconds, max seconds for the whole search
=======
"""Live multi-store search. Each store comes from the database (Admin page) and can have an API key.
Platforms: auto | shopify | woocommerce | html (any store's normal search page) | custom_api (JSON API)."""
import re, json, time, html as htmllib, requests
from concurrent.futures import ThreadPoolExecutor
from . import db

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36 DronePriceHub/1.0",
      "Accept-Language": "en-IN,en;q=0.9"}
TIMEOUT, CACHE_TTL = 12, 1800
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
_cache, _platform = {}, {}

def clear_cache():
    _cache.clear(); _platform.clear()

def _headers(store, page=False):
    h = dict(UA)
    h["Accept"] = "text/html,application/xhtml+xml" if page else "application/json,text/plain,*/*"
    if store.get("api_key"):                      # API key support
        name = (store.get("api_header") or "").strip()
        h[name or "Authorization"] = store["api_key"] if name else "Bearer " + store["api_key"]
    return h

def _why(e):
<<<<<<< HEAD
    if isinstance(e, requests.HTTPError):
        code = e.response.status_code
        server = (e.response.headers.get("server") or "").lower()
        if code in (403, 429, 503) and "cloudflare" in server:
            return f"blocked by the store's bot protection (HTTP {code})"
        if code in (403, 429): return f"blocked or rate-limited (HTTP {code})"
        if code == 404: return "HTTP 404 (not this store type)"
        return f"HTTP {code}"
    if isinstance(e, requests.Timeout): return "timeout"
    if isinstance(e, requests.ConnectionError): return "cannot connect (check the website address)"
=======
    if isinstance(e, requests.HTTPError): return f"HTTP {e.response.status_code}"
    if isinstance(e, requests.Timeout): return "timeout"
    if isinstance(e, requests.ConnectionError): return "cannot connect"
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
    if isinstance(e, ValueError): return "not JSON (blocked or other store type)"
    if isinstance(e, (KeyError, TypeError)): return "unexpected response format"
    return str(e)[:80] or type(e).__name__

def _num(v):
    try: return float(str(v).replace(",", "").replace("₹", "").strip())
    except Exception: return None

def _img(u):
    if not u or not isinstance(u, str): return None
    return "https:" + u if u.startswith("//") else u

def _base(store): return (store.get("base_url") or "").rstrip("/")

<<<<<<< HEAD
def _meta(*parts):
    """Category / type / tag words of a product (used to recognise drone parts)."""
    out = []
    for p in parts:
        if isinstance(p, (list, tuple)): out += [htmllib.unescape(str(x)) for x in p if x]
        elif p: out.append(htmllib.unescape(str(p)))
    return " ".join(out)

=======
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
def _shopify(store, q):
    base = _base(store)
    r = requests.get(f"{base}/search/suggest.json", headers=_headers(store), timeout=TIMEOUT,
                     params={"q": q, "resources[type]": "product", "resources[limit]": 10})
    r.raise_for_status()
    return [{"title": p["title"], "url": base + p["url"].split("?")[0], "price": _num(p.get("price")),
<<<<<<< HEAD
             "in_stock": bool(p.get("available")), "image": _img(p.get("image") or (p.get("featured_image") or {}).get("url")),
             "meta": _meta(p.get("type"), p.get("vendor"), p.get("tags"))}
=======
             "in_stock": bool(p.get("available")), "image": _img(p.get("image") or (p.get("featured_image") or {}).get("url"))}
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
            for p in r.json()["resources"]["results"]["products"]]

def _woo(store, q):
    r = requests.get(f"{_base(store)}/wp-json/wc/store/v1/products", headers=_headers(store), timeout=TIMEOUT,
                     params={"search": q, "per_page": 20})
    r.raise_for_status()
    out = []
    for p in r.json():
        pr = p.get("prices", {})
        price = int(pr["price"]) / (10 ** int(pr.get("currency_minor_unit", 2))) if pr.get("price") else None
<<<<<<< HEAD
        out.append({"title": htmllib.unescape(p["name"]), "url": p["permalink"], "price": price,
                    "in_stock": bool(p.get("is_in_stock")), "image": ((p.get("images") or [{}])[0]).get("src"),
                    "meta": _meta([c.get("name") for c in p.get("categories", [])], [t.get("name") for t in p.get("tags", [])])})
=======
        out.append({"title": p["name"], "url": p["permalink"], "price": price,
                    "in_stock": bool(p.get("is_in_stock")), "image": ((p.get("images") or [{}])[0]).get("src")})
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
    return out

# ---- html: read the store's normal search page (works when no JSON API is available) ----
def _text(s): return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s))).strip()

def _jsonld_products(page, base):
    out = []
    for block in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page, re.S | re.I):
        try: data = json.loads(block.strip())
        except Exception: continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            d = stack.pop()
            if isinstance(d, list): stack += d
            elif isinstance(d, dict):
                for k in ("@graph", "itemListElement", "item"):
                    v = d.get(k)
                    if isinstance(v, (list, dict)): stack.append(v)
                t = d.get("@type")
                if t == "Product" or (isinstance(t, list) and "Product" in t):
                    offers = d.get("offers") or {}
                    if isinstance(offers, list): offers = offers[0] if offers else {}
                    img = d.get("image"); img = img[0] if isinstance(img, list) and img else img
                    if isinstance(img, dict): img = img.get("url")
<<<<<<< HEAD
                    brand = d.get("brand"); brand = brand.get("name") if isinstance(brand, dict) else brand
=======
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
                    url = d.get("url") or offers.get("url")
                    if d.get("name") and url:
                        out.append({"title": d["name"], "url": url if url.startswith("http") else base + url,
                                    "price": _num(offers.get("price") or offers.get("lowPrice")),
<<<<<<< HEAD
                                    "in_stock": "instock" in str(offers.get("availability", "")).lower(), "image": _img(img),
                                    "meta": _meta(d.get("category"), brand)})
=======
                                    "in_stock": "instock" in str(offers.get("availability", "")).lower(), "image": _img(img)})
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
    return out

def _woo_markup(page, base):
    out = []
    for cls, block in re.findall(r'<li[^>]*class="([^"]*\bproduct\b[^"]*)"[^>]*>(.*?)</li>', page, re.S):
        href = re.search(r'<a[^>]+href="([^"]+)"', block)
        title = re.search(r'(?:loop-product__title|product-title|product_title)[^>]*>(.*?)</(?:h\d|a|div)>', block, re.S)
        if not (href and title): continue
        ins = re.search(r'<ins[^>]*>(.*?)</ins>', block, re.S)          # sale price if present
        txt = _text(ins.group(1) if ins else block)
        m = re.search(r"(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d+)?)", txt)
        img = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', block)
        out.append({"title": _text(title.group(1)), "url": href.group(1), "price": _num(m.group(1)) if m else None,
                    "in_stock": "outofstock" not in cls and "out of stock" not in block.lower(),
<<<<<<< HEAD
                    "image": _img(img.group(1)) if img else None,
                    "meta": cls.replace("product_cat-", " ")})            # category names are inside the CSS classes
=======
                    "image": _img(img.group(1)) if img else None})
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
    return out

def _html(store, q):
    base, last = _base(store), None
<<<<<<< HEAD
    qq = requests.utils.quote(q)
    for path in (f"/?s={qq}&post_type=product", f"/search?q={qq}&type=product", f"/search?q={qq}"):
=======
    for path in (f"/?s={requests.utils.quote(q)}&post_type=product", f"/search?q={requests.utils.quote(q)}&type=product"):
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
        try:
            r = requests.get(base + path, headers=_headers(store, page=True), timeout=TIMEOUT)
            r.raise_for_status()
            items = _jsonld_products(r.text, base) or _woo_markup(r.text, base)
            if items: return items
        except Exception as e:
            last = e
    raise last or RuntimeError("no products found on the search page")

# ---- custom JSON API ----
def _dig(obj, path):
    for part in [x for x in (path or "").split(".") if x]:
        try: obj = obj[int(part)] if isinstance(obj, list) else obj.get(part)
        except Exception: return None
        if obj is None: return None
    return obj

def _custom(store, q):
    m = json.loads(store.get("mapping") or "{}")
    url = (store.get("api_url") or "").replace("{q}", requests.utils.quote(q))
    r = requests.get(url, headers=_headers(store), timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    for it in _dig(r.json(), m.get("results_path", "")) or []:
        stock = _dig(it, m.get("in_stock", "in_stock"))
        if isinstance(stock, str): stock = stock.lower() in ("true", "instock", "in stock", "yes", "1", "available")
        out.append({"title": _dig(it, m.get("title", "title")), "url": _dig(it, m.get("url", "url")),
                    "price": _num(_dig(it, m.get("price", "price"))), "in_stock": bool(stock),
<<<<<<< HEAD
                    "image": _img(_dig(it, m.get("image", "image"))), "meta": ""})
=======
                    "image": _img(_dig(it, m.get("image", "image")))})
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
    return [o for o in out if o["title"] and o["url"]]

FUNCS = {"shopify": _shopify, "woocommerce": _woo, "html": _html, "custom_api": _custom}

def search_store(store, q, use_cache=True):
    key = (store["id"], q.lower().strip())
    hit = _cache.get(key)
    if use_cache and hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]
    plat = store.get("platform", "auto")
    order = [plat] if plat in FUNCS else ["shopify", "woocommerce", "html"]
    if store["id"] in _platform and plat not in FUNCS:
<<<<<<< HEAD
        order.sort(key=lambda n: n != _platform[store["id"]])     # try the type that worked last time first
=======
        order.sort(key=lambda n: n != _platform[store["id"]])
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
    errs = []
    for name in order:
        try:
            items = FUNCS[name](store, q)
            _platform[store["id"]] = name
            _cache[key] = (time.time(), items)
            return items
        except Exception as e:
            errs.append(f"{name}: {_why(e)}" if len(order) > 1 else _why(e))
    raise RuntimeError("; ".join(errs))

<<<<<<< HEAD
def _attempts(q, is_trusted):
    """Search words to try in one store, from most specific to simplest.
    Simple words like "battery" are first searched as "drone battery" in general stores."""
    words = q.split()
    first = q if is_trusted or has_drone_context(q) else "drone " + q
    tries = [first, q]
    if len(words) > 2: tries.append(" ".join(words[:2]))     # "radiomaster pocket elrs black" -> "radiomaster pocket"
    if len(words) > 1: tries.append(max(words, key=len))     # last try: the longest single word
    seen, out = set(), []
    for t in tries:
        if t.lower() not in seen:
            seen.add(t.lower()); out.append(t)
    return out

def live_search(q, stores):
    """Searches ALL stores at the same time and keeps only drone parts.
    status per store: {"ok": bool, "count": n, "hidden": n_non_drone, "error": text}"""
    trusted = trusted_names()

    def one(store):
        is_trusted = store["name"] in trusted
        kept, raw, succeeded = [], 0, False
        try:
            for qs in _attempts(q, is_trusted):
                try:
                    items = search_store(store, qs)
                except Exception:
                    if not succeeded: raise              # store not reachable: report it, do not retry
                    break
                succeeded = True
                raw = len(items)
                kept = [i for i in items if is_drone_part(i["title"], i.get("meta", ""), is_trusted)]
                if kept: break                           # found drone parts: stop here
            return store["name"], kept, {"ok": True, "count": len(kept), "hidden": raw - len(kept), "error": ""}
        except Exception as e:
            return store["name"], [], {"ok": False, "count": 0, "hidden": 0, "error": str(e)[:160]}

    rows, status, results = [], {}, []
    ex = ThreadPoolExecutor(max_workers=max(1, min(len(stores), 20)))
    futs = {ex.submit(one, s): s for s in stores}
    try:
        for f in as_completed(futs, timeout=DEADLINE):
            results.append(f.result())
    except FutTimeout:
        pass                                           # slow stores are marked below
    ex.shutdown(wait=False, cancel_futures=True)
    for name, items, st in results:
        status[name] = st
    for s in stores:
        status.setdefault(s["name"], {"ok": False, "count": 0, "hidden": 0, "error": "too slow (timeout)"})
    with db.connect() as c:                           # save to the database in one place (one thread)
        for name, items, st in results:
            for it in items:
                db.upsert_listing(c, name, it["title"], it["url"], it["price"], it["in_stock"], it["image"])
            rows += [dict(it, store=name, is_demo=0) for it in items]
    return rows, status
=======
def live_search(q, stores):
    """status per store: {"ok": bool, "count": n, "error": text}"""
    def one(store):
        try:
            items = search_store(store, q)
            return store["name"], items, {"ok": True, "count": len(items), "error": ""}
        except Exception as e:
            return store["name"], [], {"ok": False, "count": 0, "error": str(e)[:160]}
    rows, status = [], {}
    with ThreadPoolExecutor(max_workers=max(1, len(stores))) as ex:
        for name, items, st in ex.map(one, stores):
            status[name] = st
            with db.connect() as c:
                for it in items:
                    db.upsert_listing(c, name, it["title"], it["url"], it["price"], it["in_stock"], it["image"])
            rows += [dict(it, store=name, is_demo=0) for it in items]
    return rows, status
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
