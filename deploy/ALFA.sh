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
    log "INSTANCE LOCK unavailable - flock missing"
fi
log "START"
for p in /sys/class/rtc/rtc*/wakealarm /sys/power/state; do
    [ -e "$p" ] && log "AVAILABLE $p"
done
command -v rtcwake >/dev/null 2>&1 && log "rtcwake available"
ROT=/sys/class/graphics/fb0/rotate
OLD=$(cat "$ROT" 2>/dev/null) || exit 1
trap 'echo "$OLD" > "$ROT" 2>/dev/null; eips -c >/dev/null 2>&1' EXIT
echo 0 > "$ROT" || exit 1
LAST_FRAME=
LAST_BAT=unset
FIRST=1
while :; do
log "CYCLE START"
CYCLE_START=$(date +%s)
for tool in fbink convert magick python python3; do
    command -v "$tool" >/dev/null 2>&1 && log "GRAPHICS $tool available"
done
for p in /sys/class/power_supply/*/capacity; do
    [ -r "$p" ] && log "BATTERY $p=$(cat "$p")%"
done
if command -v lipc-get-prop >/dev/null 2>&1; then
    log "POWER $(lipc-get-prop com.lab126.powerd state 2>/dev/null)"
    log "BATTERY LIPC $(lipc-get-prop com.lab126.powerd battLevel 2>/dev/null)"
fi
if command -v ip >/dev/null 2>&1; then ip route >&3 2>/dev/null; fi
# Allow the network to reconnect after resume.
LOCAL_HM=$(TZ='CET-1CEST,M3.5.0,M10.5.0/3' date '+%H%M')
if [ "${LOCAL_HM#0}" -gt 100 ] && [ "${LOCAL_HM#0}" -lt 530 ]; then
    log "NIGHT PAUSE - retaining local image"
else
sleep 10
TOKEN=$(tr -d '\r\n' < "$BASE/alfa_token.txt" | sed 's/^\xef\xbb\xbf//')
if [ -n "$TOKEN" ] && command -v curl >/dev/null 2>&1; then
    if curl -fLsS --connect-timeout 15 --max-time 60 -H "Authorization: Bearer $TOKEN" -H 'Accept: application/vnd.github.raw+json' 'https://api.github.com/repos/lubaa17/kindle-pogoda-prywatna/contents/weather.png?ref=main' -o "$TMP" 2>&3; then
        SIG=$(od -An -tx1 -N8 "$TMP" | tr -d ' \n')
        if [ "$SIG" = 89504e470d0a1a0a ]; then
            if cmp -s "$TMP" "$BASE/weather.png"; then
                log "DOWNLOAD OK - unchanged"
            elif mv "$TMP" "$BASE/weather.png"; then
                log "DOWNLOAD OK - new image"
            else
                log "SAVE FAILED"
            fi
        else
            log "INVALID PNG"
        fi
    else
        log "DOWNLOAD FAILED"
    fi
else
    log "TOKEN EMPTY OR CURL MISSING"
fi
unset TOKEN
fi
rm -f "$TMP"
BAT=$(cat /sys/class/power_supply/max77696-battery/capacity 2>/dev/null)
case "$BAT" in ''|*[!0-9]*) BAT=$(lipc-get-prop com.lab126.powerd battLevel 2>/dev/null);; esac
case "$BAT" in ''|*[!0-9]*) BAT=unknown;; *) [ "$BAT" -le 100 ] 2>/dev/null || BAT=unknown;; esac
FRAME=$(cksum < "$BASE/weather.png" 2>/dev/null) || FRAME=
if [ -z "$FRAME" ] && [ -s "$BASE/weather.png" ]; then FRAME="cycle-$CYCLE_START"; fi
if [ -n "$FRAME" ]; then
    if [ "$FIRST" = 1 ] || [ "$FRAME" != "$LAST_FRAME" ]; then
        DISPLAY_MODE=failed
        if eips -g "$BASE/weather.png" -w gc16 -f >&3 2>&1; then
            DISPLAY_MODE=full-gc16
        else
            log "DISPLAY full-gc16 failed - trying regular refresh"
            if eips -g "$BASE/weather.png" >&3 2>&1; then
                DISPLAY_MODE=regular
            fi
        fi
        if [ "$DISPLAY_MODE" != failed ]; then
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
# Use Polish local time even on a Kindle configured to display UTC.
NOW=$(date +%s)
LOCAL=$(TZ='CET-1CEST,M3.5.0,M10.5.0/3' date '+%H %M %S')
set -- $LOCAL
HOUR=${1#0}
MINUTE=${2#0}
SECOND=${3#0}
case "${HOUR:-0}" in
    1|2|3|4) WAIT_MINUTES=$((330 - 60 * HOUR - MINUTE));;
    5) if [ "$MINUTE" -lt 30 ]; then WAIT_MINUTES=$((30 - MINUTE)); else WAIT_MINUTES=$((60 - MINUTE)); fi;;
    10|11|12|13|14|15|16|17) WAIT_MINUTES=$((30 - MINUTE % 30));;
    *) WAIT_MINUTES=$((60 - MINUTE));;
esac
DUE=$((NOW + 60 * WAIT_MINUTES - SECOND))
# The overnight wait can cross the CET/CEST change.
if [ "$WAIT_MINUTES" -gt 60 ]; then
    ARRIVAL_HOUR=$(TZ='CET-1CEST,M3.5.0,M10.5.0/3' date -d "@$DUE" +%H 2>/dev/null)
    case "$ARRIVAL_HOUR" in
        04) DUE=$((DUE + 3600));;
        06) DUE=$((DUE - 3600));;
    esac
fi
log "NEXT epoch=$DUE"
while :; do
    NOW=$(date +%s)
    REMAIN=$((DUE - NOW))
    [ "$REMAIN" -gt 0 ] || break
    if [ "$REMAIN" -lt 10 ]; then sleep "$REMAIN"; continue; fi
    ALARM=$(cat /sys/class/rtc/rtc0/wakealarm 2>/dev/null)
    if [ -n "$ALARM" ] && [ "$ALARM" != 0 ]; then
        log "RTC ALARM EXISTS alarm_epoch=$ALARM target_epoch=$DUE current_epoch=$NOW - waiting without overwrite"
        sleep 30
        continue
    fi
    log "RTC SUSPEND seconds=$REMAIN"
    sync
    rtcwake -d /dev/rtc0 -m mem -s "$REMAIN" >&3 2>&1
    RC=$?
    log "RTC RESUME exit=$RC"
    if [ "$RC" -ne 0 ]; then
        log "RTC BUSY OR FAILED - retry in 30 seconds"
        sleep 30
    elif [ "$(date +%s)" -lt "$((DUE - 5))" ]; then
        log "EARLY WAKE - retry in 30 seconds"
        sleep 30
    fi
done
done
