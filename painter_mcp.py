"""Let a local MCP client open Terminal Painter in a desktop terminal."""

import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations


PAINTER = Path(__file__).with_name("painter.py").resolve()
DRAWING_TIMEOUT = 15 * 60
server = FastMCP("Terminal Painter")


async def launch_painter(*arguments):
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
            *terminal, "-e", sys.executable, str(PAINTER), *arguments,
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
    return process


@server.tool(annotations=ToolAnnotations(
    title="Open Terminal Painter",
    destructiveHint=False,
    openWorldHint=False,
))
async def open_painter() -> str:
    """Open an interactive Terminal Painter window without waiting for a drawing."""
    await launch_painter()
    return "Launched Terminal Painter in a new terminal window."


async def wait_for_drawing(process, destination):
    # Some terminals hand the window off to an existing process and exit.
    # The painter writes the actual result when it sends or closes.
    while True:
        try:
            return destination.read_text(encoding="utf-8")
        except FileNotFoundError:
            if process.returncode:
                raise RuntimeError(f"The terminal exited with code {process.returncode}.")
        await asyncio.sleep(0.1)


@server.tool(annotations=ToolAnnotations(
    title="Draw and send to the agent",
    destructiveHint=False,
    openWorldHint=False,
), structured_output=False)
async def draw_with_painter() -> str:
    """Open Painter and wait for the user to send their Unicode drawing as input."""
    with tempfile.TemporaryDirectory(prefix="terminal-painter-") as directory:
        destination = Path(directory) / "drawing.txt"
        process = await launch_painter("--send-to", str(destination))
        try:
            drawing = await asyncio.wait_for(wait_for_drawing(process, destination),
                                             timeout=DRAWING_TIMEOUT)
        except asyncio.TimeoutError as error:
            raise RuntimeError("Drawing session timed out. Press C in Painter to copy your work.") from error
    return drawing or "Painter closed without sending a drawing."


def main():
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
