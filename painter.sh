#!/bin/sh

launcher=$(readlink -f -- "$0") || exit 1

if [ "${0##*/}" = painter.sh ] && [ "$#" -eq 0 ]; then
    : "${HOME:?Set HOME to install painter}"
    bin_dir=$HOME/.local/bin
    shortcut=$bin_dir/painter
    mkdir -p -- "$bin_dir" || exit 1

    if ! ln -sT -- "$launcher" "$shortcut" 2>/dev/null &&
        [ "$(readlink -f -- "$shortcut")" != "$launcher" ]; then
        printf 'Could not install painter at %s. Check whether the path already exists or is writable.\n' "$shortcut" >&2
        exit 1
    fi

    printf 'Painter shortcut ready at %s.\n' "$shortcut"
    if [ "$(readlink -f -- "$(command -v painter)")" != "$launcher" ]; then
        printf '%s\n' 'To use painter in this shell, run:' '  export PATH="$HOME/.local/bin:$PATH"'
    fi

    if [ ! -t 0 ] || [ ! -t 1 ]; then
        exit 0
    fi
fi

exec python3 "$(dirname -- "$launcher")/painter.py" "$@"
