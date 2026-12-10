#!/bin/sh
sleep 5
BASE=/mnt/us
LOG="$BASE/alfa_test.log"
TMP="$BASE/weather.tmp"
exec 3>>"$LOG"
log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S %z')" "$*" >&3; }
log "START pid=$$"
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
CHANGED=0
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
sleep 10
TOKEN=$(tr -d '\r\n' < "$BASE/alfa_token.txt" | sed 's/^\xef\xbb\xbf//')
if [ -n "$TOKEN" ] && command -v curl >/dev/null 2>&1; then
    if curl -fLsS --connect-timeout 15 --max-time 60 -H "Authorization: Bearer $TOKEN" -H 'Accept: application/vnd.github.raw+json' 'https://api.github.com/repos/lubaa17/kindle-pogoda-prywatna/contents/weather.png?ref=main' -o "$TMP" 2>&3; then
        SIG=$(od -An -tx1 -N8 "$TMP" | tr -d ' \n')
        if [ "$SIG" = 89504e470d0a1a0a ]; then
            if cmp -s "$TMP" "$BASE/weather.png"; then
                log "DOWNLOAD OK - unchanged"
            elif mv "$TMP" "$BASE/weather.png"; then
                CHANGED=1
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
rm -f "$TMP"
BAT=$(cat /sys/class/power_supply/max77696-battery/capacity 2>/dev/null)
case "$BAT" in ''|*[!0-9]*) BAT=$(lipc-get-prop com.lab126.powerd battLevel 2>/dev/null);; esac
case "$BAT" in ''|*[!0-9]*) BAT=unknown;; *) [ "$BAT" -le 100 ] 2>/dev/null || BAT=unknown;; esac
FRAME=$(cksum < "$BASE/weather.png" 2>/dev/null) || FRAME=
if [ -z "$FRAME" ] && [ -s "$BASE/weather.png" ]; then FRAME="cycle-$CYCLE_START"; fi
if [ -n "$FRAME" ]; then
    if [ "$FIRST" = 1 ] || [ "$FRAME" != "$LAST_FRAME" ]; then
        if eips -g "$BASE/weather.png" -w gc16 -f >&3 2>&1 ||
           eips -g "$BASE/weather.png" >&3 2>&1; then
            LAST_FRAME=$FRAME
            FIRST=0
            LAST_BAT=unset
            log "DISPLAY accepted checksum/bytes=$FRAME"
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
# UTC slots 04:45 through 22:45; first cycle runs immediately.
NOW=$(date +%s)
DUE=$((NOW / 3600 * 3600 + 2700))
[ "$DUE" -gt "$NOW" ] || DUE=$((DUE + 3600))
while :; do
    H=$((DUE / 3600 % 24))
    [ "$H" -ge 4 ] && [ "$H" -le 22 ] && break
    DUE=$((DUE + 3600))
done
log "NEXT UTC epoch=$DUE"
while :; do
    NOW=$(date +%s)
    REMAIN=$((DUE - NOW))
    [ "$REMAIN" -gt 0 ] || break
    if [ "$REMAIN" -lt 10 ]; then sleep "$REMAIN"; continue; fi
    ALARM=$(cat /sys/class/rtc/rtc0/wakealarm 2>/dev/null)
    if [ -n "$ALARM" ] && [ "$ALARM" != 0 ]; then
        log "RTC ALARM EXISTS - waiting without overwrite"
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
