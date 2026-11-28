#!/usr/bin/env bash
# run_sqlite.sh -- everything the SQLite unit measures, saved to runs/sqlite_*.txt
# and api/results_sqlite/. Takes about 20-40 minutes in a Codespace.
#
#     bash scripts/run_sqlite.sh
#
# Run scripts/setup.sh once first.

source "$(dirname "$0")/env.sh"
cd "$PROJ" || exit 1
rm -f "$RUNS"/env.txt "$RUNS"/sqlite_*.txt "$RUNS"/api_tests.txt

echo "################ machine"
log env 'uname -srm; echo; lscpu | grep -E "Model name|^CPU\(s\)"; echo; free -h; echo; df -h $HOME | tail -1'
log env 'python --version; sqlite3 --version; python -c "import sqlite3; print(\"python sqlite3:\", sqlite3.sqlite_version)"; duckdb --version; python -c "import duckdb; print(\"python duckdb:\", duckdb.__version__)"'
log env 'echo "Docker: no (Codespace VM, everything runs natively)"'

echo "################ 02 install"
log sqlite_02_install 'sqlite3 --version'
log sqlite_02_install 'python3 -c "import sqlite3; print(sqlite3.sqlite_version)"'
log sqlite_02_install "sqlite3 :memory: \"SELECT 'it works', sqlite_version();\""

echo "################ 05 load: classroom + generated"
cd "$FG/engines/01_sqlite/05_load" || exit 1
rm -f store_classroom.db
log sqlite_05_load 'cd $FG/engines/01_sqlite/05_load && sqlite3 store_classroom.db ".read rebuild.sql"'
log sqlite_05_load 'cd $FG && time python3 datasets/store/generator/make_dbs.py --sizes 10k 100k 1m'
log sqlite_05_load 'ls -lh $DATA_DIR'

echo "################ 03 connect (CLI and Python; QueryMux is by hand)"
HELLO="SELECT department, COUNT(*) AS purchases FROM purchases GROUP BY department ORDER BY purchases DESC LIMIT 5;"
log sqlite_03_connect "cd $FG/engines/01_sqlite/05_load && sqlite3 store_classroom.db '.mode box' '.headers on' '$HELLO'"
cat > "$SCRATCH/hello.py" << 'EOF'
import sqlite3

con = sqlite3.connect("store_classroom.db")
con.row_factory = sqlite3.Row
con.execute("PRAGMA foreign_keys = ON")
rows = con.execute("""
    SELECT department, COUNT(*) AS purchases
    FROM purchases
    GROUP BY department
    ORDER BY purchases DESC
    LIMIT :n
""", {"n": 5}).fetchall()
for r in rows:
    print(r["department"], r["purchases"])
con.close()
EOF
log sqlite_03_connect "cd $FG/engines/01_sqlite/05_load && python3 $SCRATCH/hello.py"
log sqlite_03_connect "cd $FG/engines/01_sqlite/05_load && sqlite3 store_classroom.db '.schema purchases'"

echo "################ 04 model: my checks, schema and loader"
cp "$PROJ/sqlite/your_turn_checks.sql" "$PROJ/sqlite/my_schema.sql" "$PROJ/sqlite/my_load.sql" "$FG/engines/01_sqlite/04_model/"
cd "$FG/engines/01_sqlite/04_model" || exit 1
rm -f your_turn.db my_store.db
log sqlite_04_model 'cd $FG/engines/01_sqlite/04_model && sqlite3 your_turn.db ".read your_turn_checks.sql"'
log sqlite_04_model 'cd $FG/engines/01_sqlite/04_model && sqlite3 my_store.db ".read my_schema.sql" ".read my_load.sql"'

echo "################ 06 queries: tests + every route"
cd "$API" || exit 1
log api_tests 'cd $API && python -m pytest tests -v 2>&1 | tail -25'
start_api sqlite "RELOAD=0 python -m app.main" 8001
log sqlite_06_routes 'python $PROJ/scripts/check_routes.py http://127.0.0.1:8001'

echo "################ 07 explain: full driver run (the long part)"
log sqlite_07_driver 'cd $API && time python driver.py --base http://127.0.0.1:8001 --out results_sqlite 2>&1 | grep -v "^qid:"'
log sqlite_07_extras 'python $PROJ/scripts/sqlite_extras.py'

echo "################ 08 concurrency"
rm -f "$DATA_DIR"/writes.db*
cp "$DATA_DIR/idx_100k.db" "$DATA_DIR/writes.db"
LOADTEST="python $FG/lab/loadtest/loadtest.py --base http://127.0.0.1:8001"

run_writes() {   # run_writes LABEL
    log sqlite_08_concurrency "echo '======== run $1, n=200'; $LOADTEST --method POST --path '/purchases?db=writes' --n 200"
    log sqlite_08_concurrency "echo '======== run $1, n=500'; $LOADTEST --method POST --path '/purchases?db=writes' --n 500"
}

start_api A "BUSY_TIMEOUT_MS=0 RELOAD=0 python -m app.main" 8001 && run_writes A
start_api B "BUSY_TIMEOUT_MS=5000 RELOAD=0 python -m app.main" 8001 && {
    run_writes B
    log sqlite_08_concurrency "echo '======== run E (as B): 20 requests x 25 purchases'; $LOADTEST --method POST --path '/purchases/fast?db=writes' --n 20 --batch 25"
}
start_api C "BUSY_TIMEOUT_MS=0 uvicorn app.main:app --port 8001 --workers 4" 8001 && run_writes C
start_api D "BUSY_TIMEOUT_MS=5000 uvicorn app.main:app --port 8001 --workers 4" 8001 && run_writes D
stop_api
log sqlite_08_concurrency "echo '======== summary table check'; sqlite3 $DATA_DIR/writes.db 'SELECT COUNT(*) FROM purchases; SELECT SUM(num_purchases) FROM monthly_sales;'"

echo
echo "SQLite part done. Results are in runs/ and api/results_sqlite/."
echo "Next: bash scripts/run_duckdb.sh"
