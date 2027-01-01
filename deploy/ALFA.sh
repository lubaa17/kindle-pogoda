#!/bin/sh
sleep 5
BASE=/mnt/us
LOG="$BASE/alfa_test.log"
TMP="$BASE/weather.tmp"
exec 3>>"$LOG"
log() { printf '%s pid=%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S %z')" "$$" "$*" >&3; }
if command -v flock >/dev/null 2>&1; then
    exec 9>/tmp/alfa.lock
    if ! flock -n 9; then
        log "START skipped - another ALFA instance holds the lock"
        exit 1
    fi
else
    # /tmp is cleared on reboot. Fail closed if a previous owner still exists.
    if ! ln -s "$$" /tmp/alfa.instance 2>/dev/null; then
        log "START skipped - instance marker exists"
        exit 1
    fi
    OWN_MARKER=1
fi
STATE=/tmp/alfa-wake.$$
mkdir -m 700 "$STATE" || exit 1
STOP_LISTENER=
cleanup() {
    if [ -n "$STOP_LISTENER" ]; then
        kill "$STOP_LISTENER" 2>/dev/null
        wait "$STOP_LISTENER" 2>/dev/null
    fi
    if [ -n "${LISTENER_READER:-}" ]; then kill "$LISTENER_READER" 2>/dev/null; wait "$LISTENER_READER" 2>/dev/null; fi
    [ "${OWN_MARKER:-0}" != 1 ] || rm -f /tmp/alfa.instance
    rm -rf "$STATE"
    echo "$OLD" > "$ROT" 2>/dev/null
}
rotate_log() {
    bytes=$(wc -c < "$LOG" 2>/dev/null) || return
    if [ "$bytes" -ge 262144 ]; then
        # Preserve the open append descriptor used by the powerd listener.
        cp "$LOG" "$LOG.1" && : > "$LOG"
    fi
}
rotate_log
log "START ALFA-40-r7c-RESCUE-SLOT-FIX"
for p in /sys/class/rtc/rtc*/wakealarm /sys/power/state; do
    [ -e "$p" ] && log "AVAILABLE $p"
done
command -v rtcwake >/dev/null 2>&1 && log "rtcwake available"
ROT=/sys/class/graphics/fb0/rotate
OLD=$(cat "$ROT" 2>/dev/null) || exit 1
trap cleanup EXIT
trap 'exit 1' HUP TERM INT
echo 0 > "$ROT" || exit 1
FORCE_FILE="$BASE/ALFA-ODSWIEZ.txt"
LAST_FRAME=
LAST_DRAW=0
STATUS_ICON=
MISSED=0
LAST_BAT=unset
FIRST=1
CLEAN_PENDING=1
# powerd can put the Kindle back to sleep independently after an early wake.
# Register our remaining deadline in its readyToSuspend window as well.
watch_suspend() {
    while IFS= read -r event; do
        case "$event" in *readyToSuspend*)
            read -r target < "$STATE/target" || continue
            delta=$((target - $(date +%s)))
            [ "$delta" -gt 0 ] || delta=5
            existing=$(cat /sys/class/rtc/rtc0/wakealarm 2>/dev/null)
            rtc_now=$(cat /sys/class/rtc/rtc0/since_epoch 2>/dev/null)
            case "$existing:$rtc_now" in *[!0-9:]*|:*|*:) ;; *)
                earlier=$((existing-rtc_now))
                if [ "$earlier" -gt 0 ] && [ "$earlier" -lt "$delta" ]; then delta=$earlier; fi;;
            esac
            if lipc-set-prop -i com.lab126.powerd rtcWakeup "$delta" >&3 2>&1; then
                log "POWERD WAKE requested seconds=$delta target=$target"
            else
                log "POWERD WAKE failed target=$target"
            fi;;
        esac
    done
}
if command -v lipc-wait-event >/dev/null && command -v lipc-set-prop >/dev/null &&
   mkfifo "$STATE/events"; then
    lipc-wait-event -m com.lab126.powerd readyToSuspend > "$STATE/events" 2>&3 &
    STOP_LISTENER=$!
    watch_suspend < "$STATE/events" &
    LISTENER_READER=$!
fi
set_target() {
    printf '%s\n' "$1" > "$STATE/next" && mv "$STATE/next" "$STATE/target"
}
short_wait() {
    left=$((DUE - $(date +%s)))
    [ "$left" -gt 0 ] || return 0
    cap=${1:-15}
    [ "$left" -le "$cap" ] || left=$cap
    sleep "$left"
}
wait_until() {
    DUE=$1
    set_target "$DUE"
    last_alarm=
    backoff=15
while :; do
    if [ "${2:-}" = scheduled ] && [ -f "$FORCE_FILE" ]; then break; fi
    NOW=$(date +%s)
    REMAIN=$((DUE - NOW))
    [ "$REMAIN" -gt 0 ] || break
    if [ "$REMAIN" -lt 10 ]; then sleep "$REMAIN"; continue; fi
    ALARM=$(cat /sys/class/rtc/rtc0/wakealarm 2>/dev/null)
    if [ -n "$ALARM" ] && [ "$ALARM" != 0 ]; then
        if [ "$last_alarm" != "$ALARM" ]; then
            log "RTC ALARM EXISTS alarm_epoch=$ALARM target_epoch=$DUE"
            last_alarm=$ALARM
        fi
        short_wait "$backoff"
        [ "$backoff" -ge 60 ] || backoff=$((backoff * 2))
        continue
    fi
    last_alarm=
    log "RTC SUSPEND seconds=$REMAIN"
    sync
    rtcwake -d /dev/rtc0 -m mem -s "$REMAIN" >&3 2>&1
    RC=$?
    log "RTC RESUME exit=$RC"
    if [ "$RC" -ne 0 ]; then
        log "RTC BUSY OR FAILED - rechecking deadline"
        short_wait "$backoff"
        [ "$backoff" -ge 60 ] || backoff=$((backoff * 2))
    elif [ "$(date +%s)" -lt "$((DUE - 5))" ]; then
        log "EARLY WAKE - rechecking deadline"
        short_wait "$backoff"
        [ "$backoff" -ge 60 ] || backoff=$((backoff * 2))
    fi
done
}
WARSAW='CET-1CEST,M3.5.0,M10.5.0/3'
API=https://api.github.com/repos/lubaa17/kindle-pogoda-prywatna
wait_wifi() {
    command -v ip >/dev/null 2>&1 || return 0
    ticks=0
    while ! ip route 2>/dev/null | grep -q '^default .*dev wlan0'; do
        if [ "$ticks" = 3 ] && [ "$wifi_tried" = 0 ] && command -v wpa_cli >/dev/null 2>&1; then
            wifi_tried=1
            if wpa_cli -i wlan0 status 2>/dev/null | grep -q '^wpa_state=DISCONNECTED$'; then
                if wpa_cli -i wlan0 reconnect 2>/dev/null | grep -q '^OK'; then
                    log "WIFI reconnect requested"
                fi
            fi
        fi
        if [ "$ticks" -ge 6 ]; then
            log "WIFI route unavailable after 6s - trying HTTPS"
            ip route >&3 2>/dev/null
            return
        fi
        sleep 1
        ticks=$((ticks+1))
    done
}
fetch_file() {
    fetch_started=$(date +%s)
    max_time=${3:-20}
    HTTP=$(curl -fLsS --connect-timeout 7 --max-time "$max_time" -o "$2" -w '%{http_code}' \
        -H "Authorization: Bearer $TOKEN" -H 'Accept: application/vnd.github.raw+json' \
        -H 'Cache-Control: no-cache' "$API/contents/$1?ref=main" 2>&3)
    result=$?
    log "HTTP file=$1 status=$HTTP seconds=$(($(date +%s)-fetch_started))"
    if [ "$result" != 0 ]; then
        log "FETCH $1 http=$HTTP curl=$result"
        case "$HTTP" in 401|403) return 2;; esac
        return 1
    fi
}
# Match the production workflow's 13-minute lead when choosing a display slot.
# At 13:53, for example, the target is 14:00 (not the already-started 13:30 slot).
display_target_slot() {
    now=$1
    echo $(((now + 780) / 1800 * 1800))
}
# Request a one-time render if GitHub's scheduled run missed this display slot.
# The private workflow validates rescue_slot and refuses stale or wrong slots.
dispatch_render() {
    target=$1
    marker="$STATE/dispatch.$target"
    now_dispatch=$(date +%s)
    # The server computes the same 13-minute-lead slot. Dispatch only when
    # its target is exactly the slot this Kindle cycle is trying to display.
    expected_target=$(((now_dispatch + 780) / 1800 * 1800))
    if [ "$expected_target" != "$target" ]; then
        log "RESCUE deferred slot=$target server_target=$expected_target"
        return 1
    fi
    if [ -f "$marker" ]; then
        read -r dispatch_state dispatch_time < "$marker"
        if [ "$dispatch_state" = accepted ] && [ "$now_dispatch" -ge "$dispatch_time" ] &&
           [ "$((now_dispatch-dispatch_time))" -lt 900 ]; then
            return 0
        fi
        if [ "$dispatch_state" = denied ]; then
            return 2
        fi
        rm -f "$marker"
    fi
    payload=$(printf '{"ref":"main","inputs":{"rescue_slot":"%s"}}' "$target")
    dispatch_started=$now_dispatch
    HTTP=$(curl -sS --connect-timeout 7 --max-time 20 -o "$STATE/dispatch-response" -w '%{http_code}' \
        -X POST -H "Authorization: Bearer $TOKEN" \
        -H 'Accept: application/vnd.github+json' \
        -H 'X-GitHub-Api-Version: 2022-11-28' \
        -H 'Content-Type: application/json' --data "$payload" \
        "$API/actions/workflows/private-weather.yml/dispatches" 2>&3)
    result=$?
    log "HTTP dispatch status=$HTTP curl=$result slot=$target seconds=$(($(date +%s)-dispatch_started))"
    if [ "$result" -eq 0 ] && [ "$HTTP" = 204 ]; then
        printf 'accepted %s\n' "$dispatch_started" > "$marker"
        log "RESCUE accepted slot=$target"
        return 0
    fi
    if [ "$HTTP" = 401 ] || [ "$HTTP" = 403 ]; then
        printf 'denied %s\\n' "$dispatch_started" > "$marker"
        log "RESCUE denied - token requires Actions: write; slot=$target"
        return 2
    fi
    log "RESCUE request failed; a later cycle may retry slot=$target"
    return 1
}
read_meta() {
    expected=
    published_slot=
    fetch_file weather.meta "$STATE/meta" 10
    meta_fetch_status=$?
    [ "$meta_fetch_status" -eq 0 ] || return "$meta_fetch_status"
    read -r version published_slot generated crc size extra < "$STATE/meta" || return 1
    case "$published_slot:$generated:$crc:$size" in *[!0-9:]*|:*|*:|*::*)
        log "INVALID metadata"; return 1;;
    esac
    [ "$version" = v1 ] && [ -z "$extra" ] || return 1
    expected="$crc $size"
    now_sync=$(date +%s)
    if [ "$generated" -gt "$((now_sync + 300))" ] || [ "$generated" -lt "$((published_slot - 900))" ]; then
        log "INVALID metadata time"
        return 1
    fi
}
rescue_slot() {
    target=$1
    dispatch_render "$target" || return $?
    deadline=$(($(date +%s) + 180))
    while [ "$(date +%s)" -lt "$deadline" ]; do
        if read_meta; then
            if [ "$published_slot" = "$target" ]; then
                log "RESCUE metadata ready slot=$target"
                return 0
            fi
        else
            status=$?
            [ "$status" != 2 ] || return 2
        fi
        remaining=$((deadline - $(date +%s)))
        [ "$remaining" -gt 0 ] || break
        [ "$remaining" -le 10 ] || remaining=10
        sleep "$remaining"
    done
    log "RESCUE timeout slot=$target after 180s"
    return 1
}
sync_board() {
    expected=
    reason=network
    published_slot=
    read_meta
    status=$?
    if [ "$status" -ne 0 ]; then
        [ "$status" != 2 ] || return 2
        if [ "$HTTP" = 404 ]; then log "META missing - requesting rescue render"; fi
        rescue_slot "$SLOT" || return $?
        read_meta || return $?
    fi
    if [ "$published_slot" -lt "$SLOT" ]; then
        reason=late
        log "META stale published=$published_slot needed=$SLOT - requesting rescue render"
        rescue_slot "$SLOT" || return $?
        read_meta || return $?
    fi
    if [ -s "$BASE/weather.png" ] && [ -f "$STATE/accepted" ] &&
       read -r accepted < "$STATE/accepted" && [ "$generated" -lt "$accepted" ]; then
        log "SYNC older publication ignored"
        return 1
    fi
    if [ "$FORCE_FETCH" = 0 ] && [ -f "$BASE/weather.png" ] && [ "$(cksum < "$BASE/weather.png")" = "$expected" ]; then
        verified_frame=$expected
        log "DOWNLOAD skipped - local image verified slot=$published_slot generated=$generated"
        echo "$generated" > "$STATE/accepted"
        [ "$published_slot" -ge "$SLOT" ]
        return
    fi
    fetch_file weather.png "$TMP" || return $?
    if [ -n "$expected" ] && [ "$(cksum < "$TMP")" != "$expected" ]; then
        log "PNG checksum mismatch - retaining last image"
        return 1
    fi
    SIG=$(od -An -tx1 -N8 "$TMP" | tr -d ' \n')
    END=$(tail -c 12 "$TMP" | od -An -tx1 | tr -d ' \n')
    [ "$SIG:$END" = 89504e470d0a1a0a:0000000049454e44ae426082 ] || { log "INVALID PNG"; return 1; }
    if cmp -s "$TMP" "$BASE/weather.png"; then
        log "DOWNLOAD OK - unchanged slot=${published_slot:-unknown}"
    else
        mv "$TMP" "$BASE/weather.png" || return 1
        log "DOWNLOAD OK - new image slot=${published_slot:-unknown}"
    fi
    verified_frame=$expected
    if [ -n "$expected" ]; then echo "$generated" > "$STATE/accepted"; fi
    if [ "$FORCE_FETCH" = 1 ]; then FIRST=1; FORCE_FETCH=0; fi
    [ -n "$published_slot" ] && [ "$published_slot" -ge "$SLOT" ]
}
show_board() {
    BAT=$(cat /sys/class/power_supply/max77696-battery/capacity 2>/dev/null)
    case "$BAT" in ''|*[!0-9]*) BAT=$(lipc-get-prop com.lab126.powerd battLevel 2>/dev/null);; esac
    case "$BAT" in ''|*[!0-9]*) BAT=unknown;; *) [ "$BAT" -le 100 ] 2>/dev/null || BAT=unknown;; esac
    log "BATTERY percent=$BAT"
    FRAME=$verified_frame
    if [ -z "$FRAME" ]; then FRAME=$(cksum < "$BASE/weather.png" 2>/dev/null) || FRAME=; fi
    if [ -z "$FRAME" ] && [ -s "$BASE/weather.png" ]; then FRAME="cycle-$CYCLE_START"; fi
    if [ -n "$FRAME" ]; then
        # Refresh a stuck image at most once per 3 h, without waking early.
        if [ "$FIRST" = 1 ] || [ "$FRAME" != "$LAST_FRAME" ] ||
           { [ "$CLEAN_PENDING" = 1 ] && [ -n "$verified_frame" ]; } ||
           [ "$(( $(date +%s) - LAST_DRAW ))" -ge 10800 ]; then
            # Single clear on startup or explicit request, only with verified data.
            if [ "$CLEAN_PENDING" = 1 ] && [ -n "$verified_frame" ] && [ -s "$BASE/weather.png" ]; then
                CLEAN_PENDING=0
                if eips -c >&3 2>&1; then
                    log "PANEL clear accepted"
                    sleep 1
                else
                    log "PANEL clear unavailable"
                fi
            fi
            DISPLAY_MODE=failed
            if eips -g "$BASE/weather.png" -w gc16 -f >&3 2>&1; then
                DISPLAY_MODE=full-gc16
            else
                log "DISPLAY full-gc16 failed - trying regular refresh"
                if eips -g "$BASE/weather.png" >&3 2>&1; then
                    DISPLAY_MODE=regular
                fi
            fi
            if [ "$DISPLAY_MODE" = failed ]; then
                log "DISPLAY retry from local PNG"
                sleep 2
                if eips -g "$BASE/weather.png" -w gc16 -f >&3 2>&1; then DISPLAY_MODE=retry-gc16; fi
            fi
            if [ "$DISPLAY_MODE" != failed ]; then
                STATUS_ICON=
                LAST_DRAW=$(date +%s)
                LAST_FRAME=$FRAME
                FIRST=0
                LAST_BAT=unset
                log "DISPLAY accepted mode=$DISPLAY_MODE checksum/bytes=$FRAME"
            else
                FIRST=1
                log "DISPLAY FAILED checksum/bytes=$FRAME"
            fi
        else
            log "DISPLAY unchanged checksum/bytes=$FRAME"
        fi
        if [ "$FIRST" = 0 ] && [ "$LAST_BAT" != "$BAT" ] &&
           [ -r "$BASE/alfa_battery/$BAT.png" ]; then
            if eips -g "$BASE/alfa_battery/$BAT.png" -x 744 -y 2 >&3 2>&1; then
                LAST_BAT=$BAT
                log "BATTERY OVERLAY value=$BAT"
            fi
        fi
    fi
}
while :; do
rotate_log
log "CYCLE START"
reason=network
paused=0
CYCLE_START=$(date +%s)
wifi_tried=0
verified_frame=
board_shown=0
# Pick the most recent slot on startup or after a missed wake.
set -- $(TZ="$WARSAW" date -d "@$CYCLE_START" '+%H %M %S')
[ "$#" = 3 ] || set -- $(TZ="$WARSAW" date "+%H %M %S")
h=${1#0}; m=${2#0}; sec=${3#0}
hm=$((100*h+m))
age=$((60 * (m % 30) + sec))
SLOT=$((CYCLE_START-age))
confirmed=0
manual=0
if [ -f "$FORCE_FILE" ] && rm "$FORCE_FILE"; then manual=1; fi
if [ "$manual" = 0 ] && [ "$hm" -ge 112 ] && [ "$hm" -lt 530 ]; then
    paused=1
    log "NIGHT PAUSE - retaining local image"
else
    priority=0
    if [ "$hm" -ge 100 ] && [ "$hm" -lt 112 ] ||
       [ "$hm" -ge 530 ] && [ "$hm" -lt 600 ]; then priority=1; fi
    FORCE_FETCH=0
    if [ "$manual" = 1 ]; then FORCE_FETCH=1; CLEAN_PENDING=1; fi
    if [ "$FORCE_FETCH" = 1 ]; then
        log "FORCE fetch and full redraw manual=$manual"
        FIRST=1
    fi
    TOKEN=$(tr -d '\r\n' < "$BASE/alfa_token.txt")
    TOKEN=${TOKEN#"$(printf '\357\273\277')"}
    confirmed=0
    if [ -z "$TOKEN" ]; then reason=access; fi
    if [ -n "$TOKEN" ] && command -v curl >/dev/null 2>&1; then
        attempt=0
        while :; do
            verified_frame=
            attempt_start=$(date +%s)
            wait_wifi
            NOW=$(date +%s)
            SLOT=$(display_target_slot "$NOW")
            log "ATTEMPT n=$((attempt+1)) route_wait=$(($(date +%s)-attempt_start)) slot=$SLOT"
            if sync_board; then
                confirmed=1
                log "SYNC confirmed slot=$SLOT"
                break
            else
                status=$?
            fi
            if [ "$status" = 2 ]; then reason=access; log "ACCESS denied - check token or GitHub limit"; break; fi
            if [ "$board_shown" = 0 ] || [ "$FIRST" = 1 ] || [ "$verified_frame" != "$LAST_FRAME" ]; then
                show_board
                board_shown=1
            fi
            attempt=$((attempt+1))
            now=$(date +%s)
            # Deadlines relative to the slot prevent retries from drifting into the next cycle.
            [ "$manual" = 0 ] || break
            if [ "$priority" = 1 ]; then
                offsets="60 180 360 630"
                [ "$hm" -lt 530 ] || offsets="$offsets 1080"
            elif [ "$reason" = late ]; then
                offsets="900"
            else
                offsets="600"
            fi
            retry=0
            for offset in $offsets; do
                candidate=$((SLOT+offset))
                if [ "$candidate" -gt "$((now+10))" ]; then retry=$candidate; break; fi
            done
            [ "$retry" -gt 0 ] && [ "$attempt" -le 5 ] || break
            log "SYNC pending slot=$SLOT retry=$retry"
            wait_until "$retry"
        done
    fi
    [ "$confirmed" = 1 ] || log "SYNC unconfirmed slot=$SLOT - keeping latest available image"
    unset TOKEN
fi
[ ! -f "$TMP" ] || rm -f "$TMP"
if [ "$confirmed" = 1 ]; then
    MISSED=0
    if [ -n "$STATUS_ICON" ]; then FIRST=1; fi
elif [ "$paused" = 0 ]; then
    MISSED=$((MISSED+1))
fi
if [ "$board_shown" = 0 ] || [ "$FIRST" = 1 ] || [ "$confirmed" = 1 ]; then show_board; fi
# Replace the city only after two missed cycles or explicit access failure.
if [ "$paused" = 0 ] && [ "$confirmed" = 0 ] &&
   { [ "$MISSED" -ge 2 ] || [ "$reason" = access ]; } &&
   [ "$STATUS_ICON" != "$reason" ] && [ -f "$BASE/alfa_status/$reason.png" ]; then
    if eips -g "$BASE/alfa_status/$reason.png" -x 0 -y 0 >&3 2>&1; then
        STATUS_ICON=$reason
        log "STATUS $reason missed=$MISSED"
    fi
fi
# Use Polish local time even on a Kindle configured to display UTC.
NOW=$(date +%s)
LOCAL=$(TZ="$WARSAW" date -d "@$NOW" '+%H %M %S' 2>/dev/null) || LOCAL=$(TZ="$WARSAW" date '+%H %M %S')
set -- $LOCAL
HOUR=${1#0}
MINUTE=${2#0}
SECOND=${3#0}
WAIT_MINUTES=$((30 - MINUTE % 30))
if [ "$HOUR" -ge 1 ] && [ "$HOUR" -le 5 ]; then
    until_morning=$((330 - 60 * HOUR - MINUTE))
    if [ "$until_morning" -gt 0 ]; then WAIT_MINUTES=$until_morning; fi
fi
DUE=$((NOW + 60 * WAIT_MINUTES - SECOND))
# The overnight wait can cross the CET/CEST change.
if [ "$WAIT_MINUTES" -gt 30 ]; then
    ARRIVAL_HOUR=$(TZ='CET-1CEST,M3.5.0,M10.5.0/3' date -d "@$DUE" +%H 2>/dev/null)
    case "$ARRIVAL_HOUR" in
        04) DUE=$((DUE + 3600));;
        06) DUE=$((DUE - 3600));;
    esac
fi
# Delay normal slots by three minutes. Keep 01:00 and 05:30 exact.
NEXT_HM=$(TZ="$WARSAW" date -d "@$DUE" +%H%M 2>/dev/null)
case "$NEXT_HM" in
    0100|0530|'') ;;
    *) DUE=$((DUE+180));;
esac
log "NEXT epoch=$DUE"
wait_until "$DUE" scheduled
done