# DronePriceHub

Smartprix-style price comparison for drone / FPV parts. Searches many stores live, cheapest first.

## Run
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload      # open http://127.0.0.1:8000
```
1. Open /signup and create an account. **The first account becomes the admin.**
2. Search e.g. "radiomaster pocket". Sort by price (default), most stores, or name; tick "In stock only".

## Pages
- `/` search and compare  - `/signup`, `/login` accounts (save searches)  - `/admin` (admin only) manage stores and API keys

## Add stores and API keys (no code needed)
Open **Stores** (top right when signed in as admin):
- Shopify / WooCommerce / auto-detect: enter the website URL. API key is optional.
- Any store that gives you a JSON API + key: choose "Custom API", set the URL with `{q}` where the search word goes,
  paste the key and header name (e.g. `X-API-Key`; leave blank to send `Authorization: Bearer <key>`),
  and map the fields, for example:
  `{"results_path":"data.items","title":"name","price":"price","in_stock":"available","url":"link","image":"image"}`
- Press **Test** on any store to check it works. Keys are stored on the server and never shown again (only the last 4 characters).

## Files
- `app/main.py` routes, accounts, admin API  - `app/auth.py` passwords + sessions  - `app/live_search.py` multi-store search
- `app/matcher.py` groups products, picks lowest price, sorting  - `app/db.py` SQLite (`data/droneprice.db`, auto-created)
- `static/` the website pages  - `stores.json` starting stores, loaded once on first run

## Before going public
Serve over HTTPS and set `secure=True` on the cookie in `app/main.py`; add email verification and password reset;
move from SQLite to PostgreSQL if you expect many users; check each store's terms and ask for affiliate/feed deals.
