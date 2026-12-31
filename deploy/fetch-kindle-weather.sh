#!/bin/sh
set -eu

if [ "$#" -ne 3 ]; then
    echo "Użycie: $0 właściciel/repo plik_tokenu ścieżka_do_weather.png" >&2
    exit 2
fi

repo=$1
token_file=$2
output=$3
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

pending=$(mktemp "$output.XXXXXX")
trap 'rm -f "$pending"' EXIT
trap 'exit 1' HUP INT TERM
printf 'header = "Authorization: Bearer %s"\n' "$token" |
    curl --config - --fail --silent --show-error --retry 3 --retry-delay 2 --connect-timeout 8 --max-time 25         -H 'Accept: application/vnd.github.raw+json'         -o "$pending" "https://api.github.com/repos/$repo/contents/weather.png"

[ "$(od -An -tx1 -N8 "$pending" | tr -d ' \n')" = '89504e470d0a1a0a' ] || {
    echo 'Odebrano plik inny niż PNG.' >&2
    exit 1
}
mv -f "$pending" "$output"
