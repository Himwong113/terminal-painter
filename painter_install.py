"""Install the Terminal Painter launcher and user-level agent shortcuts."""

import argparse
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import tomlkit


REPOSITORY = "git+https://github.com/Himwong113/terminal-painter.git"
SERVER = "terminal-painter"
SERVER_ARGS = ["--from", REPOSITORY, "terminal-painter-mcp"]
DISPLAY_VARIABLES = ["DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR",
                     "DBUS_SESSION_BUS_ADDRESS", "XAUTHORITY"]
SKILL = """---
name: painter
description: Open Terminal Painter and collect a drawing when the user invokes the painter shortcut.
---

Tell the user to press Enter in Painter to send the drawing. Call the
`draw_with_painter` tool from the `terminal-painter` MCP server once and wait for
the result. Use the returned drawing as input for the user's request and
preserve its layout. If the user only asked to draw, show the drawing in a
fenced text block. Report cancellation if Painter closes without a drawing.
"""


def install_launcher(home, uvx):
    launcher = home / ".local" / "bin" / "painter"
    launcher.parent.mkdir(parents=True, exist_ok=True)
    command = shlex.join([uvx, "--from", REPOSITORY, "painter"])
    try:
        with launcher.open("x", encoding="utf-8") as script:
            script.write(f'#!/bin/sh\nexec {command} "$@"\n')
    except FileExistsError:
        print(f"Kept existing launcher at {launcher}.")
    else:
        launcher.chmod(0o755)
        print(f"Installed painter at {launcher}.")
    if str(launcher.parent) not in os.get_exec_path():
        print(f"Add {launcher.parent} to PATH, or run {launcher} directly.")


def install_skill(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as skill:
            skill.write(SKILL)
    except FileExistsError:
        if not path.is_file():
            raise RuntimeError(f"Skill path is already in use at {path}.")
        print(f"Kept existing skill at {path}.")


def matches_server(entry):
    return (Path(entry.get("command", "")).name == "uvx"
            and entry.get("args") == SERVER_ARGS)


def install_codex(home, config_dir, uvx):
    config = (config_dir / "config.toml").resolve()
    config.parent.mkdir(parents=True, exist_ok=True)
    original = config.read_text(encoding="utf-8") if config.is_file() else ""
    settings = tomlkit.parse(original)
    servers = settings.setdefault("mcp_servers", tomlkit.table())
    entry = servers.get(SERVER)
    if entry is None:
        entry = tomlkit.table()
        entry.update({"command": uvx, "args": SERVER_ARGS})
        servers[SERVER] = entry
    elif not matches_server(entry):
        raise RuntimeError(f"Kept the existing {SERVER} server in {config}.")

    entry.setdefault("startup_timeout_sec", 60)
    entry["tool_timeout_sec"] = max(960, entry.get("tool_timeout_sec", 0))
    forwarded = entry.setdefault("env_vars", [])
    names = {item if isinstance(item, str) else item["name"] for item in forwarded}
    forwarded.extend(variable for variable in DISPLAY_VARIABLES if variable not in names)
    updated = settings.as_string()
    if updated != original:
        mode = stat.S_IMODE(config.stat().st_mode) if config.exists() else 0o600
        with tempfile.NamedTemporaryFile("w", dir=config.parent, encoding="utf-8",
                                         delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(updated)
        try:
            temporary.chmod(mode)
            live = config.read_text(encoding="utf-8") if config.exists() else ""
            if live != original:
                raise RuntimeError(f"{config} changed during setup. Run the installer again.")
            temporary.replace(config)
        finally:
            temporary.unlink(missing_ok=True)

    legacy_skill = config_dir / "skills" / "painter" / "SKILL.md"
    skill = legacy_skill if legacy_skill.is_file() else home / ".agents/skills/painter/SKILL.md"
    install_skill(skill)
    print("Codex is configured. Use $painter in a new session.")


def install_claude(home, claude, uvx):
    override = os.environ.get("CLAUDE_CONFIG_DIR")
    config_dir = Path(override).expanduser() if override else home / ".claude"
    config = config_dir / ".claude.json" if override else home / ".claude.json"
    if config.is_file():
        entry = json.loads(config.read_text(encoding="utf-8")).get("mcpServers", {}).get(SERVER)
    else:
        entry = None
    if entry is None:
        subprocess.run([claude, "mcp", "add", "--scope", "user", SERVER, "--", uvx,
                        *SERVER_ARGS], check=True)
    elif not matches_server(entry):
        raise RuntimeError(f"Kept the existing {SERVER} server in {config}.")
    skill = config_dir / "skills" / "painter" / "SKILL.md"
    command = config_dir / "commands" / "painter.md"
    if command.is_file() and not skill.is_file():
        raise RuntimeError(f"Kept the existing /painter command at {command}.")
    install_skill(skill)
    print("Claude Code is configured. Use /painter in a new session.")


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    if sys.platform != "linux":
        sys.exit("This installer supports Linux desktops.")
    uvx = shutil.which("uvx")
    if not uvx or not shutil.which("git"):
        sys.exit("Install uv and Git before running this installer.")

    home = Path.home()
    codex_dir = Path(os.environ.get("CODEX_HOME") or home / ".codex").expanduser()
    install_launcher(home, uvx)
    failed = False
    if shutil.which("codex") or (codex_dir / "config.toml").is_file():
        try:
            install_codex(home, codex_dir, uvx)
        except (OSError, ValueError, RuntimeError) as error:
            print(f"Codex setup stopped. {error}", file=sys.stderr)
            failed = True
    if claude := shutil.which("claude"):
        try:
            install_claude(home, claude, uvx)
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
            print(f"Claude Code setup stopped. {error}", file=sys.stderr)
            failed = True
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
