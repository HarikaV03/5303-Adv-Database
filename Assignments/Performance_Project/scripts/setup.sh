#!/usr/bin/env bash
# setup.sh -- one-time setup, on macOS (my laptop) or Linux. Safe to re-run.
#
#     bash scripts/setup.sh
#
# 1. clones the professor's field guide next to my repo
# 2. builds ~/fg: the lab folder with the dataset paths the lab expects
#    (the field guide moved datasets/store -> datasets/store2 and people_products,
#    so the lab's relative paths are broken in the clone)
# 3. installs the sqlite3 and duckdb command-line tools
# 4. makes the api venv and installs it

set -e
source "$(dirname "$0")/env.sh"

echo "== 1. field guide"
if [ ! -d "$FG_SRC/.git" ]; then
    git clone --depth 1 https://github.com/rugbyprof/5303-Database-Field-Guide "$FG_SRC"
else
    git -C "$FG_SRC" pull --ff-only || true
fi

echo "== 2. lab folder with fixed paths -> $FG"
rm -rf "$FG"
mkdir -p "$FG"
cp -r "$FG_SRC/assignments/performance_project/." "$FG/"
mkdir -p "$FG/datasets/store" "$FG/datasets/people_products"
cp -r "$FG_SRC/datasets/store2/generator" "$FG_SRC/datasets/store2/classroom" "$FG/datasets/store/"
cp -r "$FG_SRC/datasets/store/people_products/." "$FG/datasets/people_products/"
cp "$FG_SRC/reference/us_zips.csv" "$FG/datasets/people_products/"
ls "$FG/datasets/store" "$FG/datasets/people_products"

echo "== 3. command-line tools"
if [ "$(uname)" = "Darwin" ]; then
    # macOS already has sqlite3 in /usr/bin. DuckDB comes from Homebrew.
    if ! command -v duckdb > /dev/null; then
        if command -v brew > /dev/null; then
            brew install duckdb
        else
            mkdir -p "$HOME/bin"
            curl -fsSL -o /tmp/duckdb.zip https://github.com/duckdb/duckdb/releases/download/v1.4.1/duckdb_cli-osx-universal.zip
            unzip -o /tmp/duckdb.zip -d "$HOME/bin"
        fi
    fi
else
    if ! command -v sqlite3 > /dev/null; then
        sudo apt-get update -qq && sudo apt-get install -y -qq sqlite3
    fi
    if ! command -v duckdb > /dev/null; then
        curl -fsSL https://install.duckdb.org | sh
    fi
fi
export PATH="$HOME/.duckdb/cli/latest:$HOME/bin:$PATH"
sqlite3 --version
duckdb --version

echo "== 4. api venv"
cd "$API"
# the api needs Python 3.11+. macOS's built-in python3 can be 3.9, so pick
# the first newer one that's installed
PY=""
for v in python3.13 python3.12 python3.11 python3.14 python3; do
    if command -v "$v" > /dev/null && "$v" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
        PY="$v"; break
    fi
done
if [ -z "$PY" ]; then
    echo "Need Python 3.11 or newer (brew install python@3.13)"; exit 1
fi
echo "using $PY ($($PY --version))"
if [ ! -d .venv ]; then
    "$PY" -m venv .venv
fi
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -e ".[dev]"
python -c "import fastapi, duckdb, httpx; print('fastapi', fastapi.__version__, '| duckdb', duckdb.__version__)"

echo "== 5. QueryMux (for 03_connect, used by hand)"
pip install -q "git+https://github.com/rugbyprof/QueryMUX.git" 2> /dev/null \
    && echo "querymux installed in the api venv" || echo "querymux didn't install; it's only needed for one manual step"

echo
echo "setup done. Next: bash scripts/run_sqlite.sh"
