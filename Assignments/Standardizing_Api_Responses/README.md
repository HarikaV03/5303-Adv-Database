# A03 - Standardizing API Responses

I used my A04 store app (`api.py` + `static/index.html`) as the starting point, since it
already had all the endpoints from the table in Part 4. The difference now is that **every
response has the same shape**, errors included, and `/api/products` has `offset` paging.

```json
{
  "response_code": 200,
  "error_response": null,
  "data": [ ... ],
  "total_size": 10,
  "size": 3,
  "offset": 3,
  "limit": 3
}
```

## Files

| File | What's in it |
| --- | --- |
| `responses.py` | `api_response()` that builds the shape, and `error_json()` for errors |
| `api.py` | the store api and the 3 error handlers. every route returns `api_response(...)`, products has `offset` |
| `static/index.html` | the page, now reads `.data` and has Previous/Next buttons |
| `tests/test_api.py` | 19 pytest tests against my dev database |
| `evidence/pytest_output.txt` | the test run (19 passed) |
| `evidence/http_examples.md` | real responses for each case (made by `evidence/make_http_examples.py`) |
| `evidence/page_*.png` | the page using the new format (paging + a purchase) |

## How to run

Same database setup as A04 (`noidx_10k_dev` in Mongo, Redis running), then:

```bash
cd Assignments/Standardizing_Api_Responses
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -v                    # the tests
python evidence/make_http_examples.py  # the example responses
python api.py                          # the page at http://127.0.0.1:8080
```

## My response design

`responses.py` has one function:

```python
def api_response(data=None, *, response_code=200, error_response=None,
                 total_size=None, offset=None, limit=None):
```

An endpoint just does its query and hands the result over, like
`return api_response(results, total_size=total, offset=offset, limit=limit)`.

- `size` is worked out inside the function from `data` (a list gives its length, one
  dict gives 1, `None` gives 0), so it can never disagree with what was actually sent.
- `total_size` has to come from the endpoint, because only the endpoint knows how many
  records matched before paging. For one dict it defaults to 1.
- Everything after the `*` has to be passed by name, so a typo like `total_szie=` is an
  error right away instead of silently being ignored (the tip from `response_example.md`).

For errors, `api.py` registers 3 FastAPI exception handlers (`@app.exception_handler`) that
all call `error_json()` from `responses.py`, which uses `api_response()` with `data=None`:

- `HTTPException`: all my own 404/409/400s, and FastAPI's own (like 405). It keeps the
  real status code and puts the `detail` text in `error_response.message`.
- `RequestValidationError`: the 422s for bad query params and bad bodies. FastAPI still does
  all the validation; the handler only changes what the error looks like. Each problem goes
  in `error_response.details` with its `loc` (like `["query","limit"]`), so the page can still
  put the message under the right field.
- `Exception`: anything that crashes becomes a 500 with "Something went wrong on the
  server". No traceback, no connection string.

So my routes still just `raise HTTPException(404, ...)` like before, and the handler turns it
into the standard shape.

## Pagination

`GET /api/products?q=lamp&limit=5&offset=10`

- `limit` defaults to 100 and must be 1-100, `offset` defaults to 0 and must be 0 or more.
  Anything else (0, 101, -1, "abc") is a 422.
- The count and the page are built from the **same** `query` dict, so `total_size` always
  matches the search:
  ```python
  total = db.products.count_documents(query)
  docs = db.products.find(query).sort(SORTS[sort]).skip(offset).limit(limit)
  ```
- `skip` and `limit` run inside MongoDB, so the API never pulls every product into Python.
- Every sort ends with `_id`, which is unique, so the order is always the same. I added this
  because sorting by price alone could put two $10 products in a different order each time,
  and then one could show up on 2 pages and the other on none. One of my tests walks through
  all the "lamp" pages 3 at a time and checks every product shows up exactly once.
- `offset` is part of the Redis cache key too, otherwise page 2 would come back from the
  cache as page 1.

## Changes to the client (index.html)

Changing the response shape broke my A04 page at first, because it expected a bare array.
What I changed:

- `request()` in the page now returns `reply.data` as the result and keeps the whole reply
  for the paging info. Since every fetch in the page goes through `request()`, that one change
  covered all the endpoints.
- Errors are read from `error_response.message`, and the field errors for the register form
  come from `error_response.details` (they used to be in FastAPI's `detail`).
- The product list says "Showing 26-50 of 100 products" using `total_size`, and has
  Previous/Next buttons that change `offset` by 25. Changing the search or a filter goes
  back to page 1.

A bug I made on the way: in `request()` I named the reply variable `body`, but `body` was
already the name of the parameter for the data being sent. That's a syntax error, so the
whole script died and the page loaded with an empty customer list and no products. The
server log only showed `GET /`, which is how I figured out the JavaScript never got to make
a request. I renamed it to `reply`.

## Questions

**Why a function and not a class or Pydantic model?** The response is just a dict with 7 keys,
and the only logic is working out `size`. A class would be the same thing with more code, and a
Pydantic model would need generics to handle `data` being a list, a dict or `None`. A function
with keyword-only arguments was the simplest thing that does the job.

**How does it avoid repeated code?** The 7 field names are only written once, in
`api_response()`. Endpoints pass in their data and paging numbers, and errors never build the
dict at all. They just raise, and the handlers call the same function. Adding a new endpoint
means one `return api_response(...)` line.

**What's the difference between `total_size` and `size`?** `total_size` is how many records
match the search in the whole database. `size` is how many are in this response. Searching
"lamp" with `limit=3&offset=3` gives `total_size: 10` and `size: 3`. On the last page `size`
can be smaller than `limit`, and past the end it's 0.

**What happens when offset is past the end?** You get a normal 200 with `data: []` and
`size: 0`. `total_size` still says how many matched (10 for lamp), so the client can tell it
went too far. It's not an error, because the search itself was valid, there's just nothing left
on that page.

**What would change for PostgreSQL?** `responses.py` wouldn't change at all, since it only sees
plain Python lists and dicts and never touches the database. In `api.py` only the query lines
would change: `count_documents` becomes `SELECT count(*) ... WHERE ...`,
`find().sort().skip().limit()` becomes `ORDER BY ... LIMIT %s OFFSET %s`, the regex search would
be `ILIKE` or `~*`, and the 404 checks would look at whether a row came back instead of a document.
The rule about using the same WHERE for the count and the page would still apply.

## Testing

All 19 tests pass, see [evidence/pytest_output.txt](evidence/pytest_output.txt). They cover
everything in the Part 6 table:

| Test | Result |
| --- | --- |
| Retrieve products | standard shape, `limit` 100 and `offset` 0 by default, `total_size` = all 100 products |
| `limit=5` | 5 records, `size` 5 |
| `offset=5` | matches records 6-10 of the unpaged list |
| Search "lamp" | `total_size` equals Mongo's own count for the same regex (10) |
| Past the end | `data: []`, `size: 0`, still 200 |
| One product | `data` is a dict, `size` and `total_size` are 1 |
| Missing product | 404 "Product 999999 not found" |
| Bad pagination | 422 for `limit=0`, `limit=101`, `offset=-1`, `limit=abc`, and `sort=cards.card_number` |
| Create a customer | 201 with the new customer in `data` |
| Same email again | 409 "A customer with email ... already exists" |

I also tested that a bad body (zipcode "abc") is a 422 with `zipcode` in the details, that a
purchase still returns 201 with the receipt, and that every response's `response_code`
matches the real HTTP status. The actual JSON for each case is in
[evidence/http_examples.md](evidence/http_examples.md).

I checked the page by hand too. The customer list and the products load, Next/Previous
move through the 4 pages (the cache key now ends in `offset=50` on page 3), and buying
something still gives the receipt.

![paging on the page](evidence/page_paging.png)

![a purchase still works](evidence/page_purchase.png)
