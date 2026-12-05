"""Live multi-store search. Each store comes from the database (Admin page) and can have an API key.
Platforms: auto | shopify | woocommerce | html (any store's normal search page) | custom_api (JSON API)."""
import re, json, time, html as htmllib, requests
from concurrent.futures import ThreadPoolExecutor
from . import db

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36 DronePriceHub/1.0",
      "Accept-Language": "en-IN,en;q=0.9"}
TIMEOUT, CACHE_TTL = 12, 1800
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
    if isinstance(e, requests.HTTPError): return f"HTTP {e.response.status_code}"
    if isinstance(e, requests.Timeout): return "timeout"
    if isinstance(e, requests.ConnectionError): return "cannot connect"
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

def _shopify(store, q):
    base = _base(store)
    r = requests.get(f"{base}/search/suggest.json", headers=_headers(store), timeout=TIMEOUT,
                     params={"q": q, "resources[type]": "product", "resources[limit]": 10})
    r.raise_for_status()
    return [{"title": p["title"], "url": base + p["url"].split("?")[0], "price": _num(p.get("price")),
             "in_stock": bool(p.get("available")), "image": _img(p.get("image") or (p.get("featured_image") or {}).get("url"))}
            for p in r.json()["resources"]["results"]["products"]]

def _woo(store, q):
    r = requests.get(f"{_base(store)}/wp-json/wc/store/v1/products", headers=_headers(store), timeout=TIMEOUT,
                     params={"search": q, "per_page": 20})
    r.raise_for_status()
    out = []
    for p in r.json():
        pr = p.get("prices", {})
        price = int(pr["price"]) / (10 ** int(pr.get("currency_minor_unit", 2))) if pr.get("price") else None
        out.append({"title": p["name"], "url": p["permalink"], "price": price,
                    "in_stock": bool(p.get("is_in_stock")), "image": ((p.get("images") or [{}])[0]).get("src")})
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
                    url = d.get("url") or offers.get("url")
                    if d.get("name") and url:
                        out.append({"title": d["name"], "url": url if url.startswith("http") else base + url,
                                    "price": _num(offers.get("price") or offers.get("lowPrice")),
                                    "in_stock": "instock" in str(offers.get("availability", "")).lower(), "image": _img(img)})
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
                    "image": _img(img.group(1)) if img else None})
    return out

def _html(store, q):
    base, last = _base(store), None
    for path in (f"/?s={requests.utils.quote(q)}&post_type=product", f"/search?q={requests.utils.quote(q)}&type=product"):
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
                    "image": _img(_dig(it, m.get("image", "image")))})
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
        order.sort(key=lambda n: n != _platform[store["id"]])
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
