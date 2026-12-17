#!/bin/sh

launcher=$(readlink -f -- "$0") || exit 1
exec python3 "$(dirname -- "$launcher")/painter.py" "$@"
