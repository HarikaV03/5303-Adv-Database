-- my_load.sql -- loads people_products + orders into my_schema.sql
-- Adapted from engines/01_sqlite/05_load/load_classroom.sql:
-- stage everything as TEXT, fill parents first, then children, drop staging.
--
-- Run from engines/01_sqlite/04_model/ (the .import paths are relative):
--
--     sqlite3 my_store.db ".read my_schema.sql" ".read my_load.sql"

PRAGMA foreign_keys = ON;

-- A-B. Staging: every column TEXT so nothing gets changed on the way in
--      (zips like 01114 stay 01114).
DROP TABLE IF EXISTS raw_people;
DROP TABLE IF EXISTS raw_products;
DROP TABLE IF EXISTS raw_zips;
DROP TABLE IF EXISTS raw_orders;
DROP TABLE IF EXISTS raw_order_items;

CREATE TABLE raw_people (
    id TEXT, fname TEXT, lname TEXT, credit_card TEXT, expiration_date TEXT,
    cvv TEXT, email TEXT, gender TEXT, password TEXT, address TEXT,
    state TEXT, zip TEXT
);
CREATE TABLE raw_products (
    id TEXT, name TEXT, category TEXT, sub_category TEXT, description TEXT,
    price TEXT, inventory TEXT
);
CREATE TABLE raw_zips (
    zip TEXT, city TEXT, state TEXT, state_abbr TEXT, county TEXT,
    count_code TEXT, latitude TEXT, longitude TEXT
);
CREATE TABLE raw_orders (
    order_id TEXT, person_id TEXT, order_date TEXT, card_last4 TEXT
);
CREATE TABLE raw_order_items (
    order_id TEXT, line_no TEXT, product_id TEXT, quantity TEXT, unit_price TEXT
);

.mode csv
.import --skip 1 ../../../datasets/people_products/people.csv            raw_people
.import --skip 1 ../../../datasets/people_products/products.csv          raw_products
.import --skip 1 ../../../datasets/people_products/us_zips.csv           raw_zips
.import --skip 1 ../../../datasets/people_products/generated/classroom/orders.csv      raw_orders
.import --skip 1 ../../../datasets/people_products/generated/classroom/order_items.csv raw_order_items

BEGIN;

-- C. Parents: states, then zipcodes.
--    A state code can appear with a blank name, so keep the longest name we see.
INSERT INTO states (state_code, state_name)
SELECT state_abbr, NULLIF(max(state), '')
FROM raw_zips
GROUP BY state_abbr;

INSERT INTO zipcodes (zipcode, city, county, state_code, count_code, latitude, longitude)
SELECT zip, city, NULLIF(county, ''), state_abbr, NULLIF(count_code, ''),
       CAST(NULLIF(latitude, '') AS REAL), CAST(NULLIF(longitude, '') AS REAL)
FROM raw_zips;

-- D. People (state is left out on purpose: it comes from the zip).
INSERT INTO people (person_id, first_name, last_name, email, gender, address, zipcode)
SELECT CAST(id AS INTEGER), fname, lname, email, gender, address, zip
FROM raw_people;

-- E. Cards: one per person in this data. Only the last 4 digits are kept.
INSERT INTO cards (person_id, last4, expiration_date)
SELECT CAST(id AS INTEGER), substr(credit_card, -4), expiration_date
FROM raw_people;

-- F. Categories and sub_categories, exactly as spelled in the file.
INSERT INTO categories (name)
SELECT DISTINCT category FROM raw_products ORDER BY category;

INSERT INTO sub_categories (category_id, name)
SELECT DISTINCT c.category_id, r.sub_category
FROM raw_products r
JOIN categories c ON c.name = r.category
ORDER BY c.category_id, r.sub_category;

-- G. Products: one row per name (R1-R3). The lowest original id becomes the
--    product_id, so the numbers still look familiar.
INSERT INTO products (product_id, name, sub_category_id, description, price)
SELECT min(CAST(r.id AS INTEGER)), r.name, s.sub_category_id,
       min(r.description), CAST(min(r.price) AS NUMERIC)
FROM raw_products r
JOIN categories c     ON c.name = r.category
JOIN sub_categories s ON s.category_id = c.category_id AND s.name = r.sub_category
GROUP BY r.name, s.sub_category_id;

-- Every original row becomes a listing that points at its product (R4).
INSERT INTO product_listings (listing_id, product_id, inventory)
SELECT CAST(r.id AS INTEGER), p.product_id, CAST(r.inventory AS INTEGER)
FROM raw_products r
JOIN products p ON p.name = r.name;

-- H. Orders: look up the card by person + last 4 digits (O2).
INSERT INTO orders (order_id, person_id, card_id, order_date)
SELECT CAST(o.order_id AS INTEGER), CAST(o.person_id AS INTEGER), c.card_id, o.order_date
FROM raw_orders o
JOIN cards c ON c.person_id = CAST(o.person_id AS INTEGER) AND c.last4 = o.card_last4;

-- I. Order lines, keeping the price they actually paid (O5).
INSERT INTO order_items (order_id, line_no, listing_id, quantity, unit_price)
SELECT CAST(order_id AS INTEGER), CAST(line_no AS INTEGER), CAST(product_id AS INTEGER),
       CAST(quantity AS INTEGER), CAST(unit_price AS NUMERIC)
FROM raw_order_items;

COMMIT;

-- J. Drop staging so nobody queries the messy copy by accident.
DROP TABLE raw_people;
DROP TABLE raw_products;
DROP TABLE raw_zips;
DROP TABLE raw_orders;
DROP TABLE raw_order_items;

-- Check it worked.
.mode box
.headers on
PRAGMA foreign_key_check;

SELECT 'states' AS tbl, count(*) AS row_count FROM states
UNION ALL SELECT 'zipcodes', count(*) FROM zipcodes
UNION ALL SELECT 'people', count(*) FROM people
UNION ALL SELECT 'cards', count(*) FROM cards
UNION ALL SELECT 'categories', count(*) FROM categories
UNION ALL SELECT 'sub_categories', count(*) FROM sub_categories
UNION ALL SELECT 'products', count(*) FROM products
UNION ALL SELECT 'product_listings', count(*) FROM product_listings
UNION ALL SELECT 'orders', count(*) FROM orders
UNION ALL SELECT 'order_items', count(*) FROM order_items;

-- Round trip: same number of order lines and same total as the CSV.
SELECT count(*) AS lines, ROUND(SUM(quantity * unit_price), 2) AS total FROM order_items;
