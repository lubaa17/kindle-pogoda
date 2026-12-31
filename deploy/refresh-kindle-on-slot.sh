#!/bin/sh
set -eu

if [ "$#" -lt 3 ] || [ "$#" -gt 4 ]; then
    echo "Użycie: $0 właściciel/repo plik_tokenu ścieżka_do_weather.png [program_wyświetlający]" >&2
    exit 2
fi

repo=$1
token_file=$2
output=$3
display_program=${4:-}

# The production board has half-hour slots. Accept a delayed cron start for
# up to 10 minutes after a slot, or a start in the final 90 seconds before it.
# Unix half-hour boundaries align with Europe/Warsaw in both standard and DST time.
start=$(date +%s)
phase=$((start % 1800))
if [ "$phase" -le 600 ]; then
    target=$((start - phase))
elif [ $((1800 - phase)) -le 90 ]; then
    target=$((start + 1800 - phase))
else
    exit 0
fi

pending=$(mktemp "$output.pending.XXXXXX")
trap 'rm -f "$pending"' EXIT
trap 'exit 1' HUP INT TERM

sh "$(dirname "$0")/fetch-kindle-weather.sh" "$repo" "$token_file" "$pending"
if cmp -s "$pending" "$output"; then
    exit 0
fi

remaining=$((target - $(date +%s)))
if [ "$remaining" -gt 0 ]; then
    sleep "$remaining"
fi

if [ -n "$display_program" ]; then
    "$display_program" "$pending"
else
    command -v eips >/dev/null 2>&1 || {
        echo "Brak eips. Podaj program wyświetlający jako czwarty argument." >&2
        exit 1
    }
    hour=$(date +%H)
    minute=$(date +%M)
    # A full waveform refresh twice daily limits ghosting without forcing
    # an expensive full refresh on every half-hour update.
    if [ "$minute" = "00" ] && { [ "$hour" = "00" ] || [ "$hour" = "12" ]; }; then
        eips -f -g "$pending"
    else
        eips -g "$pending"
    fi
fi

# Commit the local copy only after the display command succeeds. A failed
# display therefore cannot make the next run mistake an old screen for a new one.
mv -f "$pending" "$output"
