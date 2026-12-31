#!/bin/sh
set -eu

# Backward-compatible entry point. The refresh cadence is now every 30 minutes.
exec sh "$(dirname "$0")/refresh-kindle-on-slot.sh" "$@"
