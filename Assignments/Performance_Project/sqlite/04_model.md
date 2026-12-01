# 04 - Model the data: SQLite (Part B, people_products + orders)

Files: [your_turn_checks.sql](your_turn_checks.sql) (all checks with my
prediction, the result, and what it means), [my_schema.sql](my_schema.sql),
[my_load.sql](my_load.sql). Running them on my Mac:
[runs/sqlite_04_model.txt](../runs/sqlite_04_model.txt).

## 1. My column grouping (B1), and how it changed (B2)

**Before running anything (B1)**, I sorted the columns by what they describe:

| Thing | Columns |
| --- | --- |
| person | id, fname, lname, email, gender, password, address, state, zip |
| card | credit_card, expiration_date, cvv |
| place (us_zips) | zip, city, state, state_abbr, county, count_code, latitude, longitude |
| product | id, name, category, sub_category, description, price, inventory |
| order | order_id, person_id, order_date, card_last4 |
| order line | order_id, line_no, product_id, quantity, unit_price |

**After the checks (B2)**, these changed:

- **state and zip moved off the person.** P4 found no person whose zip disagrees
  with the lookup, and P5 showed city/county/lat/lon all come from the zip. So a
  person keeps only `zipcode`, and the place facts live in `zipcodes` and `states`.
- **The card lost its number and CVV.** P8 showed full card numbers, CVVs and
  plain-text passwords. O2 showed an order only needs the last 4 digits to find its
  card. So `cards` keeps `last4` + `expiration_date`, and passwords aren't loaded.
- **"product" split in two.** This was the big one. R1: 5,000 rows but only 1,759
  names. R2/R3: the same name never has a different price or category. R4: 1,398
  names have different inventory on different rows. So the name/price/category is
  one product, and inventory belongs to each original row, which I called a
  **listing**.
- **category split in two.** R6: the category is really "Parent - Child" glued
  together, with 136 messy spellings. R5: the same sub_category ("Accessories")
  shows up under up to 4 categories. So `categories` and `sub_categories` are
  their own tables, and a sub_category is unique only inside its category.
- **The order line keeps its own price.** I guessed O5 would be 0, but **497 of
  9,555 lines** were sold below today's price. So `unit_price` stays on the line.

## 2. The checks

All of them are filled in inside [your_turn_checks.sql](your_turn_checks.sql).
The surprises (marked `SURPRISE` there) were R1 (1,759 names for 5,000 rows),
R2 (I thought prices would disagree, but they never did), R6 (the messy
categories), O5 (497 lines at a different price) and P8 (how bad the sensitive
data is).

## 3. Schema, loader, row counts

`my_schema.sql` has 10 tables plus an `order_lines` view. `my_load.sql` follows
the walkthrough's steps: stage everything as TEXT, then parents, then children,
then drop staging. After loading, `PRAGMA foreign_key_check` printed nothing.

| Table | Rows |
| --- | ---: |
| states | 57 |
| zipcodes | 40,933 |
| people | 3,000 |
| cards | 3,000 |
| categories | 136 |
| sub_categories | 687 |
| products | 1,759 |
| product_listings | 5,000 |
| orders | 5,000 |
| order_items | 9,555 |

Round trip: 9,555 order lines with a total of **$322,985.72**, the same as
adding up `quantity * unit_price` straight from `order_items.csv`.

## 4. Three decisions where I had a real choice

**1. One product per name, plus a listings table.**
I chose 1,759 `products` (name, price, sub_category, description) and 5,000
`product_listings` (the original id + its inventory). I rejected keeping 5,000
product rows, because then "Honey Sesame Chicken" would be 9 different products
and its sales would be split 9 ways (O7). **Settled by R1 + R2 + R3** (same name
always means the same price and category) and **R4** (inventory differs, so it
can't sit on the product).

**2. Keep `unit_price` on `order_items`.**
I chose to store what the customer paid on each line. I rejected deriving it
from `products.price`, which would have been less duplication. **Settled by O5:
497 lines** were sold at a different (lower) price than the current one, so the
catalog price can't rebuild old orders, same idea as `purchases.amount`.

**3. Store only the last 4 digits and the expiry of each card.**
I chose `cards(person_id, last4, expiration_date)` with no CVV and no full number.
I rejected copying the card columns as they are. **Settled by P8** (full numbers,
CVVs and plain-text passwords, which a store should never keep like that) and
**O2** (every order's `card_last4` matches the card on file, so the last 4 digits
are enough to link orders to cards). I made cards its own table instead of
putting them on `people` because of **P7**: 272 cards had already expired, so
people will get new cards over time.
