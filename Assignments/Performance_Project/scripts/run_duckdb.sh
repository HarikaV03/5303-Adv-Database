#!/usr/bin/env bash
# run_duckdb.sh -- everything the DuckDB unit measures, saved to runs/duckdb_*.txt
# and api/results_duckdb/. Run it after run_sqlite.sh (it needs the SQLite
# databases). Takes about 20-30 minutes.
#
#     bash scripts/run_duckdb.sh

source "$(dirname "$0")/env.sh"
cd "$PROJ" || exit 1
rm -f "$RUNS"/duckdb_*.txt
stop_api

D5="$FG/engines/02_duckdb/05_load"
D6="$FG/engines/02_duckdb/06_queries"
RQ="python $D6/run_query.py"

echo "################ 02 install"
log duckdb_02_install 'duckdb --version'
log duckdb_02_install "duckdb -c \"SELECT 42 AS answer, version() AS duckdb_version\""
log duckdb_02_install "python3 -c \"import duckdb; print(duckdb.sql('SELECT 42 AS answer').fetchall(), duckdb.__version__)\""

echo "################ 05 load: classroom, sniffer, generated builds"
rm -f "$D5/store_classroom.duckdb"
log duckdb_05_load "cd $D5 && duckdb store_classroom.duckdb '.read rebuild.sql'"
log duckdb_05_load "cd $D5 && duckdb -c \"DESCRIBE SELECT * FROM read_csv('../../../datasets/store/classroom/store_flat.csv')\""
log duckdb_05_load "cd $FG && time python3 engines/02_duckdb/05_load/build_duckdb.py"
log duckdb_05_load 'ls -lh $DUCKDB_DIR'

echo "################ 05 load part C: Parquet vs CSV"
cd "$SCRATCH" || exit 1
rm -rf purchases_1m.parquet purchases_1m.csv export_10k
log duckdb_05_parquet "cd $SCRATCH && duckdb -readonly $DUCKDB_DIR/noidx_1m.duckdb \"COPY purchases TO 'purchases_1m.parquet' (FORMAT parquet); COPY purchases TO 'purchases_1m.csv';\""
log duckdb_05_parquet "cd $SCRATCH && ls -lh purchases_1m.*"
for i in 1 2 3; do
    log duckdb_05_parquet "cd $SCRATCH && duckdb -c '.timer on' -c \"SELECT count(*), sum(amount) FROM 'purchases_1m.parquet'\" -c \"SELECT count(*), sum(amount) FROM 'purchases_1m.csv'\""
done
log duckdb_05_parquet "cd $SCRATCH && duckdb -c \"DESCRIBE SELECT * FROM 'purchases_1m.parquet'\" -c \"DESCRIBE SELECT * FROM 'purchases_1m.csv'\""
log duckdb_05_parquet "cd $SCRATCH && duckdb -readonly $DUCKDB_DIR/noidx_10k.duckdb \"EXPORT DATABASE 'export_10k' (FORMAT parquet)\" && ls export_10k"

echo "################ 03 connect"
HELLO="SELECT count(*) AS purchases, round(sum(amount), 2) AS revenue FROM purchases;"
log duckdb_03_connect "cd $DUCKDB_DIR && duckdb -readonly idx_10k.duckdb -c '.timer on' -c '$HELLO' -c '.tables'"
cat > "$SCRATCH/hello_duck.py" << 'EOF2'
import duckdb

con = duckdb.connect("idx_10k.duckdb", read_only=True)
print(con.execute(
    "SELECT count(*) AS purchases, round(sum(amount), 2) AS revenue FROM purchases"
).fetchall())
# parameters use $name (SQLite used :name)
print(con.execute("SELECT * FROM customers WHERE customer_id = $id", {"id": 7}).fetchall())
con.close()
EOF2
log duckdb_03_connect "cd $DUCKDB_DIR && python3 $SCRATCH/hello_duck.py"
log duckdb_03_connect "cd $DUCKDB_DIR && duckdb -readonly idx_10k.duckdb -c 'DESCRIBE purchases'"
log duckdb_03_connect "sqlite3 $DATA_DIR/idx_10k.db '.schema purchases'"

echo "################ 04 model part B: one wide table"
rm -f "$SCRATCH/wide_1m.duckdb"
cat > "$SCRATCH/wide.sql" << EOF
ATTACH '$DUCKDB_DIR/noidx_1m.duckdb' AS src (READ_ONLY);
CREATE TABLE purchases_wide AS SELECT * FROM src.purchase_details;
CHECKPOINT;
CALL pragma_database_size();
SELECT column_name, any_value(compression) AS compression
FROM pragma_storage_info('purchases_wide')
GROUP BY ALL ORDER BY column_name;
.timer on
SELECT 'normalized' AS version;
SELECT z.state_code, COUNT(*) AS num_purchases, ROUND(SUM(pu.amount), 2) AS revenue FROM src.purchases pu JOIN src.customers c ON c.customer_id = pu.customer_id JOIN src.zipcodes z ON z.zipcode = c.zipcode GROUP BY z.state_code ORDER BY revenue DESC, z.state_code;
SELECT z.state_code, COUNT(*) AS num_purchases, ROUND(SUM(pu.amount), 2) AS revenue FROM src.purchases pu JOIN src.customers c ON c.customer_id = pu.customer_id JOIN src.zipcodes z ON z.zipcode = c.zipcode GROUP BY z.state_code ORDER BY revenue DESC, z.state_code;
SELECT z.state_code, COUNT(*) AS num_purchases, ROUND(SUM(pu.amount), 2) AS revenue FROM src.purchases pu JOIN src.customers c ON c.customer_id = pu.customer_id JOIN src.zipcodes z ON z.zipcode = c.zipcode GROUP BY z.state_code ORDER BY revenue DESC, z.state_code;
SELECT 'wide' AS version;
SELECT state_code, COUNT(*) AS num_purchases, ROUND(SUM(amount), 2) AS revenue FROM purchases_wide GROUP BY state_code ORDER BY revenue DESC, state_code;
SELECT state_code, COUNT(*) AS num_purchases, ROUND(SUM(amount), 2) AS revenue FROM purchases_wide GROUP BY state_code ORDER BY revenue DESC, state_code;
SELECT state_code, COUNT(*) AS num_purchases, ROUND(SUM(amount), 2) AS revenue FROM purchases_wide GROUP BY state_code ORDER BY revenue DESC, state_code;
.timer off
SELECT 'same 51 rows? rows in one but not the other:' AS check_;
SELECT count(*) AS differences FROM (
  (SELECT z.state_code, COUNT(*), ROUND(SUM(pu.amount), 2) FROM src.purchases pu JOIN src.customers c ON c.customer_id = pu.customer_id JOIN src.zipcodes z ON z.zipcode = c.zipcode GROUP BY z.state_code
   EXCEPT SELECT state_code, COUNT(*), ROUND(SUM(amount), 2) FROM purchases_wide GROUP BY state_code)
  UNION ALL
  (SELECT state_code, COUNT(*), ROUND(SUM(amount), 2) FROM purchases_wide GROUP BY state_code
   EXCEPT SELECT z.state_code, COUNT(*), ROUND(SUM(pu.amount), 2) FROM src.purchases pu JOIN src.customers c ON c.customer_id = pu.customer_id JOIN src.zipcodes z ON z.zipcode = c.zipcode GROUP BY z.state_code));
SELECT 'rows that change if the whale customer moves:' AS check_;
SELECT customer_id, count(*) AS wide_rows_to_update FROM purchases_wide GROUP BY customer_id ORDER BY 2 DESC LIMIT 1;
EOF
log duckdb_04_model "cd $SCRATCH && duckdb wide_1m.duckdb < wide.sql"
log duckdb_04_model "ls -l $SCRATCH/wide_1m.duckdb $DUCKDB_DIR/noidx_1m.duckdb $DUCKDB_DIR/idx_1m.duckdb"

echo "################ 07 explain: extras (run before the API holds the files)"
log duckdb_07_extras "echo '== Q01 EXPLAIN vs EXPLAIN ANALYZE (idx_1m)'; $RQ $D6/q01.sql customer_id=42 --db $DUCKDB_DIR/idx_1m.duckdb --explain; $RQ $D6/q01.sql customer_id=42 --db $DUCKDB_DIR/idx_1m.duckdb --analyze"
log duckdb_07_extras "echo '== Q04 EXPLAIN vs EXPLAIN ANALYZE (idx_1m)'; $RQ $D6/q04.sql customer_id=42 --db $DUCKDB_DIR/idx_1m.duckdb --explain; $RQ $D6/q04.sql customer_id=42 --db $DUCKDB_DIR/idx_1m.duckdb --analyze"
log duckdb_07_extras "echo '== Q04 ANALYZE (noidx_1m)'; $RQ $D6/q04.sql customer_id=42 --db $DUCKDB_DIR/noidx_1m.duckdb --analyze"
log duckdb_07_extras "echo '== Q05 ANALYZE idx_1m vs noidx_1m'; $RQ $D6/q05.sql department=Games --db $DUCKDB_DIR/idx_1m.duckdb --analyze; $RQ $D6/q05.sql department=Games --db $DUCKDB_DIR/noidx_1m.duckdb --analyze"
log duckdb_07_extras "echo '== Q09: all threads vs 1 thread (idx_1m)'; $RQ $D6/q09.sql --db $DUCKDB_DIR/idx_1m.duckdb --runs 5; $RQ $D6/q09.sql --db $DUCKDB_DIR/idx_1m.duckdb --runs 5 --threads 1"
log duckdb_07_extras "echo '== Q07: all threads vs 1 thread (idx_1m)'; $RQ $D6/q07.sql start=2026-06-02 end=2026-09-01 --db $DUCKDB_DIR/idx_1m.duckdb --runs 5; $RQ $D6/q07.sql start=2026-06-02 end=2026-09-01 --db $DUCKDB_DIR/idx_1m.duckdb --runs 5 --threads 1"
log duckdb_07_extras "echo '== CPU cores'; getconf _NPROCESSORS_ONLN"
log duckdb_07_extras "echo '== Q03: how dates spread across row groups (noidx_1m)'; duckdb -readonly $DUCKDB_DIR/noidx_1m.duckdb \"SELECT rowid // 122880 AS row_group, min(purchase_date) AS first_date, max(purchase_date) AS last_date, count(*) AS rows FROM purchases GROUP BY 1 ORDER BY 1\""

echo "== layout experiment: purchases sorted by date"
rm -f "$SCRATCH/sorted_1m.duckdb"
log duckdb_07_layout "cd $SCRATCH && time duckdb sorted_1m.duckdb \"ATTACH '$DUCKDB_DIR/noidx_1m.duckdb' AS src (READ_ONLY); CREATE TABLE purchases AS SELECT * FROM src.purchases ORDER BY purchase_date; CHECKPOINT;\""
log duckdb_07_layout "ls -l $SCRATCH/sorted_1m.duckdb $DUCKDB_DIR/noidx_1m.duckdb"
log duckdb_07_layout "echo '== Q03 on noidx_1m'; $RQ $D6/q03.sql start=2025-03-01 end=2025-03-08 --db $DUCKDB_DIR/noidx_1m.duckdb --analyze; $RQ $D6/q03.sql start=2025-03-01 end=2025-03-08 --db $DUCKDB_DIR/noidx_1m.duckdb --runs 5"
log duckdb_07_layout "echo '== Q03 on sorted_1m'; $RQ $D6/q03.sql start=2025-03-01 end=2025-03-08 --db $SCRATCH/sorted_1m.duckdb --analyze; $RQ $D6/q03.sql start=2025-03-01 end=2025-03-08 --db $SCRATCH/sorted_1m.duckdb --runs 5"

echo "== Q12: USING SAMPLE vs ORDER BY random()"
log duckdb_07_extras "echo '== Q12 sampling (idx_1m)'; duckdb -readonly $DUCKDB_DIR/idx_1m.duckdb -c '.timer on' -c \"\$(grep -v '^--' $D6/q12.sql)\" -c \"\$(grep -v '^--' $D6/q12.sql)\" -c 'SELECT purchase_id, customer_id, product_id, amount, purchase_date FROM purchases USING SAMPLE 10 ROWS;' -c 'SELECT purchase_id, customer_id, product_id, amount, purchase_date FROM purchases USING SAMPLE 10 ROWS;'"

echo "== 06 shortcut: Q08 as an ANTI JOIN"
grep -v '^--' "$D6/q08.sql" | sed "s/\$state/'TX'/" > "$SCRATCH/q08_catalog.sql"
cat > "$SCRATCH/q08_anti.sql" << 'EOF'
SELECT pr.product_id, pr.product_name
FROM products pr
ANTI JOIN (
    SELECT pu.product_id
    FROM purchases pu
    JOIN customers c ON c.customer_id = pu.customer_id
    JOIN zipcodes  z ON z.zipcode     = c.zipcode
    WHERE z.state_code = 'TX'
) tx ON tx.product_id = pr.product_id
ORDER BY pr.product_id
LIMIT 100
EOF
CAT=$(tr '\n' ' ' < "$SCRATCH/q08_catalog.sql" | sed 's/;\s*$//')
ANTI=$(tr '\n' ' ' < "$SCRATCH/q08_anti.sql")
log duckdb_06_shortcut "cat $SCRATCH/q08_anti.sql"
log duckdb_06_shortcut "duckdb -readonly $DUCKDB_DIR/idx_1m.duckdb -c \"SELECT (SELECT count(*) FROM ($CAT)) AS catalog_rows, (SELECT count(*) FROM ($ANTI)) AS anti_rows, (SELECT count(*) FROM (($CAT) EXCEPT ($ANTI))) AS only_in_catalog, (SELECT count(*) FROM (($ANTI) EXCEPT ($CAT))) AS only_in_anti\""
log duckdb_06_shortcut "duckdb -readonly $DUCKDB_DIR/idx_1m.duckdb -c '.timer on' -c \"$CAT\" -c \"$CAT\" -c \"$ANTI\" -c \"$ANTI\" | grep 'Run Time'"
log duckdb_06_shortcut "duckdb -readonly $DUCKDB_DIR/idx_1m.duckdb -c \"EXPLAIN $CAT\" -c \"EXPLAIN $ANTI\""

echo "################ 06 queries + 07 driver on DuckDB"
start_api duckdb "ENGINE=duckdb PORT=8002 RELOAD=0 python -m app.main" 8002
log duckdb_06_routes 'python $PROJ/scripts/check_routes.py http://127.0.0.1:8002'
log duckdb_07_driver 'cd $API && time python driver.py --base http://127.0.0.1:8002 --out results_duckdb 2>&1 | grep -v "^qid:"'
stop_api

echo "################ 08 concurrency"
rm -f "$DUCKDB_DIR"/writes.duckdb*
cp "$DUCKDB_DIR/idx_100k.duckdb" "$DUCKDB_DIR/writes.duckdb"
LOADTEST="python $FG/lab/loadtest/loadtest.py --base http://127.0.0.1:8002"

start_api A "ENGINE=duckdb PORT=8002 RELOAD=0 python -m app.main" 8002 && {
    log duckdb_08_concurrency "echo '======== run A, S2, n=200'; $LOADTEST --method POST --path '/purchases?db=writes' --n 200"
    log duckdb_08_concurrency "echo '======== run A, S2, n=500'; $LOADTEST --method POST --path '/purchases?db=writes' --n 500"
    log duckdb_08_concurrency "echo '======== run A, S4 mixed'; $LOADTEST --n 500 --path '/customers?customer_id=7&db=writes' --write-share 0.1 --write-path '/purchases?db=writes'"
    log duckdb_08_concurrency "echo '======== run E (as A): 20 requests x 25 purchases'; $LOADTEST --method POST --path '/purchases/fast?db=writes' --n 20 --batch 25"
}
start_api B "ENGINE=duckdb uvicorn app.main:app --port 8002 --workers 4" 8002 && {
    log duckdb_08_concurrency "echo '======== run B, S2, n=200'; $LOADTEST --method POST --path '/purchases?db=writes' --n 200"
    log duckdb_08_concurrency "echo '======== run B, S2, n=500'; $LOADTEST --method POST --path '/purchases?db=writes' --n 500"
    log duckdb_08_concurrency "echo '======== run B, S4 mixed'; $LOADTEST --n 500 --path '/customers?customer_id=7&db=writes' --write-share 0.1 --write-path '/purchases?db=writes'"
    log duckdb_08_concurrency "echo '======== run B, S1 read-heavy (idx_1m)'; $LOADTEST --n 500 --path '/stats/revenue_by_state?db=idx_1m'"
    log duckdb_08_concurrency "echo '======== summary check WHILE the API is up'; duckdb -readonly $DUCKDB_DIR/writes.duckdb 'SELECT count(*) FROM purchases; SELECT sum(num_purchases) FROM monthly_sales;'"
}
stop_api
log duckdb_08_concurrency "echo '======== summary check after stopping the API'; duckdb -readonly $DUCKDB_DIR/writes.duckdb 'SELECT count(*) FROM purchases; SELECT sum(num_purchases) FROM monthly_sales;'"

echo
echo "DuckDB part done. Results are in runs/ and api/results_duckdb/."
echo "Now commit and push:  git add -A . && git commit -m 'A02 results' && git push"
