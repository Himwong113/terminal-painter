#!/bin/sh

if ! command -v uvx >/dev/null 2>&1; then
    echo "Install uv and add uvx to PATH before running this installer." >&2
    exit 1
fi

exec uvx --refresh-package terminal-painter \
    --from git+https://github.com/Himwong113/terminal-painter.git terminal-painter-install "$@"
