"""Let a local MCP client open Terminal Painter in a desktop terminal."""

import asyncio
import os
import shutil
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations


PAINTER = Path(__file__).with_name("painter.py").resolve()
server = FastMCP("Terminal Painter")


@server.tool(annotations=ToolAnnotations(
    title="Open Terminal Painter",
    destructiveHint=False,
    openWorldHint=False,
))
async def open_painter() -> str:
    """Open the interactive Terminal Painter window on the user's Linux desktop."""
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        raise RuntimeError("Run the MCP client from a Linux desktop session with a display.")
    if ghostty := shutil.which("ghostty"):
        terminal = [ghostty, "--gtk-single-instance=false", "--title=Terminal Painter"]
    elif default_terminal := shutil.which("x-terminal-emulator"):
        terminal = [default_terminal, "-T", "Terminal Painter"]
    else:
        raise RuntimeError("Install Ghostty or a terminal that provides x-terminal-emulator.")

    try:
        process = await asyncio.create_subprocess_exec(
            *terminal, "-e", sys.executable, str(PAINTER),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as error:
        raise RuntimeError(f"Could not start the terminal: {error.strerror}") from error

    try:
        exit_code = await asyncio.wait_for(process.wait(), timeout=1)
    except asyncio.TimeoutError:
        pass
    else:
        if exit_code:
            raise RuntimeError(f"The terminal closed during startup (exit {exit_code}).")
    return "Launched Terminal Painter in a new terminal window."


def main():
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
