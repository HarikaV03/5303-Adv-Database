-- =============================================================================
-- your_turn_checks.sql  --  Checks for the people_products + orders data (Part B)
-- =============================================================================
-- The queries are given. For each one: write your prediction BEFORE running it,
-- then record what it returned and what that means for your design.
--
-- Run from engines/01_sqlite/04_model/ so the relative paths resolve:
--
--     cd engines/01_sqlite/04_model
--     sqlite3 your_turn.db
--     sqlite> .read your_turn_checks.sql
--
-- A check that finds no counterexamples prints nothing at all. Silence is a
-- result.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Staging: every column TEXT, no constraints, same as the walkthrough.
-- Declaring the tables yourself matters: if you let .import create them, it
-- guesses types, and a zip like 01114 comes back as 1114.
-- -----------------------------------------------------------------------------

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

.mode box
.headers on

SELECT (SELECT count(*) FROM raw_people)      AS people,
       (SELECT count(*) FROM raw_products)    AS products,
       (SELECT count(*) FROM raw_zips)        AS zips,
       (SELECT count(*) FROM raw_orders)      AS orders,
       (SELECT count(*) FROM raw_order_items) AS order_items;

-- =============================================================================
-- People
-- =============================================================================

-- P1. Is every person id unique?
SELECT count(*) AS rows, count(DISTINCT id) AS distinct_ids FROM raw_people;
-- Your prediction: yes, 3000 rows and 3000 distinct ids.
-- What it returned: 3000 rows, 3000 distinct ids.
-- What it means for the design: id can be the primary key of people (person_id).

-- P2. Is every email unique?
SELECT email, count(*) AS rows
FROM raw_people
GROUP BY email
HAVING rows > 1;
-- Your prediction: nothing, every email is unique.
-- What it returned: nothing (no duplicate emails).
-- What it means for the design: email gets a UNIQUE constraint and could identify a person.

-- P3. Is a card number ever shared by two people?
SELECT credit_card, count(DISTINCT id) AS people
FROM raw_people
GROUP BY credit_card
HAVING people > 1;
-- Your prediction: nothing, nobody shares a card.
-- What it returned: nothing.
-- What it means for the design: a card belongs to exactly one person, so cards can have person_id as a foreign key.

-- P4. Does every person's zip exist in the lookup, in the same state?
SELECT p.id, p.zip, p.state, z.state_abbr AS lookup_state
FROM raw_people p
LEFT JOIN raw_zips z ON z.zip = p.zip
WHERE z.state_abbr IS NOT p.state;
-- Your prediction: nothing, because the dataset README says all zips were fixed to match the lookup.
-- What it returned: nothing. Every zip is in the lookup and in the same state.
-- What it means for the design: state is a fact about the zip, not the person. people stores only zip; state comes from zipcodes.

-- P5. Once you have the lookup, which person columns can you derive instead of
--     store? (city isn't in people.csv at all.)
SELECT p.zip, p.state, z.city, z.county, z.latitude, z.longitude
FROM raw_people p
JOIN raw_zips z ON z.zip = p.zip
LIMIT 5;
-- Your prediction: city, county, latitude, longitude and state all come from the zip.
-- What it returned: 5 rows like 80525 CO Fort Collins, Larimer, 40.5384, -105.0547.
-- What it means for the design: I don't store any of these on people. A zipcodes table (and a states table) holds them once.

-- P6. How many zips start with 0? (Did they survive loading?)
SELECT count(*) AS people_with_leading_zero_zip FROM raw_people WHERE zip GLOB '0*';
-- Your prediction: around 150.
-- What it returned: 117. They survived because staging is all TEXT.
-- What it means for the design: zipcode has to be TEXT. As a number, 117 people would get a 4-digit zip.

-- P7. How many cards had expired by 2026-08-31, the last day of order history?
SELECT count(*) AS expired_cards FROM raw_people WHERE expiration_date < '2026-08-31';
-- Your prediction: about 300, since the README says ~10% expired.
-- What it returned: 272.
-- What it means for the design: cards expire and people get new ones, so cards is its own table (1 person -> many cards over time).

-- P8. Which columns would you refuse to store as-is?
SELECT id, credit_card, cvv, password FROM raw_people LIMIT 3;
-- Your prediction: cvv and password, and maybe the full card number.
-- What it returned: full 16-digit card numbers, 3-digit CVVs, and plain-text passwords.
-- What it means for the design: SURPRISE (how bad it is): I refuse to store the CVV at all, I keep only the last 4 digits of the card, and I leave passwords out (an app should store a hash).

-- =============================================================================
-- Products
-- =============================================================================

-- R1. Is every product name unique?
SELECT count(*) AS rows, count(DISTINCT name) AS distinct_names FROM raw_products;
-- Your prediction: fewer names than rows, maybe 3000-4000 distinct.
-- What it returned: 5000 rows but only 1759 distinct names.
-- What it means for the design: SURPRISE: way more duplication than I thought. The 5 files list the same products again, so name is not unique per row. Products need to be de-duplicated.

-- R2. Do rows with the same name ever have different prices?
SELECT name, count(DISTINCT price) AS prices
FROM raw_products
GROUP BY name
HAVING prices > 1;
-- Your prediction: some rows, since the files might disagree on price.
-- What it returned: nothing. Same name always means same price.
-- What it means for the design: SURPRISE: I was wrong. name -> price holds, so the duplicates really are the same product. One products row per name, with price on it.

-- R3. Do rows with the same name ever have different categories?
SELECT name, count(DISTINCT category || '|' || sub_category) AS categories
FROM raw_products
GROUP BY name
HAVING categories > 1;
-- Your prediction: a few rows.
-- What it returned: nothing. Same name always has the same category and sub_category.
-- What it means for the design: name -> category holds too, so category goes on the product (unlike store, where department went on the purchase).

-- R4. Do rows with the same name ever have different inventory?
SELECT count(*) AS names_with_different_inventory FROM (
    SELECT name
    FROM raw_products
    GROUP BY name
    HAVING count(DISTINCT inventory) > 1
);
-- Your prediction: most of the duplicated names.
-- What it returned: 1398 names have different inventory on different rows.
-- What it means for the design: inventory is NOT a fact about the product. I put it in product_listings (one row per original id) so each listing keeps its own count.

-- R5. Does each sub_category belong to exactly one category?
SELECT sub_category, count(DISTINCT category) AS parents,
       group_concat(DISTINCT category) AS which
FROM raw_products
GROUP BY sub_category
HAVING parents > 1
ORDER BY parents DESC
LIMIT 10;
-- Your prediction: a few sub_categories under 2 categories.
-- What it returned: yes, lots. 'Frozen Meals' is under 5 categories, 'Accessories' under 4 (Bicycles, Music, Clothing, Computers).
-- What it means for the design: sub_category is only unique inside its category: UNIQUE (category_id, name), not UNIQUE (name).

-- R6. What do the category strings look like?
SELECT category, count(*) AS products
FROM raw_products
GROUP BY category
ORDER BY category
LIMIT 25;
-- Your prediction: strings like 'Clothing - Shirts', parent and child glued together.
-- What it returned: 136 different strings. Some are one word ('Kitchen'), most are 'Parent - Child', and there are near-duplicates like 'Food - Frozen', 'Food - Frozen Food', 'Food - Frozen Foods'.
-- What it means for the design: SURPRISE: the categories are messy. I store each string once in a categories table so they can be cleaned up later in one place. I didn't try to merge synonyms, because the data can't tell me which ones are really the same.

-- =============================================================================
-- Orders
-- =============================================================================

-- O1. Does every order point at a real person?
SELECT o.order_id, o.person_id
FROM raw_orders o
LEFT JOIN raw_people p ON p.id = o.person_id
WHERE p.id IS NULL;
-- Your prediction: nothing, every order has a real person.
-- What it returned: nothing.
-- What it means for the design: orders.person_id can be a foreign key to people.

-- O2. Does card_last4 always match the person's card?
SELECT o.order_id, o.card_last4, substr(p.credit_card, -4) AS card_on_file
FROM raw_orders o
JOIN raw_people p ON p.id = o.person_id
WHERE o.card_last4 <> substr(p.credit_card, -4);
-- Your prediction: nothing, the generator used the person's card.
-- What it returned: nothing. card_last4 always matches the card on file.
-- What it means for the design: the last 4 digits are enough to link an order to its card, so I can store card_id on orders and drop the full card number.

-- O3. Was any order placed after the customer's card expired?
SELECT o.order_id, o.order_date, p.expiration_date
FROM raw_orders o
JOIN raw_people p ON p.id = o.person_id
WHERE o.order_date >= p.expiration_date;
-- Your prediction: some rows, since ~10% of cards expired during the order history.
-- What it returned: nothing. No order was placed on an expired card.
-- What it means for the design: the data is consistent, but SQLite can't enforce this with a CHECK (it needs two tables). The app would have to check it, or a trigger.

-- O4. Does every line item point at a real product?
SELECT i.order_id, i.product_id
FROM raw_order_items i
LEFT JOIN raw_products r ON r.id = i.product_id
WHERE r.id IS NULL;
-- Your prediction: nothing.
-- What it returned: nothing.
-- What it means for the design: order_items can have a foreign key to the product listing (original product id).

-- O5. Does a line's unit_price always equal the product's current price?
SELECT count(*) AS lines,
       sum(CAST(i.unit_price AS REAL) <> CAST(r.price AS REAL)) AS lines_at_a_different_price
FROM raw_order_items i
JOIN raw_products r ON r.id = i.product_id;
-- Your prediction: 0 lines at a different price.
-- What it returned: 497 of 9555 lines were sold at a different (lower) price than the product's current price, e.g. 5.69 vs 5.99.
-- What it means for the design: SURPRISE: unit_price is what they paid on that day, not the catalog price. It has to be stored on order_items, same as purchases.amount in the walkthrough.

-- O6. What identifies a line item? Is (order_id, line_no) unique?
--     Is (order_id, product_id)?
SELECT count(*) AS lines,
       count(DISTINCT order_id || '|' || line_no)    AS distinct_order_line,
       count(DISTINCT order_id || '|' || product_id) AS distinct_order_product
FROM raw_order_items;
-- Your prediction: (order_id, line_no) unique; (order_id, product_id) probably too.
-- What it returned: 9555 lines, 9555 distinct (order_id, line_no), 9555 distinct (order_id, product_id).
-- What it means for the design: both work as a key in this data. I picked PRIMARY KEY (order_id, line_no) so the same product can be on two lines in the future.

-- O7. Which "duplicate" products actually get sold under different ids?
SELECT r.name, count(DISTINCT r.id) AS ids_sold, count(*) AS lines
FROM raw_order_items i
JOIN raw_products r ON r.id = i.product_id
GROUP BY r.name
HAVING ids_sold > 1
ORDER BY ids_sold DESC, lines DESC
LIMIT 10;
-- Your prediction: a few names under 2 ids.
-- What it returned: a lot more: 'Honey Sesame Chicken' was sold under 9 different ids, 'Apple Cinnamon Oatmeal' under 8.
-- What it means for the design: this proves the duplicate ids are one product. Lines point to the listing they were sold from, and the listing points to the single product, so sales per product add up correctly.
