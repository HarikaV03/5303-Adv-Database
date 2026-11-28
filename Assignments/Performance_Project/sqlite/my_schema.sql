-- my_schema.sql -- my schema for the people_products + orders data (04_model Part B)
--
-- Every table here comes from a check in your_turn_checks.sql (P1..O7).
-- Load it with my_load.sql. Run both from engines/01_sqlite/04_model/:
--
--     sqlite3 my_store.db ".read my_schema.sql" ".read my_load.sql"

PRAGMA foreign_keys = ON;

DROP VIEW  IF EXISTS order_lines;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS product_listings;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS sub_categories;
DROP TABLE IF EXISTS categories;
DROP TABLE IF EXISTS cards;
DROP TABLE IF EXISTS people;
DROP TABLE IF EXISTS zipcodes;
DROP TABLE IF EXISTS states;

-- ---------------------------------------------------------------- locations

-- us_zips has 57 state codes (territories too). 6 of them have a blank state
-- name, so state_name can't be NOT NULL.
CREATE TABLE states (
    state_code  TEXT PRIMARY KEY CHECK (length(state_code) = 2),
    state_name  TEXT
);

-- P4: every person's zip is in the lookup with the same state, and
-- P5: city / county / lat / lon all come from the zip. So people only store
-- the zip, and everything else about the place lives here.
-- TEXT, not INTEGER: P6 found 117 people with a zip that starts with 0.
CREATE TABLE zipcodes (
    zipcode     TEXT PRIMARY KEY CHECK (length(zipcode) = 5),
    city        TEXT NOT NULL,
    county      TEXT,
    state_code  TEXT NOT NULL REFERENCES states (state_code),
    count_code  TEXT,
    latitude    REAL,
    longitude   REAL
);

-- -------------------------------------------------------------------- people

-- P1: id is unique, P2: email is unique.
-- No state column (it comes from the zip, P4). No password (P8): it's stored
-- in plain text in the CSV, and a real app would store a hash made by the
-- application, not by a SQL loader.
CREATE TABLE people (
    person_id   INTEGER PRIMARY KEY,
    first_name  TEXT NOT NULL,
    last_name   TEXT NOT NULL,
    email       TEXT NOT NULL UNIQUE,
    gender      TEXT CHECK (gender IN ('Male', 'Female')),
    address     TEXT NOT NULL,
    zipcode     TEXT NOT NULL REFERENCES zipcodes (zipcode)
);

-- P3: no card is shared by two people. Right now everybody has one card, but
-- cards expire (P7: 272 already had), so a person can have more than one over
-- time. That makes it its own table.
-- P8: I don't keep the full number or the CVV. O2 showed orders only need the
-- last 4 digits to match the card on file.
CREATE TABLE cards (
    card_id          INTEGER PRIMARY KEY,
    person_id        INTEGER NOT NULL REFERENCES people (person_id) ON DELETE CASCADE,
    last4            TEXT NOT NULL CHECK (length(last4) = 4),
    expiration_date  TEXT NOT NULL CHECK (expiration_date GLOB '????-??-?? ??:??:??'),
    UNIQUE (person_id, last4)
);

-- ------------------------------------------------------------------ products

-- R6: category is really "Parent - Child" glued into one string, and it's
-- messy ("Food - Frozen", "Food - Frozen Food", "Food - Frozen Foods").
-- I keep the strings as they are, in their own table, so they can be cleaned
-- up later in ONE place instead of on every product.
CREATE TABLE categories (
    category_id  INTEGER PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE
);

-- R5: the same sub_category name shows up under different categories
-- ("Accessories" is under Bicycles, Music, Clothing, Computers), so a
-- sub_category is only unique inside its category.
CREATE TABLE sub_categories (
    sub_category_id  INTEGER PRIMARY KEY,
    category_id      INTEGER NOT NULL REFERENCES categories (category_id),
    name             TEXT NOT NULL,
    UNIQUE (category_id, name)
);

-- R1: 5,000 rows but only 1,759 names. R2 and R3: rows with the same name
-- never disagree on price or category, so they are the same product listed
-- more than once. One row per name here.
CREATE TABLE products (
    product_id       INTEGER PRIMARY KEY,
    name             TEXT NOT NULL UNIQUE,
    sub_category_id  INTEGER NOT NULL REFERENCES sub_categories (sub_category_id),
    description      TEXT,
    price            NUMERIC NOT NULL CHECK (price > 0)
);

-- R4: 1,398 names have different inventory on different rows, so inventory
-- is NOT a fact about the product. It belongs to each listing (think: a
-- warehouse or a supplier lot). listing_id keeps the original id from
-- products.csv so old references still work.
CREATE TABLE product_listings (
    listing_id  INTEGER PRIMARY KEY,
    product_id  INTEGER NOT NULL REFERENCES products (product_id),
    inventory   INTEGER NOT NULL CHECK (inventory >= 0)
);

-- -------------------------------------------------------------------- orders

-- O1: every order has a real person. O2: card_last4 always matches the
-- person's card, so I can turn it into a real card_id.
CREATE TABLE orders (
    order_id    INTEGER PRIMARY KEY,
    person_id   INTEGER NOT NULL REFERENCES people (person_id),
    card_id     INTEGER NOT NULL REFERENCES cards (card_id),
    order_date  TEXT NOT NULL CHECK (order_date GLOB '????-??-?? ??:??:??')
);

-- O6: (order_id, line_no) is unique, so that's the key. (order_id, product_id)
-- was unique too, but using line_no lets the same product show up on two
-- lines later without breaking anything.
-- O5: 497 lines were sold at a different price than the product's price now,
-- so unit_price is stored here (what they paid), same idea as purchases.amount.
-- O7: lines point at the listing they were sold from; the listing points at
-- the real product.
CREATE TABLE order_items (
    order_id    INTEGER NOT NULL REFERENCES orders (order_id) ON DELETE CASCADE,
    line_no     INTEGER NOT NULL CHECK (line_no >= 1),
    listing_id  INTEGER NOT NULL REFERENCES product_listings (listing_id),
    quantity    INTEGER NOT NULL CHECK (quantity > 0),
    unit_price  NUMERIC NOT NULL CHECK (unit_price >= 0),
    PRIMARY KEY (order_id, line_no)
);

-- SQLite doesn't index foreign keys by itself.
CREATE INDEX idx_zipcodes_state        ON zipcodes (state_code);
CREATE INDEX idx_people_zip            ON people (zipcode);
CREATE INDEX idx_cards_person          ON cards (person_id);
CREATE INDEX idx_subcat_category       ON sub_categories (category_id);
CREATE INDEX idx_products_subcat       ON products (sub_category_id);
CREATE INDEX idx_listings_product      ON product_listings (product_id);
CREATE INDEX idx_orders_person         ON orders (person_id);
CREATE INDEX idx_orders_card           ON orders (card_id);
CREATE INDEX idx_order_items_listing   ON order_items (listing_id);

-- Handy view: one row per order line with the real product name.
CREATE VIEW order_lines AS
SELECT o.order_id, o.order_date, o.person_id, i.line_no,
       p.product_id, p.name AS product_name, i.quantity, i.unit_price,
       i.quantity * i.unit_price AS line_total
FROM orders o
JOIN order_items i      ON i.order_id   = o.order_id
JOIN product_listings l ON l.listing_id = i.listing_id
JOIN products p         ON p.product_id = l.product_id;
