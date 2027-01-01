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
    meta_mode=${4:-missing}
    STATE="$TEST_ROOT/$name"
    BASE="$STATE/base"
    mkdir -p "$STATE" "$BASE"
    TOKEN=test_token
    API=https://api.github.com/repos/lubaa17/kindle-pogoda-prywatna
    # Freeze time at 13:53 Europe/Warsaw. The Kindle must target 14:00,
    # not the already-started 13:30 slot.
    now=$(TZ=Europe/Warsaw date -d '2027-01-01 13:53:00' +%s)
    date() {
        if [ "${1:-}" = +%s ]; then printf '%s\n' "$now"; else command date "$@"; fi
    }
    eval "$(extract display_target_slot)"
    NOW=$now
    SLOT=$(display_target_slot "$NOW")
    [ "$target_mode" = match ] || SLOT=$((SLOT + 1800))
    printf 'known-good-board' > "$BASE/weather.png"
    set -- $(cksum < "$BASE/weather.png")
    local_crc=$1
    local_size=$2
    meta_fetches=0
    HTTP=
    log() { printf '%s\n' "$*" >> "$STATE/log"; }
    curl() { printf x >> "$STATE/dispatch.calls"; printf '%s' "$mock_http"; return 0; }
    fetch_file() {
        if [ "$1" != weather.meta ]; then return 1; fi
        meta_fetches=$((meta_fetches + 1))
        if [ "$meta_fetches" -eq 1 ]; then
            if [ "$meta_mode" = denied ]; then
                HTTP=403
                return 2
            fi
            HTTP=404
            return 1
        fi
        printf 'v1 %s %s %s %s\n' "$SLOT" "$now" "$local_crc" "$local_size" > "$2"
        HTTP=200
        return 0
    }
    FORCE_FETCH=0
    verified_frame=
    eval "$(extract dispatch_render)"
    eval "$(extract read_meta)"
    eval "$(extract rescue_slot)"
    eval "$(extract sync_board)"
    set +e
    sync_board
    rc=$?
    set -e
    case "$name" in
      success)
        [ "$rc" -eq 0 ]
        [ "$SLOT" -eq "$(((now + 780) / 1800 * 1800))" ]
        [ "$SLOT" -ne "$((now - now % 1800))" ]
        [ "$meta_fetches" -ge 3 ]
        grep -q 'RESCUE accepted' "$STATE/log"
        grep -q 'RESCUE metadata ready' "$STATE/log"
        grep -q 'DOWNLOAD skipped - local image verified' "$STATE/log"
        ;;
      denied)
        rm -f "$STATE/dispatch.calls" "$STATE"/dispatch.*
        set +e
        dispatch_render "$SLOT"
        denied_rc=$?
        set -e
        [ "$denied_rc" -eq 2 ]
        grep -q 'RESCUE denied - token requires Actions: write' "$STATE/log"
        [ "$(wc -c < "$STATE/dispatch.calls")" -eq 1 ]
        set +e
        dispatch_render "$SLOT"
        second_rc=$?
        set -e
        [ "$second_rc" -eq 2 ]
        [ "$(wc -c < "$STATE/dispatch.calls")" -eq 1 ]
        rm -f "$STATE/dispatch.calls" "$STATE"/dispatch.*
        set +e
        rescue_slot "$SLOT"
        rescue_rc=$?
        set -e
        [ "$rescue_rc" -eq 2 ]
        [ "$(wc -c < "$STATE/dispatch.calls")" -eq 1 ]
        ;;
      mismatch)
        [ "$rc" -eq 1 ]
        grep -q 'RESCUE deferred' "$STATE/log"
        ;;
      contents-denied)
        [ "$rc" -eq 2 ]
        [ "$meta_fetches" -eq 1 ]
        ! grep -q 'RESCUE accepted' "$STATE/log"
        ;;
    esac
    printf '%s: OK\n' "$name"
}

run_case success 204 match
run_case denied 403 match
run_case mismatch 204 mismatch
run_case contents-denied 204 match denied
