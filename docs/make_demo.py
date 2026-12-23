"""Regenerate the terminal pictures in docs/ from real command output.

Every line of output comes from running the installed ``srcfold`` command on a copy of
``examples/sample-shop``. Only the typing of the commands and the pauses are simulated. The
animation needs Pillow, which is not a dependency of the project, and a monospaced font::

    python -m pip install pillow
    python docs/make_demo.py --font /System/Library/Fonts/Menlo.ttc
"""

from __future__ import annotations

import argparse
import io
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from rich.console import Console
from rich.terminal_theme import TerminalTheme
from rich.text import Text

DOCS = Path(__file__).parent
SAMPLE = DOCS.parent / "examples" / "sample-shop"
COLUMNS, ROWS = 92, 37
PREVIEW = 'srcfold sample-shop --task "Fix authentication token expiration" --budget 3000'
EXPORT = 'srcfold sample-shop --task "Fix authentication token expiration" --output context.md -q'
INSPECT = "head -n 34 context.md"
EXPLAIN = 'srcfold sample-shop --task "Understand payment processing" --explain | head -n 46'

THEME = TerminalTheme(
    (13, 17, 23),
    (201, 209, 217),
    [(72, 79, 88), (255, 123, 114), (63, 185, 80), (210, 153, 34),
     (88, 166, 255), (188, 140, 255), (57, 197, 207), (177, 186, 196)],
    [(110, 118, 129), (255, 161, 152), (86, 211, 100), (227, 179, 65),
     (121, 192, 255), (210, 168, 255), (86, 212, 221), (240, 246, 252)],
)  # fmt: skip


def run(command: str, directory: Path) -> Text:
    """Run a shell command and return its output with colors."""
    environment = {
        **os.environ, "FORCE_COLOR": "1", "TERM": "xterm-256color", "COLUMNS": str(COLUMNS),
    }  # fmt: skip
    result = subprocess.run(
        ["/bin/sh", "-c", command], cwd=directory, env=environment, capture_output=True, check=True
    )
    return Text.from_ansi(result.stdout.decode("utf-8"))


def prompt(command: str) -> Text:
    return Text.assemble(("$ ", "green"), (command, "bold"))


def save_svg(command: str, output: Text, name: str) -> None:
    console = Console(record=True, width=COLUMNS, file=io.StringIO(), force_terminal=True)
    console.print(prompt(command))
    console.print(output)
    svg = console.export_svg(title="srcfold", theme=THEME, unique_id=name)
    text = "\n".join(line.rstrip() for line in svg.splitlines()) + "\n"
    (DOCS / f"{name}.svg").write_text(text, encoding="utf-8", newline="\n")


class Screen:
    """Draws the last lines of a terminal."""

    def __init__(self, font: Path) -> None:
        self.regular = ImageFont.truetype(str(font), 20)
        self.bold = ImageFont.truetype(str(font), 20, index=1 if font.suffix == ".ttc" else 0)
        self.width = round(self.regular.getlength("M"))
        self.height = 26
        self.console = Console(
            width=COLUMNS, file=io.StringIO(), force_terminal=True, color_system="truecolor"
        )

    def draw(self, content: Text, *, cursor: bool = False) -> Image.Image:
        margin = 20
        size = (COLUMNS * self.width + 2 * margin, ROWS * self.height + 2 * margin)
        image = Image.new("RGB", size, THEME.background_color)
        canvas = ImageDraw.Draw(image)
        lines = self.console.render_lines(content, pad=False)[-ROWS:]
        column = 0
        for row, line in enumerate(lines):
            column = 0
            for text, style, _ in line:
                bold = bool(style and style.bold)
                color = THEME.foreground_color
                if style and style.color:
                    color = style.color.get_truecolor(THEME)
                if style and style.dim:
                    pairs = zip(color, THEME.background_color, strict=True)
                    color = tuple((3 * a + 2 * b) // 5 for a, b in pairs)  # type: ignore[assignment]
                place = (margin + column * self.width, margin + row * self.height)
                canvas.text(place, text, font=self.bold if bold else self.regular, fill=color)
                column += len(text)
        if cursor:
            x = margin + column * self.width
            y = margin + (len(lines) - 1) * self.height
            canvas.rectangle((x, y, x + self.width, y + self.height - 3), fill=(201, 209, 217))
        return image


def save_gif(scenes: list[list[tuple[str, Text, int]]], font: Path) -> None:
    """Animate scenes, each a list of commands with their output and a pause in milliseconds."""
    screen = Screen(font)
    frames: list[Image.Image] = []
    durations: list[int] = []
    for scene in scenes:
        shown = Text()
        for command, output, pause in scene:
            for end in range(0, len(command) + 1, 4):
                typed = Text.assemble(shown, prompt(command[:end]))
                frames.append(screen.draw(typed, cursor=True))
                durations.append(60)
            shown = Text.assemble(shown, prompt(command), "\n", output)
            if output:
                shown.append("\n")
            frames.append(screen.draw(shown))
            durations.append(pause)
    # One palette for all frames, taken from the most colorful ones, avoids flicker.
    width, height = frames[-1].size
    samples = [
        frames[index] for index in sorted(range(len(frames)), key=durations.__getitem__)[-2:]
    ]
    combined = Image.new("RGB", (width, height * len(samples)))
    for number, sample in enumerate(samples):
        combined.paste(sample, (0, height * number))
    palette = combined.quantize(64)
    images = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]
    images[0].save(
        DOCS / "demo.gif", save_all=True, append_images=images[1:], duration=durations, loop=0,
        optimize=True,
    )  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(description="Regenerate the pictures in docs/")
    parser.add_argument("--font", type=Path, help="monospaced font; without it, no animation")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as name:
        directory = Path(name)
        shutil.copytree(
            SAMPLE, directory / "sample-shop", ignore=shutil.ignore_patterns("__pycache__")
        )
        preview = run(PREVIEW, directory)
        save_svg(PREVIEW, preview, "demo")
        save_svg(EXPLAIN, run(EXPLAIN, directory), "explain")
        if args.font:
            export = run(EXPORT, directory)
            inspect = run(INSPECT, directory)
            save_gif(
                [[(PREVIEW, preview, 5000)], [(EXPORT, export, 600), (INSPECT, inspect, 4500)]],
                args.font,
            )


if __name__ == "__main__":
    main()
