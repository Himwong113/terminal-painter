"""Draw Unicode character art in a terminal and copy it as text or a PNG."""

import argparse
import base64
import ctypes
import curses
import locale
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Optional


TOOLS = {
    "p": "Pencil", "e": "Eraser", "l": "Line", "r": "Rectangle",
    "a": "Arrow", "t": "Text", "f": "Fill", "s": "Select",
}
TOOLBAR = TOOLS | {"x": "Clear", "c": "Copy", "i": "Image"}
BRUSHES = "█▓▒░●•#*+"
COLORS = (
    curses.COLOR_WHITE, curses.COLOR_RED, curses.COLOR_YELLOW,
    curses.COLOR_GREEN, curses.COLOR_CYAN, curses.COLOR_BLUE,
    curses.COLOR_MAGENTA, curses.COLOR_BLACK,
)
COLOR_NAMES = ("white", "red", "yellow", "green", "cyan", "blue", "magenta", "gray")
IMAGE_COLORS = ("#f1f1f1", "#ff6767", "#ffcf56", "#71cf71",
                "#58d3df", "#7da3ff", "#e882dd", "#a0a0a0")
ARROWS = {
    (1, 0): "→", (-1, 0): "←", (0, -1): "↑", (0, 1): "↓",
    (1, -1): "↗", (-1, -1): "↖", (1, 1): "↘", (-1, 1): "↙",
}
MOVES = {
    curses.KEY_LEFT: (-1, 0), curses.KEY_RIGHT: (1, 0),
    curses.KEY_UP: (0, -1), curses.KEY_DOWN: (0, 1),
}
TITLE, BORDER, PANEL, ACTIVE = range(20, 24)

terminal_width = ctypes.CDLL(None).wcwidth
terminal_width.argtypes = [ctypes.c_wchar]
terminal_width.restype = ctypes.c_int


def single_cell(char):
    return char.isprintable() and terminal_width(char) == 1


def terminal_mode(sequence):
    sys.stdout.write(sequence)
    sys.stdout.flush()


def copy_to_desktop_clipboard(data, mime_type=None):
    commands = []
    if os.environ.get("WAYLAND_DISPLAY"):
        commands.append(["wl-copy", "--type", mime_type or "text/plain;charset=utf-8"])
    if os.environ.get("DISPLAY"):
        command = ["xclip", "-selection", "clipboard"]
        if mime_type:
            command.extend(["-target", mime_type])
        commands.append(command)

    for command in commands:
        if shutil.which(command[0]):
            try:
                subprocess.run(command, input=data, check=True, timeout=2,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                continue
            return True
    return False


def copy_to_clipboard(text):
    data = text.encode("utf-8")
    if copy_to_desktop_clipboard(data):
        return True
    terminal_mode("\x1b]52;c;" + base64.b64encode(data).decode("ascii") + "\x07")
    return False


def write_result(destination, text):
    """Publish a complete drawing or an empty cancellation marker."""
    handle = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent,
                                         delete=False)
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write(text)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class Cell:
    char: str
    color: int


def bounds(start, end):
    x1, y1 = start
    x2, y2 = end
    return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)


def contains(region, point):
    left, top, right, bottom = region
    x, y = point
    return left <= x <= right and top <= y <= bottom


def match_image_font(pattern, size):
    from PIL import ImageFont

    try:
        match = subprocess.run(["fc-match", "--format", "%{file}\n%{index}\n", pattern],
                               capture_output=True, text=True, check=True, timeout=2)
        path, index = match.stdout.splitlines()
        return ImageFont.truetype(path, size, index=int(index))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def render_png(cells, region):
    from PIL import Image, ImageDraw, ImageFont

    font_size = 20
    try:
        font = ImageFont.truetype("DejaVuSansMono.ttf", font_size)
    except OSError:
        font = match_image_font("monospace", font_size)
        if font is None:
            raise OSError("No monospace font found")

    cell_width = round(font.getlength("M"))
    ascent, descent = font.getmetrics()
    cell_height = ascent + descent
    padding = cell_width
    left, top, right, bottom = region
    size = ((right - left + 1) * cell_width + 2 * padding,
            (bottom - top + 1) * cell_height + 2 * padding)
    image = Image.new("RGB", size, "#181818")
    glyphs = {}
    missing_glyph = bytes(font.getmask("\U0010ffff"))
    for point, cell in cells.items():
        if not contains(region, point) or cell.char == " ":
            continue
        if cell.char not in glyphs:
            glyph_font = font
            if bytes(font.getmask(cell.char)) == missing_glyph:
                glyph_font = match_image_font(f"monospace:charset={ord(cell.char):x}", font_size) or font
            mask = Image.new("L", (cell_width, cell_height))
            ImageDraw.Draw(mask).text((cell_width / 2, ascent), cell.char, font=glyph_font,
                                      fill=255, anchor="ms")
            glyphs[cell.char] = mask
        x, y = point
        position = padding + (x - left) * cell_width, padding + (y - top) * cell_height
        image.paste(IMAGE_COLORS[cell.color], position, glyphs[cell.char])

    with BytesIO() as output:
        image.save(output, format="PNG")
        return output.getvalue(), image.width, image.height


def line(start, end):
    """Yield every cell on a Bresenham line, including both endpoints."""
    x, y = start
    end_x, end_y = end
    dx, dy = abs(end_x - x), -abs(end_y - y)
    step_x = 1 if end_x > x else -1
    step_y = 1 if end_y > y else -1
    error = dx + dy
    while (x, y) != end:
        yield x, y
        twice_error = 2 * error
        if twice_error >= dy:
            error += dy
            x += step_x
        if twice_error <= dx:
            error += dx
            y += step_y
    yield end


def shape(tool, start, end, color):
    left, top, right, bottom = bounds(start, end)
    if tool == "r" and left < right and top < bottom:
        outline = {}
        for x in range(left + 1, right):
            outline[x, top] = outline[x, bottom] = Cell("─", color)
        for y in range(top + 1, bottom):
            outline[left, y] = outline[right, y] = Cell("│", color)
        for point, char in zip(
            ((left, top), (right, top), (left, bottom), (right, bottom)), "╭╮╰╯"
        ):
            outline[point] = Cell(char, color)
        return outline

    dx, dy = end[0] - start[0], end[1] - start[1]
    direction_x = (dx > 0) - (dx < 0)
    direction_y = (dy > 0) - (dy < 0)
    if abs(dx) >= 2 * abs(dy):
        direction_y = 0
    if abs(dy) >= 2 * abs(dx):
        direction_x = 0
    if not (dx or dy):
        char = "•"
    elif direction_y == 0:
        char = "─"
    elif direction_x == 0:
        char = "│"
    else:
        char = "╲" if direction_x == direction_y else "╱"
    drawing = dict.fromkeys(line(start, end), Cell(char, color))
    if tool == "a" and (dx or dy):
        drawing[end] = Cell(ARROWS[direction_x, direction_y], color)
    return drawing


@dataclass
class Edit:
    before: dict
    after: dict
    selection: Optional[tuple] = None


class Drawing:
    def __init__(self):
        self.cells = {}
        self.undo_stack = []
        self.redo_stack = []

    def apply(self, changes, selection=None):
        before = {point: self.cells.get(point) for point in changes}
        after = {point: cell for point, cell in changes.items() if before[point] != cell}
        if after or selection:
            self.update(after)
            self.undo_stack.append(Edit({point: before[point] for point in after}, after, selection))
            self.redo_stack.clear()

    def update(self, changes):
        for point, cell in changes.items():
            if cell is None:
                self.cells.pop(point, None)
            else:
                self.cells[point] = cell

    def undo(self):
        if self.undo_stack:
            edit = self.undo_stack.pop()
            self.update(edit.before)
            self.redo_stack.append(edit)
            return edit

    def redo(self):
        if self.redo_stack:
            edit = self.redo_stack.pop()
            self.update(edit.after)
            self.undo_stack.append(edit)
            return edit

    def rectangle_color(self, region):
        left, top, right, bottom = region
        corner = self.cells.get((left, top))
        if left == right or top == bottom or corner is None or corner.char != "╭":
            return None
        outline = shape("r", (left, top), (right, bottom), corner.color)
        if all(self.cells.get(point) == cell for point, cell in outline.items()):
            return corner.color
        return None

    def rectangle_at(self, point):
        """Find the smallest intact box containing the pointer."""
        x, y = point
        matches = []
        for (left, top), corner in self.cells.items():
            if corner.char != "╭" or left > x or top > y:
                continue
            right, bottom = left + 1, top + 1
            horizontal, vertical = Cell("─", corner.color), Cell("│", corner.color)
            while self.cells.get((right, top)) == horizontal:
                right += 1
            while self.cells.get((left, bottom)) == vertical:
                bottom += 1
            region = left, top, right, bottom
            if contains(region, point) and self.rectangle_color(region) is not None:
                matches.append(region)
        return min(matches, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), default=None)

    def fill(self, start, width, height, replacement):
        target = self.cells.get(start)
        if target == replacement:
            return
        changes = {}
        pending = [start]
        while pending:
            x, y = pending.pop()
            point = x, y
            if (0 <= x < width and 0 <= y < height and point not in changes
                    and self.cells.get(point) == target):
                changes[point] = replacement
                pending.extend(((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)))
        self.apply(changes)

    def export_region(self, selection):
        if selection is not None:
            return selection
        if self.cells:
            xs, ys = zip(*self.cells)
            return min(xs), min(ys), max(xs), max(ys)
        return None

    def export(self, selection):
        region = self.export_region(selection)
        if region is None:
            return "", 0, 0
        left, top, right, bottom = region
        blank = Cell(" ", 0)
        rows = [
            "".join(self.cells.get((x, y), blank).char for x in range(left, right + 1))
            for y in range(top, bottom + 1)
        ]
        return "\n".join(rows), right - left + 1, bottom - top + 1


@dataclass
class RegionTransform:
    source: tuple
    target: tuple
    cells: dict
    selected: bool
    outline_color: Optional[int]
    resize: bool

    def drag(self, start, point, width, height):
        left, top, right, bottom = self.source
        x, y = point
        if self.resize:
            # Keep the corner opposite the pointer anchored.
            if start[0] == left:
                left = min(x, right - 1)
            else:
                right = max(x, left + 1)
            if start[1] == top:
                top = min(y, bottom - 1)
            else:
                bottom = max(y, top + 1)
        else:
            dx = max(-left, min(x - start[0], width - 1 - right))
            dy = max(-top, min(y - start[1], height - 1 - bottom))
            left, top, right, bottom = left + dx, top + dy, right + dx, bottom + dy
        self.target = left, top, right, bottom

    def changes(self):
        if self.source == self.target:
            return {}
        left, top, right, bottom = self.source
        new_left, new_top, new_right, new_bottom = self.target
        changes = dict.fromkeys(self.cells)
        if not self.resize or self.outline_color is not None:
            dx, dy = new_left - left, new_top - top
            for (x, y), cell in self.cells.items():
                if not self.resize or (
                    left < x < right and top < y < bottom
                    and x + dx < new_right and y + dy < new_bottom
                ):
                    changes[x + dx, y + dy] = cell
            if self.resize:
                changes.update(shape("r", (new_left, new_top), (new_right, new_bottom),
                                     self.outline_color))
        else:
            # Sample the source at the nearest cell when scaling an arbitrary selection.
            for y in range(new_top, new_bottom + 1):
                source_y = top + round((y - new_top) * (bottom - top) / (new_bottom - new_top))
                for x in range(new_left, new_right + 1):
                    source_x = left + round((x - new_left) * (right - left) / (new_right - new_left))
                    cell = self.cells.get((source_x, source_y))
                    if cell is not None:
                        changes[x, y] = cell
        return changes


@dataclass
class Gesture:
    tool: str
    start: tuple
    last: tuple
    button: int
    changes: dict = field(default_factory=dict)
    transform: Optional[RegionTransform] = None


class Painter:
    def __init__(self, screen, destination=None):
        self.screen = screen
        self.destination = destination
        self.drawing = Drawing()
        self.last_export = {}
        self.tool = "p"
        self.brush = BRUSHES[0]
        self.color = 0
        self.cursor = (0, 0)
        self.selection = None
        self.gesture = None
        self.prompt = None
        self.entry = ""
        self.status = "Draw, then press Enter to send" if destination else "Drag to draw"
        self.buttons = []
        self.running = True

    def ink(self):
        return Cell(self.brush, self.color)

    def clamp(self, point):
        x, y = point
        return max(0, min(x, self.width - 1)), max(0, min(y, self.height - 1))

    def start_tool(self, point, button=0):
        tool = "e" if button == 3 else self.tool
        self.status = ""
        if tool == "f":
            self.drawing.fill(point, self.width, self.height, self.ink())
        elif tool == "t":
            self.prompt, self.entry = "text", ""
        else:
            self.gesture = Gesture(tool, point, point, button)
            self.move_gesture(point)

    def start_transform(self, point):
        selected = self.selection is not None and contains(self.selection, point)
        region = self.selection if selected else self.drawing.rectangle_at(point)
        if region is None:
            self.status = "Select an area with S or drag a box"
            return
        left, top, right, bottom = region
        if right >= self.width or bottom >= self.height:
            self.status = "Enlarge the window to fit the area"
            return
        resize = (left < right and top < bottom
                  and point[0] in (left, right) and point[1] in (top, bottom))
        cells = {p: cell for p, cell in self.drawing.cells.items() if contains(region, p)}
        transform = RegionTransform(region, region, cells, selected,
                                    self.drawing.rectangle_color(region), resize)
        self.gesture = Gesture("", point, point, 1, transform=transform)
        self.status = "Drag to resize" if resize else "Drag to move"

    def move_gesture(self, point):
        gesture = self.gesture
        if gesture.transform:
            gesture.transform.drag(gesture.start, point, self.width, self.height)
            gesture.changes = gesture.transform.changes()
        elif gesture.tool in ("p", "e"):
            cell = None if gesture.tool == "e" else self.ink()
            gesture.changes.update(dict.fromkeys(line(gesture.last, point), cell))
        elif gesture.tool in ("l", "r", "a"):
            gesture.changes = shape(gesture.tool, gesture.start, point, self.color)
        gesture.last = point

    def finish_gesture(self):
        gesture = self.gesture
        if gesture.transform:
            transform = gesture.transform
            if transform.source != transform.target:
                selection_edit = None
                if transform.selected:
                    selection_edit = transform.source, transform.target
                    self.selection = transform.target
                self.drawing.apply(gesture.changes, selection_edit)
                self.status = "Area resized" if transform.resize else "Area moved"
            else:
                self.status = ""
        elif gesture.tool == "s":
            self.selection = bounds(gesture.start, gesture.last)
            left, top, right, bottom = self.selection
            self.status = f"Selected {right - left + 1} × {bottom - top + 1}"
        else:
            self.drawing.apply(gesture.changes)
        self.gesture = None

    def copy(self):
        text, width, height = self.drawing.export(self.selection)
        if not width:
            self.status = "Canvas is empty"
            return
        try:
            confirmed = copy_to_clipboard(text)
        except OSError:
            self.status = "Clipboard unavailable"
            return
        if confirmed and self.selection is None:
            self.last_export = self.drawing.cells.copy()
        self.status = (f"Copied {width} × {height} characters" if confirmed
                       else f"Clipboard request sent for {width} × {height}. Check paste.")

    def copy_image(self):
        region = self.drawing.export_region(self.selection)
        if region is None:
            self.status = "Canvas is empty"
            return
        try:
            png, width, height = render_png(self.drawing.cells, region)
        except ImportError:
            self.status = "Image copy requires Pillow"
            return
        except OSError:
            self.status = "Could not render PNG. Check installed fonts."
            return
        if not copy_to_desktop_clipboard(png, "image/png"):
            self.status = "Image clipboard unavailable"
            return
        if self.selection is None:
            self.last_export = self.drawing.cells.copy()
        self.status = f"Copied {width} × {height} PNG"

    def send(self):
        if self.gesture:
            self.status = "Finish the current stroke before sending"
            return
        text, width, _ = self.drawing.export(None)
        if not width:
            self.status = "Draw something before sending"
            return
        try:
            write_result(self.destination, text)
        except OSError:
            self.status = "Agent unavailable. Press C to copy."
        else:
            self.running = False

    def handle_prompt(self, key):
        prompt = self.prompt
        if key == "\x1b" or (prompt == "help" and key == "?"):
            self.prompt = None
        elif prompt in ("clear", "quit") and key in ("y", "Y", "n", "N"):
            self.prompt = None
            if key.lower() == "y":
                if prompt == "quit":
                    self.running = False
                else:
                    self.drawing.apply(dict.fromkeys(self.drawing.cells))
                    self.selection = None
                    self.status = "Canvas cleared"
        elif prompt in ("text", "brush"):
            if key in ("\n", "\r", curses.KEY_ENTER):
                if prompt == "brush" and self.entry:
                    self.brush = self.entry
                if prompt == "text" and self.entry:
                    x, y = self.cursor
                    changes = {
                        (x + i, y): Cell(char, self.color) if char != " " else None
                        for i, char in enumerate(self.entry[:self.width - x])
                    }
                    self.drawing.apply(changes)
                self.prompt = None
            elif key in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                self.entry = self.entry[:-1]
                self.status = ""
            elif isinstance(key, str) and single_cell(key):
                if prompt == "brush":
                    if key != " ":
                        self.entry = key
                elif len(self.entry) < self.width - self.cursor[0]:
                    self.entry += key
                else:
                    self.status = "Label reached the canvas edge"
            elif isinstance(key, str) and key.isprintable():
                self.status = "Use characters that are one terminal cell wide"

    def handle_key(self, key):
        if key == curses.KEY_RESIZE:
            if self.gesture and self.gesture.transform:
                self.gesture = None
                self.status = ""
            return
        if key == "\x03":
            key = "q"
        if self.prompt:
            if key == curses.KEY_MOUSE:
                curses.getmouse()
            else:
                self.handle_prompt(key)
            return
        if key == curses.KEY_MOUSE:
            self.handle_mouse()
            return

        previous_status = self.status
        self.status = ""
        if key == "\x1b":
            if self.gesture:
                self.gesture = None
            else:
                self.selection = None
        elif key in ("q", "Q"):
            self.gesture = None
            if self.drawing.cells and (self.destination or self.drawing.cells != self.last_export):
                self.prompt = "quit"
            else:
                self.running = False
        elif self.destination and key in ("\n", "\r", curses.KEY_ENTER):
            self.send()
        elif not self.usable:
            self.status = previous_status
        elif key in MOVES:
            dx, dy = MOVES[key]
            x, y = self.cursor
            self.cursor = self.clamp((x + dx, y + dy))
            if self.gesture and self.gesture.button == 0:
                self.move_gesture(self.cursor)
        elif key == " ":
            if self.gesture and self.gesture.button == 0:
                self.finish_gesture()
            elif not self.gesture:
                self.start_tool(self.cursor)
        elif isinstance(key, str):
            self.handle_shortcut(key.lower())

    def handle_shortcut(self, key):
        if key in TOOLS:
            self.gesture = None
            self.tool = key
        elif key == "c":
            self.gesture = None
            self.copy()
        elif key == "i":
            self.gesture = None
            self.copy_image()
        elif key in ("u", "\x1a", "\x19"):
            self.gesture = None
            redo = key == "\x19"
            edit = self.drawing.redo() if redo else self.drawing.undo()
            if edit and edit.selection:
                before, after = edit.selection
                current, restored = (before, after) if redo else (after, before)
                if self.selection == current:
                    self.selection = restored
        elif key == "x":
            self.gesture = None
            if self.drawing.cells:
                self.prompt = "clear"
            else:
                self.status = "Canvas is already empty"
        elif key in ("b", "?"):
            self.gesture = None
            self.prompt, self.entry = ("brush" if key == "b" else "help"), ""
        elif not self.gesture:
            if key in "12345678":
                self.color = int(key) - 1
            elif key in ("[", "]"):
                current = BRUSHES.find(self.brush)
                step = 1 if key == "]" else -1
                self.brush = BRUSHES[(current + step) % len(BRUSHES)]

    def handle_mouse(self):
        _, x, y, _, state = curses.getmouse()
        if not self.usable:
            return
        point = self.clamp((x - 1, y - self.canvas_top))
        inside = 1 <= x <= self.width and self.canvas_top <= y < self.canvas_top + self.height
        left_press = state & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED)
        right_press = state & (curses.BUTTON3_PRESSED | curses.BUTTON3_CLICKED)
        release = {
            1: curses.BUTTON1_RELEASED,
            3: curses.BUTTON3_RELEASED,
        }
        if self.gesture and self.gesture.button:
            self.cursor = point
            self.move_gesture(point)
            if state & release[self.gesture.button]:
                self.finish_gesture()
        elif left_press or right_press:
            if inside:
                self.gesture = None
                self.cursor = point
                if left_press and state & curses.BUTTON_CTRL:
                    self.start_transform(point)
                else:
                    self.start_tool(point, 3 if right_press else 1)
                if self.gesture and state & (curses.BUTTON1_CLICKED | curses.BUTTON3_CLICKED):
                    self.finish_gesture()
            elif left_press:
                for row, left, right, action in self.buttons:
                    if y == row and left <= x < right:
                        action()
                        break

    def put(self, y, x, value, style=0):
        rows, cols = self.screen.getmaxyx()
        length = cols - x - (y == rows - 1)
        if 0 <= y < rows and 0 <= x < cols and length > 0:
            self.screen.addstr(y, x, value[:length], style)

    def button(self, y, x, label, style, action):
        self.put(y, x, label, style)
        self.buttons.append((y, x, x + len(label), action))

    def choose_brush(self, brush):
        self.gesture = None
        self.brush = brush

    def choose_color(self, color):
        self.gesture = None
        self.color = color

    def draw_canvas(self):
        top = self.canvas_top
        bottom = top + self.height
        frame = curses.color_pair(BORDER)
        self.put(top - 1, 0, "╭" + "─" * self.width + "╮", frame)
        self.put(bottom, 0, "╰" + "─" * self.width + "╯", frame)
        for y in range(top, bottom):
            self.put(y, 0, "│", frame)
            self.put(y, self.width + 1, "│", frame)

        selection = self.selection
        changes = {}
        if self.gesture:
            changes = self.gesture.changes
            if self.gesture.transform:
                selection = self.gesture.transform.target
            elif self.gesture.tool == "s":
                selection = bounds(self.gesture.start, self.gesture.last)
        if self.prompt == "text":
            x, y = self.cursor
            changes = {(x + i, y): Cell(char, self.color) for i, char in enumerate(self.entry)}

        if selection:
            left, top_y, right, bottom_y = selection
            for y in range(top_y, min(bottom_y + 1, self.height)):
                self.put(top + y, left + 1, " " * max(0, min(right + 1, self.width) - left),
                         curses.A_REVERSE)

        for point, cell in (self.drawing.cells | changes).items():
            x, y = point
            if cell is not None and x < self.width and y < self.height:
                style = curses.color_pair(cell.color + 1)
                if selection and left <= x <= right and top_y <= y <= bottom_y:
                    style |= curses.A_REVERSE
                self.put(top + y, x + 1, cell.char, style)
        if not self.prompt or self.prompt == "text":
            x, y = self.cursor
            if self.prompt == "text":
                x = min(x + len(self.entry), self.width - 1)
            self.screen.chgat(top + y, x + 1, 1, curses.A_REVERSE | curses.A_BOLD)

    def render(self):
        self.screen.erase()
        self.buttons.clear()
        rows, cols = self.screen.getmaxyx()
        toolbar = []
        x, y = 1, 1
        for key, name in TOOLBAR.items():
            label = f" {key.upper()} {name} "
            if x + len(label) > cols - 1:
                x, y = 1, y + 1
            toolbar.append((y, x, label, key))
            x += len(label) + 1
        self.canvas_top = y + 2
        self.width, self.height = cols - 2, rows - self.canvas_top - 5
        self.usable = cols >= 36 and self.height >= 3
        if not self.usable:
            self.put(0, 0, "Terminal Painter", curses.A_BOLD)
            self.put(1, 0, "Enlarge the window to draw. Q quits.")
            if self.prompt == "quit":
                self.put(2, 0, "Quit without sending? y/n" if self.destination
                         else "Quit with uncopied changes? y/n")
            self.screen.refresh()
            return
        self.cursor = self.clamp(self.cursor)
        self.put(0, 0, " TERMINAL PAINTER".ljust(cols), curses.color_pair(TITLE) | curses.A_BOLD)
        self.put(0, cols - 8, " ? Help ", curses.color_pair(TITLE))
        if self.destination:
            self.button(0, cols - 20, " Enter Send ", curses.color_pair(ACTIVE) | curses.A_BOLD,
                        self.send)
        for row, column, label, key in toolbar:
            style = curses.color_pair(ACTIVE if key == self.tool else PANEL)
            if key == self.tool:
                style |= curses.A_BOLD
            if key in ("c", "i"):
                style = curses.color_pair(TITLE) | curses.A_BOLD
            self.button(row, column, label, style, lambda key=key: self.handle_shortcut(key))

        self.draw_canvas()
        self.draw_footer(rows, cols)
        self.screen.refresh()

    def draw_footer(self, rows, cols):
        panel = curses.color_pair(PANEL)
        self.put(rows - 4, 1, "Brush", panel)
        for i, brush in enumerate(BRUSHES):
            style = panel | (curses.A_REVERSE if brush == self.brush else 0)
            self.button(rows - 4, 7 + 2 * i, f"{brush} ", style,
                        lambda brush=brush: self.choose_brush(brush))
        self.button(rows - 4, 26, f"B Custom {self.brush}", panel,
                    lambda: self.handle_shortcut("b"))
        self.put(rows - 3, 1, "Color", panel)
        for i in range(len(COLORS)):
            style = curses.color_pair(i + 1) | curses.A_BOLD
            if i == self.color:
                style |= curses.A_UNDERLINE
            self.button(rows - 3, 7 + 2 * i, f"{i + 1} ", style,
                        lambda i=i: self.choose_color(i))
        self.put(rows - 3, 24, COLOR_NAMES[self.color].capitalize(), panel)

        x, y = self.cursor
        info = f" {TOOLS[self.tool]}   {x + 1}, {y + 1} "
        if self.prompt == "help":
            help_lines = (
                "Drag to draw. Right-drag erases.",
                "Arrow keys move the cursor.",
                "Space starts or finishes a tool.",
                "S selects. C copies text.",
                "I copies a PNG image.",
                "Ctrl+drag moves a box or area.",
                "Ctrl+drag a corner to resize.",
                "[ ] cycle brushes. 1–8 set color.",
                "U / Ctrl+Z undo   Ctrl+Y redo",
                "X clear   Q quit   Esc cancel",
            )
            start = max(1, (rows - len(help_lines)) // 2)
            for offset, message in enumerate(help_lines):
                self.put(start + offset, 2, message[:cols - 4].ljust(cols - 4), panel)
        elif self.prompt in ("clear", "quit"):
            if self.prompt == "clear":
                info = " Clear canvas? Y / N"
            elif self.destination:
                info = " Quit without sending? Y / N"
            else:
                info = " Quit with uncopied changes? Y / N"
        elif self.prompt in ("text", "brush"):
            label = "Label" if self.prompt == "text" else "Brush character"
            info = f" {label} › {self.entry}"
            self.put(rows - 1, 1, self.status or "Enter to apply   Esc to cancel", panel)

        if self.prompt not in ("text", "brush"):
            self.put(rows - 1, 1, self.status, curses.color_pair(TITLE) | curses.A_BOLD)
        self.put(rows - 2, 0, info.ljust(cols), panel)


def setup_colors():
    if not curses.has_colors():
        return
    curses.start_color()
    try:
        curses.use_default_colors()
        bg = -1
    except curses.error:
        bg = curses.COLOR_BLACK
    for i, color in enumerate(COLORS, start=1):
        if color == curses.COLOR_BLACK:
            color = 244 if curses.COLORS >= 256 else curses.COLOR_WHITE
        curses.init_pair(i, color, bg)
    if curses.COLORS >= 256:
        styles = ((TITLE, 123, 236), (BORDER, 242, bg), (PANEL, 252, 236), (ACTIVE, 16, 80))
    else:
        styles = ((TITLE, curses.COLOR_CYAN, bg), (BORDER, curses.COLOR_BLUE, bg),
                  (PANEL, curses.COLOR_WHITE, bg),
                  (ACTIVE, curses.COLOR_BLACK, curses.COLOR_CYAN))
    for pair, fg, background in styles:
        if pair < curses.COLOR_PAIRS:
            curses.init_pair(pair, fg, background)


def run(screen, destination=None):
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    curses.raw()
    setup_colors()
    curses.mouseinterval(0)
    curses.mousemask(curses.ALL_MOUSE_EVENTS | curses.REPORT_MOUSE_POSITION)
    # The terminfo mouse mode can report clicks without reporting drags.
    terminal_mode("\x1b[?1002h")
    try:
        painter = Painter(screen, destination)
        while painter.running:
            painter.render()
            painter.handle_key(screen.get_wch())
    finally:
        terminal_mode("\x1b[?1002l")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--send-to", type=Path, help=argparse.SUPPRESS)
    destination = parser.parse_args().send_to
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        sys.exit("Run Terminal Painter in an interactive terminal.")
    locale.setlocale(locale.LC_ALL, "")
    if destination is not None:
        signal.signal(signal.SIGHUP, close_window)
    try:
        curses.wrapper(run, destination)
    finally:
        if destination is not None and not destination.exists():
            try:
                write_result(destination, "")
            except OSError:
                pass


def close_window(_number, _frame):
    raise SystemExit(0)


if __name__ == "__main__":
    main()
