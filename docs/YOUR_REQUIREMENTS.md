# Your original requirements (saved from the conversation)

1. Build a website like Smartprix, but for **drones / FPV products**.
2. Search a product (example: **RadioMaster Pocket controller**) and see:
   - which websites sell it,
   - at what price,
   - which stores are **out of stock**.
3. Stores to use instead of Amazon/Flipkart: **robu.in, Quadkart, FPVGuru**, and similar Indian hobby stores.
4. Even when search returns **multiple products**, compare prices and show the **best one**.
5. Everything delivered as a **zip file**, and tell whether a **database connection** exists.

# Build guide given earlier (summary)

Scrapers (one per store) -> Database -> Matching -> API -> Website, refreshed by a scheduler.
- Shopify stores: `/products.json`. WooCommerce: `/wp-json/wc/store/v1/products`. Others: HTML scraping.
- Tables: products/listings, price_history.
- Matching same product across stores: manual mapping for top products + fuzzy matching; keep variants (ELRS vs CC2500) separate.
- Suggested stack for production: PostgreSQL, FastAPI, Next.js + Tailwind, Vercel + Railway/Render.
- Be polite: read robots.txt/ToS, add delays, scrape 2-4 times a day, link back to the store, ask stores for a feed or affiliate deal.
- Roadmap: 1) scrape 3 stores -> 2) DB + schedule -> 3) matching + API -> 4) frontend + deploy -> 5) alerts, price history, affiliates.
