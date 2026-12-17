# Terminal Painter

Draw freehand sketches, diagrams, and pixel art in your terminal. Copy your
drawing as Unicode text with its spacing intact.

[Watch the 49-second demo (MP4)](docs/demo.mp4)

## Run

Open a UTF-8 terminal with Python 3 and `curses`, then run:

```sh
python3 painter.py
```

## Controls

| Action | Control |
| --- | --- |
| Draw or erase | Left-drag with the pencil or right-drag to erase |
| Draw a shape | `L` for line, `R` for rectangle, or `A` for arrow, then drag |
| Add text or fill an area | `T` and click to type a label, or `F` and click to fill |
| Move or resize a box | Ctrl+left-drag inside to move, or Ctrl+left-drag a corner to resize |
| Select and copy | `S` and drag to select an area, then press `C` to copy. Press `C` with no selection to copy the whole drawing. |
| Undo or redo | Ctrl+Z or `U` to undo, Ctrl+Y to redo |
| Clear or quit | `X` to clear, `Q` to quit |
| Show help | `?` |

You can also draw with the arrow keys and Space. For clipboard access, the
app tries `wl-copy` on Wayland, then `xclip` on X11, then the terminal's
OSC 52 support.
