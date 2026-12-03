# A04 - Web API Project: Store Counter

A one-page store app. You pick a customer and a card, search for a product, and record
a purchase. The page is `static/index.html` (Alpine + Tailwind from a CDN) and everything
it calls is in `api.py` (FastAPI + MongoDB, with Redis caching the product searches).

I started from the lesson 14 code and added the activities (A1-A8), the UI/UX fixes
from section 5, and two bonus items: **stock** that can't be oversold, and keeping
**monthly_sales** up to date when a purchase is made.

## How to run it

I ran everything on my Mac.

**1. Build the Mongo database** (the same `build_mongo.py` from the performance project,
it reads the SQLite files):

```bash
cd ~/5303-Database-Field-Guide/assignments/performance_project/engines/04_mongodb/05_load
DATA_DIR=~/5303_data/sqlite python3 build_mongo.py --sizes 10k
```

**2. Make a dev copy** so my test purchases don't touch the real one:

```bash
mongosh noidx_10k --eval 'db.getCollectionNames().forEach(c => db[c].aggregate([{ $out: { db: "noidx_10k_dev", coll: c } }]))'
```

**3. Start Redis:**

```bash
brew services start redis
```

**4. Install and run the API:**

```bash
cd Assignments/Web_Api_Project
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export MONGO_DB=noidx_10k_dev      # the rest of .env.example are the defaults
python api.py
```

Then open http://127.0.0.1:8080. On the first start the API creates the `counters` for
customer and card ids and gives every product `stock: 20`.

## Checklist

**The 10 features**

- [x] `GET /` serves the page
- [x] `GET /api/customers`: every customer as `{id, name}`, sorted by first then last name
- [x] `GET /api/customers/{id}`: name, email, state and cards (only the last 4 digits), 404 if missing
- [x] `GET /api/customers/{id}/purchases`: 10 most recent, newest first with `_id` as tie-breaker, 404 for an unknown customer but `[]` for one with no purchases
- [x] `GET /api/products`: `q`, `min_price`, `max_price`, `sort`, `limit`, `whole`, 422 on bad input, `X-Cache` header
- [x] `GET /api/products/{id}`: name, price, times purchased (and stock), never cached
- [x] `POST /api/customers`: 201, 409 for a duplicate email, ids from `counters` with `find_one_and_update`
- [x] `POST /api/purchases`: 201 with a receipt, only takes ids + quantity 1-10, the server sets the price, 404 for unknown ids, 400 for someone else's card
- [x] `PATCH /api/products/{id}/price`: changes the price and invalidates cached searches
- [x] Money is `Decimal128` in Mongo, `Decimal` in Python, a string in JSON and integer cents in the browser

**Activities**

- [x] **A1** Duplicate names: if two customers have the same name, the dropdown shows `Jane Smith (#12)` and `Jane Smith (#480)`. Names that are unique stay plain.
- [x] **A2** The history table has a total row for the listed purchases.
- [x] **A3** Validation errors are sentences with the field's label, like "ZIP code has the wrong format", shown under that field instead of the raw 422 JSON.
- [x] **A4** "Whole words only" checkbox sends `whole=true`, and the API wraps the escaped term in `\b...\b`. So "lamp" no longer matches "Clamp".
- [x] **A5** "Under $100" button sets max price to 100 and searches.
- [x] **A6** Sort by name Z-A (`name_desc`).
- [x] **A7** If min is more than max the page says so and doesn't send a request (the API also gives a 422 if you call it directly).
- [x] **A8** The page shows the Redis cache key the search used (`X-Cache-Key` header).

**Bonus**

- [x] Stock (+4): every product has `stock`. A purchase takes it with one conditional
  `find_one_and_update({_id, stock: {$gte: qty}}, {$inc: {stock: -qty}})`, so two people
  buying the last one can't both win. The loser gets a 409 "Only 0 left in stock".
- [x] monthly_sales (+3): each purchase does an `$inc` with `upsert=True` on
  `{month, state_code, department}`.
- [x] A03 response format (+3): after finishing A03 I brought the same `responses.py` over.
  Every route now returns `{response_code, error_response, data, total_size, size, offset, limit}`,
  errors too (404/409/422 all have the same shape, with the real status code). Products also got
  `offset` paging, so the page says "Showing 26-50 of 100 products" and has Previous/Next buttons.
  The page reads `.data` from every reply now. The details are in the
  [A03 README](../Standardizing_Api_Responses/README.md). (The screenshots below are from before this
  change, so they don't show the Previous/Next buttons, but everything else looks the same.)

## UX notes

### Three decisions, before and after

1. **Errors next to the field.** Before: the register form put the whole 422 response in
   one red line, like `[{"type":"string_pattern_mismatch","loc":["body","zipcode"]...`.
   After: each problem shows under its own field ("ZIP code has the wrong format"), the
   field gets a red border and `aria-invalid`, and what you typed stays in the form.
2. **A summary next to the button.** Before: the purchase button was at the bottom and you
   had to scroll up to remember who and what you picked. After: a summary box right next to
   it shows the customer, card, product, quantity and estimated total, and the button
   tells you what's missing ("Choose a card.") instead of just being grey.
3. **Developer stuff out of the way.** Before: the price change form sat in the middle of
   the shop like it was part of buying something. After: it's in a closed "Developer tools"
   section at the bottom, together with the slow network switch.

Other small things: one clear focus ring for keyboard users, Esc clears the search, a
"Filters" row with a Reset button, the cache status has text and an icon so it isn't just
color, and all money goes through `Intl.NumberFormat` so it looks like `$1,234.50`.

### Walkthrough results

| Test | What I did | What happened |
| --- | --- | --- |
| Keyboard only | Clicked the address bar once, then only used Tab, arrows, Space and Enter to pick a customer and card, search "lamp", pick Premium Lamp 19 and place the purchase | Worked. The blue focus ring was always visible (you can see it on the Place purchase button) and I got the receipt |
| Phone width (375px) | Chrome DevTools phone view, iPhone SE (375 x 667) | Everything goes to one column, nothing cut off, no sideways scrolling. The cache badge wraps to 2 lines but still fits |
| Slow network | Turned on "Simulate a slow network" in Developer tools and typed "lamp" one letter at a time | "Searching..." showed while waiting, and the final list was lamps, not the late answer for "la" or "lam" |
| API stopped | Ctrl+C on api.py, then searched "mixer" without reloading | Red message: "Search failed. Can't reach the server. Check that api.py is running, then try again." |
| Redis stopped | `brew services stop redis`, then searched "kettle" | Badge turned grey: "Cache OFF: Redis is down, using MongoDB", cache key says "(none, Redis is off)", and all 6 kettles still showed |
| Bad input | Register form with "Skip browser validation" on and a ZIP of "huss" | Red box on the ZIP field with "ZIP code has the wrong format", and everything I typed stayed in the form |

Things I found while testing and fixed:
- Some cards in the data are types I didn't expect (like "laser") and they showed in lowercase, "laser ending 0091". Now every card type is capitalized.
- When the API was stopped, the old cache badge and cache key from the search before stayed on screen, which made it look like that search worked. Now they get cleared when a search fails.
- The console had a 404 for favicon.ico, so I added an empty one.

### Lighthouse

Desktop, in a Chrome Guest window (my school Chrome profile has DevTools blocked):
**Accessibility 100, Best Practices 96.** The 4 points off Best Practices are from the
console warning that the Tailwind browser build "should not be used in production",
which is expected since we load Tailwind from the CDN like the lessons do.

### One thing I'd improve next

The customer dropdown has 500+ names in it, which is a lot to scroll on a phone. I'd
change it to a search box that suggests customers as you type (the same debounce +
out-of-order protection the product search already has).

## Checkpoint answers

**Lesson 06: what does the browser do and what does the server do?** The browser only
shows things and collects what the user picks. The server is the one that talks to the
database, checks the input, and decides prices. The browser can't be trusted because
anyone can open dev tools and change what it sends, so anything that matters (the price,
whose card it is) gets checked on the server.

**Lesson 08: why clear the old data first when you pick a new customer?** If I load the
new customer without clearing, the old customer's cards and history stay on screen until
the new response comes back. On a slow connection you could pick a card that belongs to
the wrong person. Clearing first means you see "Loading…" instead of wrong data.

**Lesson 09: why isn't browser validation enough?** Because the browser can be skipped.
Someone can turn it off, use curl, or edit the HTML. I added a "Skip browser validation"
checkbox to prove it: with it on, the form still gets stopped, but by the API's 422.
The browser checks are just for faster feedback, the server checks are the real ones.

**Lesson 10: two buyers, one item left.** If the code reads the stock, checks it, then
writes it back, both requests can read "1" before either writes, and both buy it. My
version does the check and the decrement in one `find_one_and_update` with
`stock: {$gte: qty}` in the filter. Mongo does that atomically on the document, so only
one of them matches, and the other gets nothing back and a 409.

**Lesson 12: how can an old response win?** Searches don't come back in the order you
sent them. If "la" takes 2 seconds and "lamp" takes 0.1, the "la" results land last and
overwrite the right ones. I fixed it two ways: every new search aborts the old one with
an `AbortController`, and each search has a number, so if a response isn't from the
newest search it gets ignored.

**Lesson 13: why validate sort?** If the API took any field name for sort, someone could
send `sort=cards.card_number` and learn things from the order (or sort on a field with no
index and slow the server down). So `sort` is a `Literal` of my 4 options and anything
else is a 422. Same idea for the search text: it goes through `re.escape` so it can't be
used as a regex.

**Lesson 14: expiration vs invalidation.** Expiration means the cached search dies after
`CACHE_SECONDS` no matter what, so data can be stale for up to that long. Invalidation
means I throw it away right when the data changes. I do both: searches expire after 30s,
and changing a price bumps `products:version`, which is part of every key, so all the old
searches are skipped right away and the next one is a MISS.

## Screenshots

**Desktop**

![desktop](screenshots/desktop.png)

**Phone width (375px)**

![phone](screenshots/phone.png)

**An error (bad ZIP with browser validation skipped)**

![error](screenshots/error.png)

**A receipt**

![receipt](screenshots/receipt.png)

**Lighthouse**

![lighthouse](screenshots/lighthouse.png)

**Redis stopped (walkthrough)**

![redis stopped](screenshots/redis_off.png)

**API stopped (walkthrough)**

![api stopped](screenshots/api_down.png)
