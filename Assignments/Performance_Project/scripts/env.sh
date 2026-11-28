# env.sh -- paths every script uses. Sourced by the other scripts:
#     source scripts/env.sh

# this project folder (Assignments/Performance_Project)
PROJ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PROJ

# the professor's field guide, cloned outside my repo
export FG_SRC="$HOME/5303-Database-Field-Guide"
# the lab folder with its paths fixed up (see setup.sh)
export FIELD_GUIDE="$HOME/fg"
export FG="$FIELD_GUIDE"

# generated databases live outside the repo (they're hundreds of MB)
export DATA_DIR="$HOME/5303_data/sqlite"
export DUCKDB_DIR="$HOME/5303_data/duckdb"
export SCRATCH="$HOME/5303_data/scratch"

# where the logs of every run go (these get committed)
export RUNS="$PROJ/runs"
mkdir -p "$RUNS" "$DATA_DIR" "$DUCKDB_DIR" "$SCRATCH"

export PATH="$HOME/.duckdb/cli/latest:$HOME/bin:$PATH"
API="$PROJ/api"
export API

# activate the api venv if it exists
if [ -f "$API/.venv/bin/activate" ]; then
    # shellcheck disable=SC1091
    source "$API/.venv/bin/activate"
fi

# log NAME CMD... : run a command, show it, and save the output to runs/NAME.txt
log() {
    local name="$1"; shift
    {
        echo "\$ $*"
        bash -c "$*" 2>&1
        echo
    } | tee -a "$RUNS/$name.txt"
}

# start_api NAME "ENV=... command" PORT : start an API in the background, in
# its own process group, and wait until /health answers
start_api() {
    local name="$1" cmd="$2" port="$3"
    stop_api
    cd "$API" || return 1
    # the new session's leader writes its own pid: that pid is also the
    # process group id, so stop_api can kill the API and all its workers
    setsid bash -c "echo \$\$ > '$SCRATCH/api.pid'; exec env $cmd" > "$SCRATCH/api_$name.log" 2>&1 < /dev/null &
    cd - > /dev/null || return 1
    for _ in $(seq 1 90); do
        if curl -s "http://127.0.0.1:$port/health" > /dev/null; then
            echo "API $name up on port $port"
            return 0
        fi
        sleep 1
    done
    echo "API $name did not start. Its log:"; cat "$SCRATCH/api_$name.log"
    return 1
}

# stop_api : stop the API that start_api started (and all its workers)
stop_api() {
    if [ -f "$SCRATCH/api.pid" ]; then
        kill -- -"$(cat "$SCRATCH/api.pid")" 2> /dev/null
        rm -f "$SCRATCH/api.pid"
        sleep 3
    fi
}
