# A04 web api project
# started from the lesson 14 api.py and added the activities + stock and monthly_sales bonus.
# bonus: every route returns the A03 standard shape through api_response() (in responses.py)
# and /api/products has offset paging.
# run: python api.py  then go to http://127.0.0.1:8080

import json
import os
import random
import re
import time
from urllib.parse import quote
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Literal

import redis
import uvicorn
from bson import Decimal128
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from pymongo import MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from responses import api_response, error_json

HERE = Path(__file__).parent

# connect once when the server starts

client = MongoClient(os.getenv("MONGO_URL", "mongodb://localhost:27017"),
                     serverSelectionTimeoutMS=3000)
db = client[os.getenv("MONGO_DB", "noidx_10k_dev")]

# short timeouts so if redis is down the page doesnt hang
cache = redis.Redis.from_url(
    os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    decode_responses=True,
    socket_connect_timeout=0.3,
    socket_timeout=0.3,
)
CACHE_SECONDS = int(os.getenv("CACHE_SECONDS", "30"))

# starting stock for the bonus
STARTING_STOCK = int(os.getenv("STARTING_STOCK", "20"))

app = FastAPI(title="A04 Store")


# errors come back in the standard shape too. fastapi still does all the validation,
# these handlers only change what the error looks like.

# every HTTPException (my 404/409/400 ones, and fastapi's own like 405)
@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return error_json(exc.status_code, str(exc.detail), headers=getattr(exc, "headers", None))


# bad query params or a bad body (the 422s)
@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    details = []
    for e in exc.errors():
        # loc is like ("query", "limit") or ("body", "zipcode"), the page uses it to find the field
        details.append({"loc": [str(part) for part in e["loc"]], "type": e["type"], "msg": e["msg"]})
    parts = [f"{d['loc'][-1]}: {d['msg']}" for d in details]
    return error_json(422, "Invalid request. " + "; ".join(parts), details)


# anything that crashed. dont send the traceback or connection info, just a plain message
@app.exception_handler(Exception)
async def server_error(request: Request, exc: Exception):
    return error_json(500, "Something went wrong on the server")


# redis helpers, if redis breaks just keep going without the cache

def cache_get(key):
    try:
        return cache.get(key)
    except redis.RedisError:
        return None


def cache_set(key, value):
    try:
        cache.set(key, value, ex=CACHE_SECONDS)   # expires after CACHE_SECONDS
    except redis.RedisError:
        pass


def products_version():
    """Part of every product cache key. Bumping it makes every cached search stale at once."""
    try:
        return cache.get("products:version") or "0"
    except redis.RedisError:
        return None   # redis is down


def invalidate_product_searches():
    try:
        cache.incr("products:version")
    except redis.RedisError:
        pass


# new ids from the counters collection

def ensure_counter(name, current_max):
    db.counters.update_one({"_id": name}, {"$setOnInsert": {"seq": current_max}}, upsert=True)


def next_id(name, count=1):
    """Reserve `count` ids in one atomic step and return the first one."""
    counter = db.counters.find_one_and_update(
        {"_id": name}, {"$inc": {"seq": count}}, return_document=ReturnDocument.AFTER
    )
    return counter["seq"] - count + 1


def setup_database():
    # noidx_10k only has purchase_id in counters so i add customer and card ones
    last_customer = db.customers.find_one({}, {"_id": 1}, sort=[("_id", -1)])
    ensure_counter("customer_id", last_customer["_id"] if last_customer else 0)
    top_card = next(db.customers.aggregate([
        {"$unwind": "$cards"},
        {"$group": {"_id": None, "max": {"$max": "$cards.card_id"}}},
    ]), None)
    ensure_counter("card_id", top_card["max"] if top_card else 0)
    last_purchase = db.purchases.find_one({}, {"_id": 1}, sort=[("_id", -1)])
    ensure_counter("purchase_id", last_purchase["_id"] if last_purchase else 0)

    # bonus - products dont have stock so give them some (only the first time)
    db.products.update_many({"stock": {"$exists": False}}, {"$set": {"stock": STARTING_STOCK}})


setup_database()


# request models

class NewCustomer(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)   # strips spaces

    first_name: str = Field(min_length=1, max_length=40)
    last_name: str = Field(min_length=1, max_length=40)
    email: str = Field(max_length=100, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    address: str = Field(min_length=1, max_length=100)
    zipcode: str = Field(pattern=r"^\d{5}$")
    state_code: str = Field(pattern=r"^[A-Z]{2}$")
    card_type: Literal["americanexpress", "discover", "mastercard", "visa"]
    card_number: str = Field(pattern=r"^\d{16}$")


class PriceChange(BaseModel):
    price: Decimal = Field(gt=0, max_digits=8, decimal_places=2)


# only ids and quantity, no price (server figures that out)
class NewPurchase(BaseModel):
    customer_id: int
    card_id: int
    product_id: int
    quantity: int = Field(ge=1, le=10)


# mongo docs -> json

def full_name(doc):
    return f"{doc['first_name']} {doc['last_name']}"


def customer_out(doc):
    return {"id": doc["_id"], "name": full_name(doc)}


def customer_detail_out(doc):
    # only send last 4 of the card
    return {
        **customer_out(doc),
        "email": doc["email"],
        "state_code": doc["state_code"],
        "cards": [
            {"card_id": c["card_id"], "card_type": c["card_type"], "last4": c["card_number"][-4:]}
            for c in doc["cards"]
        ],
    }


def product_out(doc):
    return {"id": doc["_id"], "name": doc["product_name"], "price": str(doc["unit_price"])}


def purchase_out(doc):
    return {
        "id": doc["_id"],
        "product_name": doc["product_name"],
        "amount": str(doc["amount"]),
        "department": doc["department"],
        "purchase_date": doc["purchase_date"].date().isoformat(),   # "2026-04-30"
    }


# routes

@app.get("/")
def page():
    # only serve index.html not the whole folder
    return FileResponse(HERE / "static" / "index.html")


@app.get("/api/customers")
def get_customers():
    # sort by first then last name since thats how they show up
    docs = list(db.customers.find({}, {"first_name": 1, "last_name": 1})
                .sort([("first_name", 1), ("last_name", 1), ("_id", 1)]))

    # A1 - some customers have the same name so add the id to those
    counts = {}
    for doc in docs:
        counts[full_name(doc)] = counts.get(full_name(doc), 0) + 1
    out = []
    for doc in docs:
        item = customer_out(doc)
        if counts[item["name"]] > 1:
            item["name"] = f"{item['name']} (#{doc['_id']})"
        out.append(item)
    return api_response(out, total_size=len(out))   # no paging here, so total = everything


def header_safe(text):
    # headers break on stuff like emojis so encode it
    return quote(text, safe=":=/(),.-_ ")


# allowed sorts. _id is always last so the order is the same every time (paging needs that,
# otherwise a product could show up on two pages or none)
SORTS = {
    "name": [("product_name", 1), ("_id", 1)],
    "name_desc": [("product_name", -1), ("_id", -1)],          # A6
    "price_asc": [("unit_price", 1), ("product_name", 1), ("_id", 1)],
    "price_desc": [("unit_price", -1), ("product_name", 1), ("_id", 1)],
}


@app.get("/api/products")
def get_products(
    response: Response,
    q: str = Query(default="", max_length=50),
    whole: bool = False,                                        # A4
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    sort: Literal["name", "name_desc", "price_asc", "price_desc"] = "name",   # anything else is a 422
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),                       # A03 paging
    slow: bool = False,       # for testing slow network (lesson 12)
):
    if slow:
        time.sleep(random.uniform(0.1, 2.0))

    # page checks this too (A7) but someone could call the api directly
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=422, detail="Min price can't be more than max price")

    term = q.strip()

    # check redis first, key has all the params
    version = products_version()
    key = (f"products:v{version}:q={term.lower()}:whole={whole}:min={min_price}"
           f":max={max_price}:sort={sort}:limit={limit}:offset={offset}")

    if version is not None:
        cached = cache_get(key)
        if cached is not None:
            response.headers["X-Cache"] = "HIT"
            response.headers["X-Cache-Key"] = header_safe(key)   # A8
            cached = json.loads(cached)
            return api_response(cached["data"], total_size=cached["total_size"], offset=offset, limit=limit)

    # miss so go to mongo
    query = {}
    if term:
        pattern = re.escape(term)          # so people cant send regex
        if whole:
            pattern = rf"\b{pattern}\b"    # A4 whole word
        query["product_name"] = {"$regex": pattern, "$options": "i"}

    price = {}
    if min_price is not None:
        price["$gte"] = Decimal128(min_price)
    if max_price is not None:
        price["$lte"] = Decimal128(max_price)
    if price:
        query["unit_price"] = price

    # the count and the page use the SAME query. skip/limit happen in mongo, not in python
    total = db.products.count_documents(query)
    docs = (db.products.find(query, {"product_name": 1, "unit_price": 1})
            .sort(SORTS[sort]).skip(offset).limit(limit))
    results = [product_out(doc) for doc in docs]

    # save in redis
    if version is None:
        response.headers["X-Cache"] = "OFF"
        response.headers["X-Cache-Key"] = "(none, Redis is off)"
    else:
        cache_set(key, json.dumps({"data": results, "total_size": total}))
        response.headers["X-Cache"] = "MISS"
        response.headers["X-Cache-Key"] = header_safe(key)
    # if offset is past the end, results is just [] and thats still a 200
    return api_response(results, total_size=total, offset=offset, limit=limit)


# not cached so the price is always current
@app.get("/api/products/{product_id}")
def get_product(product_id: int):
    doc = db.products.find_one({"_id": product_id})
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")
    product = product_out(doc)
    product["times_purchased"] = db.purchases.count_documents({"product_id": product_id})
    product["stock"] = doc.get("stock")
    return api_response(product)


# change price + clear cached searches
@app.patch("/api/products/{product_id}/price")
def change_price(product_id: int, change: PriceChange):
    result = db.products.update_one({"_id": product_id},
                                    {"$set": {"unit_price": Decimal128(change.price)}})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")
    invalidate_product_searches()
    return api_response(product_out(db.products.find_one({"_id": product_id})))


@app.get("/api/customers/{customer_id}")
def get_customer(customer_id: int):
    doc = db.customers.find_one({"_id": customer_id})
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Customer {customer_id} not found")
    return api_response(customer_detail_out(doc))


@app.get("/api/customers/{customer_id}/purchases")
def get_customer_purchases(customer_id: int):
    # 404 if no customer, [] if they just havent bought anything
    if db.customers.find_one({"_id": customer_id}, {"_id": 1}) is None:
        raise HTTPException(status_code=404, detail=f"Customer {customer_id} not found")
    # still only the 10 newest like before, but total_size says how many they have overall
    total = db.purchases.count_documents({"customer_id": customer_id})
    docs = (db.purchases.find({"customer_id": customer_id})
            .sort([("purchase_date", -1), ("_id", -1)])     # newest first
            .limit(10))
    return api_response([purchase_out(doc) for doc in docs], total_size=total, offset=0, limit=10)


@app.post("/api/customers", status_code=201)
def create_customer(new: NewCustomer):
    email = new.email.lower()
    if db.customers.find_one({"email": email}, {"_id": 1}):
        raise HTTPException(status_code=409, detail=f"A customer with email {email} already exists")

    doc = {
        "_id": next_id("customer_id"),
        "first_name": new.first_name,
        "last_name": new.last_name,
        "email": email,
        "address": new.address,
        "zipcode": new.zipcode,
        "state_code": new.state_code,
        "cards": [{"card_id": next_id("card_id"), "card_type": new.card_type,
                   "card_number": new.card_number}],
    }
    try:
        db.customers.insert_one(doc)
    except DuplicateKeyError as err:
        # in case two requests come in at the same time
        field = "card number" if "card_number" in str(err) else "email"
        raise HTTPException(status_code=409, detail=f"That {field} is already registered")
    return api_response(customer_out(doc), response_code=201)


CARD_NAMES = {"visa": "Visa", "mastercard": "Mastercard", "americanexpress": "American Express", "discover": "Discover"}


@app.post("/api/purchases", status_code=201)
def create_purchase(new: NewPurchase):
    # make sure customer, card and product exist
    customer = db.customers.find_one({"_id": new.customer_id})
    if customer is None:
        raise HTTPException(status_code=404, detail=f"Customer {new.customer_id} not found")

    card = next((c for c in customer["cards"] if c["card_id"] == new.card_id), None)
    if card is None:
        raise HTTPException(status_code=400, detail=f"Card {new.card_id} does not belong to this customer")

    product = db.products.find_one({"_id": new.product_id})
    if product is None:
        raise HTTPException(status_code=404, detail=f"Product {new.product_id} not found")

    # bonus - check and take stock in one update so two people cant both buy the last one
    after = db.products.find_one_and_update(
        {"_id": new.product_id, "stock": {"$gte": new.quantity}},
        {"$inc": {"stock": -new.quantity}},
        projection={"stock": 1},
        return_document=ReturnDocument.AFTER,
    )
    if after is None:
        left = db.products.find_one({"_id": new.product_id}, {"stock": 1}).get("stock", 0)
        raise HTTPException(status_code=409,
                            detail=f"Only {left} left in stock, you asked for {new.quantity}")

    # price comes from the db not the request
    unit_price = product["unit_price"].to_decimal()
    total = unit_price * new.quantity

    # products dont have a department so use the one from its last sale
    last_sale = db.purchases.find_one({"product_id": new.product_id}, {"department": 1},
                                      sort=[("purchase_date", -1)])
    department = last_sale["department"] if last_sale else "General"

    # one purchase doc per item like the existing data
    first_id = next_id("purchase_id", new.quantity)
    now = datetime.now(timezone.utc)
    docs = [
        {
            "_id": first_id + i,
            "customer_id": customer["_id"],
            "card_id": card["card_id"],
            "product_id": product["_id"],
            "department": department,
            "amount": Decimal128(unit_price),        # price when bought
            "purchase_date": now,
            "product_name": product["product_name"],
            "state_code": customer["state_code"],
            "card_type": card["card_type"],
        }
        for i in range(new.quantity)
    ]
    db.purchases.insert_many(docs)

    # bonus - update monthly_sales
    db.monthly_sales.update_one(
        {"month": now.strftime("%Y-%m"), "state_code": customer["state_code"], "department": department},
        {"$inc": {"num_purchases": new.quantity, "revenue": Decimal128(total)}},
        upsert=True,
    )

    return api_response({
        "purchase_ids": [doc["_id"] for doc in docs],
        "customer_name": full_name(customer),
        "card": f"{CARD_NAMES.get(card['card_type'], card['card_type'].title())} ending {card['card_number'][-4:]}",
        "product_name": product["product_name"],
        "quantity": new.quantity,
        "unit_price": str(unit_price),
        "total": str(total),
        "stock_left": after["stock"],
        "purchase_date": now.isoformat(),
    }, response_code=201)


if __name__ == "__main__":
    uvicorn.run("api:app", host="127.0.0.1", port=8080, reload=True)
