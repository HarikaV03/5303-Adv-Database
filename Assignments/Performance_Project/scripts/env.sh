# env.sh -- paths every script uses. Sourced by the other scripts:
#     source scripts/env.sh

# this project folder (Assignments/Performance_Project)
PROJ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# my repo folder on the Mac is "adv database" (with a space), which breaks
# paths in the commands below, so use a link to it with no space instead
if [[ "$PROJ" == *" "* ]]; then
    ln -sfn "$PROJ" "$HOME/.a02_project"
    PROJ="$HOME/.a02_project"
fi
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
    stop_api "$port"
    cd "$API" || return 1
    # python's os.setpgid(0, 0) puts it in its own process group (macOS has no setsid
    # command). The group leader writes its pid, so stop_api can kill the API
    # and all of its workers at once.
    python3 -c 'import os, sys; os.setpgid(0, 0); os.execvp("bash", ["bash", "-c", sys.argv[1]])' \
        "echo \$\$ > '$SCRATCH/api.pid'; exec env $cmd" > "$SCRATCH/api_$name.log" 2>&1 < /dev/null &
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

# stop_api [PORT] : stop the API that start_api started (and all its workers)
stop_api() {
    if [ -f "$SCRATCH/api.pid" ]; then
        kill -- -"$(cat "$SCRATCH/api.pid")" 2> /dev/null
        rm -f "$SCRATCH/api.pid"
        sleep 3
    fi
    # anything still listening on the port (works on macOS and Linux)
    if [ -n "$1" ]; then
        lsof -ti tcp:"$1" -sTCP:LISTEN 2> /dev/null | xargs kill 2> /dev/null
        sleep 1
    fi
}

# machine_info : CPU, cores, RAM and disk, on macOS or Linux
machine_info() {
    uname -srm
    if [ "$(uname)" = "Darwin" ]; then
        echo "CPU: $(sysctl -n machdep.cpu.brand_string)"
        echo "cores: $(sysctl -n hw.ncpu)"
        echo "RAM: $(( $(sysctl -n hw.memsize) / 1073741824 )) GB"
        sw_vers 2> /dev/null
    else
        lscpu | grep -E "Model name|^CPU\(s\)"
        free -h | head -2
    fi
    df -h "$HOME" | tail -1
}
export -f machine_info

# cores : how many CPU cores (nproc doesn't exist on macOS)
cores() { getconf _NPROCESSORS_ONLN; }
export -f cores
