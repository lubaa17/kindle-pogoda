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

case "$repo" in
    *[!A-Za-z0-9_./-]*|/*|*/|*/*/*) exit 2 ;;
    */*) ;;
    *) exit 2 ;;
esac
token=''
IFS= read -r token < "$token_file" || [ -n "$token" ]
case "$token" in
    ''|*[!A-Za-z0-9_]*) exit 2 ;;
esac

# Match the private workflow's slot calculation exactly (13-minute lead).
start=$(date +%s)
phase=$((start % 1800))
target=$(((start + 780) / 1800 * 1800))
# Accept the final 90 seconds before a slot and up to 10 minutes after it.
if [ "$phase" -gt 600 ] && [ $((1800 - phase)) -gt 90 ]; then
    exit 0
fi

github_curl() {
    printf 'header = "Authorization: Bearer %s"\n' "$token" |
        curl --config - --fail --silent --show-error --connect-timeout 8 --max-time 25 "$@"
}

meta_tmp=$(mktemp "$output.meta.XXXXXX")
pending=$(mktemp "$output.pending.XXXXXX")
trap 'rm -f "$meta_tmp" "$pending"' EXIT
trap 'exit 1' HUP INT TERM

meta_url="https://api.github.com/repos/$repo/contents/weather.meta"
image_url="https://api.github.com/repos/$repo/contents/weather.png"
dispatch_url="https://api.github.com/repos/$repo/actions/workflows/private-weather.yml/dispatches"

read_target_meta() {
    if ! github_curl --retry 2 --retry-delay 2 \
        -H 'Accept: application/vnd.github.raw+json' -o "$meta_tmp" "$meta_url"; then
        return 1
    fi
    version=''
    stamp=''
    generated=''
    expected_crc=''
    expected_size=''
    IFS=' ' read -r version stamp generated expected_crc expected_size < "$meta_tmp" || return 1
    [ "$version" = "v1" ] && [ "$stamp" = "$target" ] &&
        [ -n "$expected_crc" ] && [ -n "$expected_size" ]
}

# If the scheduled workflow already published this slot, reuse it. Otherwise
# ask GitHub to render it now; this makes the Kindle the reliable scheduler.
if ! read_target_meta; then
    payload=$(printf '{"ref":"main","inputs":{"rescue_slot":"%s"}}' "$target")
    if ! github_curl -H 'Accept: application/vnd.github+json' \
        -H 'X-GitHub-Api-Version: 2022-11-28' \
        -H 'Content-Type: application/json' -X POST --data "$payload" "$dispatch_url"; then
        echo "Nie udało się potwierdzić żądania generowania; sprawdzam publikację." >&2
    fi

    ready=0
    attempt=0
    while [ "$attempt" -lt 18 ]; do
        if read_target_meta; then
            ready=1
            break
        fi
        attempt=$((attempt + 1))
        [ "$attempt" -lt 18 ] && sleep 10
    done
    [ "$ready" -eq 1 ] || {
        echo "GitHub nie opublikował obrazu dla slotu $target w ciągu 3 minut." >&2
        exit 1
    }
fi

# Download only after metadata confirms the exact requested display slot.
sh "$(dirname "$0")/fetch-kindle-weather.sh" "$repo" "$token_file" "$pending"
command -v cksum >/dev/null 2>&1 || {
    echo "Brak polecenia cksum potrzebnego do kontroli obrazu." >&2
    exit 1
}
set -- $(cksum "$pending")
[ "$1" = "$expected_crc" ] && [ "$2" = "$expected_size" ] || {
    echo "PNG nie pasuje do weather.meta; zachowuję poprzedni ekran." >&2
    exit 1
}

# Always invoke the display command for this slot, even if the PNG bytes are
# unchanged. A matching local file alone does not prove that the e-ink screen
# was refreshed during the previous cycle.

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
    # Full waveform refresh twice daily; partial refresh for normal cycles.
    if [ "$minute" = "00" ] && { [ "$hour" = "00" ] || [ "$hour" = "12" ]; }; then
        eips -f -g "$pending"
    else
        eips -g "$pending"
    fi
fi

# The local copy advances only after the physical display command succeeds.
mv -f "$pending" "$output"
