#!/bin/sh
set -eu

if [ "$#" -ne 4 ]; then
    echo "Użycie: $0 właściciel/repo plik_tokenu ścieżka_do_weather.png program_wyświetlający" >&2
    exit 2
fi

# Timer uruchamia skrypt w ostatniej minucie godziny.
start=$(date +%s)
seconds_to_hour=$((3600 - start % 3600))
[ "$seconds_to_hour" -le 60 ] || exit 0
target=$((start + seconds_to_hour))

pending=$(mktemp "$3.pending.XXXXXX")
trap 'rm -f "$pending"' EXIT
trap 'exit 1' HUP INT TERM
sh "$(dirname "$0")/fetch-kindle-weather.sh" "$1" "$2" "$pending"
if cmp -s "$pending" "$3"; then
    exit 0
fi

remaining=$((target - $(date +%s)))
[ "$remaining" -ge 0 ] || exit 0
sleep "$remaining"
[ "$(date +%s)" -eq "$target" ] || exit 0
"$4" "$pending"
mv -f "$pending" "$3"
