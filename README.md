# Terminal Painter

Draw freehand sketches, diagrams, and pixel art in your terminal. Copy your
drawing as Unicode text or a PNG image.

[Watch the 49-second demo (MP4)](docs/demo.mp4)

## Install on Linux

With [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git installed,
run this from any directory.

```sh
uvx --refresh-package terminal-painter \
  --from git+https://github.com/Himwong113/terminal-painter.git terminal-painter-install
```

From a checkout, you can also run `./install.sh`. The installer adds `painter`
to `~/.local/bin` and sets up the MCP server and shortcuts for installed agents.
Start a new session and use `$painter` in Codex or `/painter` in Claude Code.
Agent-launched windows require Ghostty or `x-terminal-emulator`.

## Run

Run directly from GitHub with `uv` and Git installed.

```sh
uvx --from git+https://github.com/Himwong113/terminal-painter.git painter
```

From a checkout, you can also run it with Python and `curses`.

```sh
python3 painter.py
```

On Linux, run this from the project directory to install the `painter`
shortcut in `~/.local/bin` and open the drawing interface.

```sh
./painter.sh
```

After that, type `painter` from any directory. If your shell needs a `PATH`
update, the script prints the command to run. The shortcut points into the
checkout, so keep the checkout in place.

## Open from an AI agent

Anyone with `uv`, Git, and Ghostty or `x-terminal-emulator` on a Linux desktop
can register the MCP server once and use it from any project. `uv` fetches the
package from GitHub and runs it on your machine.

### Claude Code

Run once to add the server at user scope.

```sh
claude mcp add --scope user terminal-painter -- \
  uvx --from git+https://github.com/Himwong113/terminal-painter.git terminal-painter-mcp
```

### Codex

Add this to `~/.codex/config.toml`.

```toml
[mcp_servers.terminal-painter]
command = "uvx"
args = ["--from", "git+https://github.com/Himwong113/terminal-painter.git", "terminal-painter-mcp"]
env_vars = ["DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "XAUTHORITY"]
startup_timeout_sec = 60
tool_timeout_sec = 960
```

Start a new agent session and ask it to **open Terminal Painter**. The
`open_painter` tool opens an interactive window on your desktop.

### Send a drawing to the active conversation

Ask your agent to **let me draw in Terminal Painter and send the drawing back**.
It calls `draw_with_painter` and waits while you draw. Press **Enter** or click
**Enter Send** to close Painter and send the whole drawing as Unicode text.
Press `Q` to cancel. You have up to 15 minutes to send the drawing.

## Controls

| Action | Control |
| --- | --- |
| Draw or erase | Left-drag with the pencil or right-drag to erase |
| Draw a shape | `L` for line, `R` for rectangle, or `A` for arrow, then drag |
| Add text or fill an area | `T` and click to type a label, or `F` and click to fill |
| Move or resize a box | Ctrl+left-drag inside to move, or Ctrl+left-drag a corner to resize |
| Select an area | `S` and drag |
| Copy as text | `C` |
| Copy as a PNG image | `I` or click **Image** |
| Undo or redo | Ctrl+Z or `U` to undo, Ctrl+Y to redo |
| Clear or quit | `X` to clear, `Q` to quit |
| Show help | `?` |

You can also draw with the arrow keys and Space. Both copy commands use the
selection if there is one, or the whole drawing otherwise. The app uses
`wl-copy` on Wayland or `xclip` on X11. Text copy can also use the terminal's
OSC 52 support.

In the Codex CLI on Linux, press `Ctrl+V` to attach a copied PNG. If your
terminal captures that shortcut for its own paste action, use a shortcut
that forwards `Ctrl+V` to Codex.

PNG copy requires Pillow and a monospace font. Package installs include Pillow.
If you run from a checkout, use your distribution's Pillow package (for
example, `python3-pil` on Debian or Ubuntu) or install Pillow into the Python
environment you use to run Painter.
