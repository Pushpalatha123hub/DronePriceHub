
"""
Live product search for DronePriceHub.

Supports:
- Custom JSON API stores
- Basic HTML search pages
- In-memory caching
"""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from concurrent.futures import TimeoutError as FuturesTimeout
from urllib.parse import urljoin, urlparse, quote_plus

import requests
from bs4 import BeautifulSoup


# --------------------------------------------------
# SETTINGS
# --------------------------------------------------

CACHE = {}
CACHE_TTL = 300  # 5 minutes

REQUEST_TIMEOUT = 8   # seconds per store request
TOTAL_TIMEOUT = 20    # seconds for the whole search

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/json,*/*",
}


# --------------------------------------------------
# CACHE
# --------------------------------------------------

def clear_cache():
    """Clear all cached search results."""
    CACHE.clear()


def get_cached(key):
    item = CACHE.get(key)

    if not item:
        return None

    if time.time() - item["time"] > CACHE_TTL:
        CACHE.pop(key, None)
        return None

    return item["data"]


def set_cached(key, data):
    CACHE[key] = {
        "time": time.time(),
        "data": data
    }


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def clean_text(value):
    if value is None:
        return ""

    return re.sub(r"\s+", " ", str(value)).strip()


def parse_price(value):
    """Convert a price string into a number."""

    if value is None:
        return None

    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).replace(",", "")
    match = re.search(r"\d+(?:\.\d+)?", text)

    if not match:
        return None

    try:
        return float(match.group())
    except ValueError:
        return None


def absolute_url(base_url, url):
    if not url:
        return ""

    return urljoin(base_url, str(url))


def make_product(
    store_name,
    title,
    url,
    price=None,
    image=None,
    in_stock=True,
    is_demo=False
):
    return {
        "store": store_name,
        "title": clean_text(title),
        "url": url,
        "price": parse_price(price),
        "image": image,
        "in_stock": bool(in_stock),
        "is_demo": int(bool(is_demo)),
        "stale": False,
        "checked": time.time()
    }


# --------------------------------------------------
# CUSTOM API SEARCH
# --------------------------------------------------

def search_custom_api(store, query):
    """
    Search a store using its configured JSON API.

    Expected store fields:
    api_url, api_key, api_header, mapping
    """

    api_url = store.get("api_url")

    if not api_url:
        return []

    headers = dict(HEADERS)

    api_key = store.get("api_key")
    api_header = store.get("api_header") or "Authorization"

    if api_key:
        headers[api_header] = api_key

    params = {"q": query}

    response = requests.get(
        api_url,
        params=params,
        headers=headers,
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()
    data = response.json()

    mapping = store.get("mapping") or "{}"

    if isinstance(mapping, str):
        try:
            mapping = json.loads(mapping)
        except json.JSONDecodeError:
            mapping = {}

    items_key = mapping.get("items", "products")
    title_key = mapping.get("title", "title")
    url_key = mapping.get("url", "url")
    price_key = mapping.get("price", "price")
    image_key = mapping.get("image", "image")
    stock_key = mapping.get("in_stock", "in_stock")

    # Find the product list.
    items = data

    if isinstance(data, dict):
        items = data.get(items_key, [])

        if not isinstance(items, list):
            items = []

    if not isinstance(items, list):
        return []

    results = []

    for item in items:
        if not isinstance(item, dict):
            continue

        title = item.get(title_key)
        url = item.get(url_key)

        if not title or not url:
            continue

        results.append(
            make_product(
                store_name=store.get("name", "Unknown Store"),
                title=title,
                url=absolute_url(
                    store.get("base_url", ""),
                    url
                ),
                price=item.get(price_key),
                image=absolute_url(
                    store.get("base_url", ""),
                    item.get(image_key)
                ),
                in_stock=item.get(stock_key, True)
            )
        )

    return results


# --------------------------------------------------
# HTML SEARCH
# --------------------------------------------------

def search_html_store(store, query):
    """
    Perform a basic HTML search.

    This uses a common /search?q=... URL pattern.
    Individual websites may need their own selectors
    or search URL configuration.
    """

    base_url = (store.get("base_url") or "").strip()

    if not base_url:
        return []

    search_url = urljoin(
        base_url.rstrip("/") + "/",
        "search?q=" + quote_plus(query)
    )

    response = requests.get(
        search_url,
        headers=HEADERS,
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    results = []
    seen_urls = set()

    # Common product-card patterns used by online stores.
    cards = soup.select(
        ".product, .product-item, .product-card, "
        ".product-grid-item, li.product"
    )

    # If no common product cards are found, inspect links.
    if not cards:
        cards = soup.select("a[href]")

    for card in cards:
        link = card if card.name == "a" else card.select_one("a[href]")

        if not link:
            continue

        href = link.get("href")

        if not href:
            continue

        product_url = absolute_url(base_url, href)

        if product_url in seen_urls:
            continue

        title_element = (
            card.select_one(
                ".product-title, .product-name, "
                ".woocommerce-loop-product__title, "
                "[class*='title']"
            )
            if card.name != "a"
            else None
        )

        title = ""

        if title_element:
            title = clean_text(title_element.get_text(" ", strip=True))

        if not title:
            title = clean_text(
                link.get("title")
                or link.get_text(" ", strip=True)
                or link.get("aria-label")
            )

        if len(title) < 3:
            continue

        # Ignore navigation links and unrelated links.
        if any(
            word in product_url.lower()
            for word in [
                "/cart",
                "/account",
                "/login",
                "/register",
                "/checkout"
            ]
        ):
            continue

        price_element = (
            card.select_one(
                ".price, .product-price, "
                "[class*='price']"
            )
            if card.name != "a"
            else None
        )

        price = None

        if price_element:
            price = parse_price(
                price_element.get_text(" ", strip=True)
            )

        image_element = (
            card.select_one("img")
            if card.name != "a"
            else link.select_one("img")
        )

        image = None

        if image_element:
            image = (
                image_element.get("src")
                or image_element.get("data-src")
                or image_element.get("data-lazy-src")
            )

            if image:
                image = absolute_url(base_url, image)

        results.append(
            make_product(
                store_name=store.get("name", "Unknown Store"),
                title=title,
                url=product_url,
                price=price,
                image=image,
                in_stock=True
            )
        )

        seen_urls.add(product_url)

        if len(results) >= 30:
            break

    return results


# --------------------------------------------------
# SEARCH ONE STORE
# --------------------------------------------------

def search_store(store, q, use_cache=False, raise_errors=False):
    """
    Search one store.

    Returns:
        List of product dictionaries.
    """

    if not q or not q.strip():
        return []

    store_name = store.get("name", "Unknown Store")

    cache_key = (
        str(store_name).lower(),
        q.strip().lower()
    )

    if use_cache:
        cached = get_cached(cache_key)

        if cached is not None:
            return cached

    if not store.get("enabled", 1):
        return []

    try:
        platform = str(
            store.get("platform", "auto")
        ).lower()

        if platform == "custom_api":
            products = search_custom_api(store, q)

        else:
            products = search_html_store(store, q)

        # Save successful results in cache.
        set_cached(cache_key, products)

        return products

    except Exception as e:
        print(f"Search failed for {store_name}: {e}")

        if raise_errors:
            raise

        return []


# --------------------------------------------------
# SEARCH ALL STORES
# --------------------------------------------------

def live_search(q, stores):
    """
    Search all enabled stores at the same time.

    Returns:
        (products, status)

    status is a dictionary, one entry per store:
        {"Store name": {"ok": True/False, "count": 5, "error": "..."}}
    """

    if not q or not q.strip():
        return [], {}

    store_list = []

    for store in stores:
        if not isinstance(store, dict):
            store = dict(store)

        if store.get("enabled", 1):
            store_list.append(store)

    if not store_list:
        return [], {}

    all_products = []
    status = {}

    def run(store):
        name = store.get("name", "Unknown Store")

        try:
            items = search_store(
                store,
                q,
                use_cache=True,
                raise_errors=True
            )
            return name, items, None

        except Exception as e:
            return name, [], f"{type(e).__name__}: {e}"[:150]

    executor = ThreadPoolExecutor(max_workers=min(len(store_list), 16))
    futures = {
        executor.submit(run, store): store.get("name", "Unknown Store")
        for store in store_list
    }

    try:
        for future in as_completed(futures, timeout=TOTAL_TIMEOUT):
            name, items, error = future.result()

            all_products.extend(items)
            status[name] = {
                "ok": error is None,
                "count": len(items),
                "error": error or "",
            }

    except FuturesTimeout:
        pass

    # Stores that did not answer in time.
    for future, name in futures.items():
        if name not in status:
            status[name] = {
                "ok": False,
                "count": 0,
                "error": "Timed out",
            }

    # Do not wait for slow stores.
    executor.shutdown(wait=False, cancel_futures=True)

    return all_products, status
