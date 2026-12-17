# Terminal Painter

## Summary

Build a mouse- and keyboard-driven terminal painter for freehand sketches,
diagrams, and pixel art on one canvas. Run it with `python3 painter.py`.

## Interface and drawing

- Give the canvas most of the terminal window. Use a dark theme, subtle
  borders, cyan highlights, clickable tools, a brush and color palette,
  and a status row with coordinates and copy feedback.
- Start blank with the pencil and a white `█` brush. Include shaded blocks,
  symbols, and custom single-cell brushes.
- Provide pencil (`P`), eraser (`E`), line (`L`), rectangle (`R`), arrow
  (`A`), text (`T`), flood fill (`F`), and rectangular selection (`S`).
- Interpolate freehand strokes across skipped cells. Right-drag erases.
  Show shape previews during drags and commit on release.
- Use the arrow keys to move the keyboard cursor and Space to use the tool.
  Group undo and redo by drawing operation. Use `U` or Ctrl+Z to undo
  and Ctrl+Y to redo. Escape cancels the current operation or selection.
- Preserve the drawing as the window resizes. Confirm before clearing
  with `X` and before quitting with `Q` when the drawing has uncopied changes.

## Clipboard

- Press `C` to copy the selected rectangle or the drawing with blank outer
  margins trimmed. Preserve whitespace inside the copied rectangle.
- Copy the visible Unicode drawing characters as plain text, including box
  lines, arrows, and block shading. Colors stay in the editor.
- Use `wl-copy` on Wayland when available, then `xclip` on X11, with OSC 52
  as a terminal clipboard fallback. Show the copied dimensions or a status
  message for the fallback.

## Implementation and verification

Use Python's `curses` library for input and rendering. Store each painted cell
as a character and a color. Group history entries by drawing operation.

Verify mouse drags, shapes, Unicode text, fills, selection, undo and redo,
clipboard round-trips, resize and small-window recovery, and restoration of
terminal modes on exit.
