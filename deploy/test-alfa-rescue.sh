#!/bin/sh
set -eu
SCRIPT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)/ALFA.sh
TEST_ROOT=$(mktemp -d)
trap 'rm -rf "$TEST_ROOT"' EXIT
exec 3>/dev/null

extract() {
    sed -n "/^$1() {/,/^}/p" "$SCRIPT"
}

run_case() {
    name=$1
    mock_http=$2
    target_mode=$3
    STATE="$TEST_ROOT/$name"
    mkdir -p "$STATE"
    TOKEN=test_token
    API=https://api.github.com/repos/lubaa17/kindle-pogoda-prywatna
    now=$(date +%s)
    target=$(((now + 780) / 1800 * 1800))
    [ "$target_mode" = match ] || target=$((target + 1800))
    SLOT=$target
    HTTP=
    log() { printf '%s\n' "$*" >> "$STATE/log"; }
    curl() { printf '%s' "$mock_http"; return 0; }
    fetch_file() {
        if [ "$1" = weather.meta ]; then
            printf 'v1 %s %s 123456 4567\n' "$target" "$(date +%s)" > "$2"
            HTTP=200
            return 0
        fi
        return 1
    }
    eval "$(extract dispatch_render)"
    eval "$(extract read_meta)"
    eval "$(extract rescue_slot)"
    set +e
    rescue_slot "$target"
    rc=$?
    set -e
    case "$name" in
      success)
        [ "$rc" -eq 0 ]
        grep -q 'RESCUE accepted' "$STATE/log"
        grep -q 'RESCUE metadata ready' "$STATE/log"
        ;;
      denied)
        [ "$rc" -eq 1 ]
        grep -q 'RESCUE denied - token requires Actions: write' "$STATE/log"
        ;;
      mismatch)
        [ "$rc" -eq 1 ]
        grep -q 'RESCUE deferred' "$STATE/log"
        ;;
    esac
    printf '%s: OK\n' "$name"
}

run_case success 204 match
run_case denied 403 match
run_case mismatch 204 mismatch
