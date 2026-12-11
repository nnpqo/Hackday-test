#!/usr/bin/env python3
"""
vulndemo - informe de notas para la terminal.

Lee vulndemo.db (SQLite) y pinta una tabla con las notas, sin arrancar el
servidor. Solo libreria estandar, como el resto del repo.

    python3 tools/report.py              # solo las notas publicas
    python3 tools/report.py --private    # tambien las privadas

La conexion es de solo lectura (mode=ro), la consulta es fija y el texto que
viene de la base se limpia antes de pintarlo, para que una nota no pueda
inyectar secuencias de escape en la terminal.
"""

import argparse
import contextlib
import os
import shutil
import sqlite3
import sys
import unicodedata
import urllib.parse
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(os.path.dirname(HERE), "vulndemo.db")

MIN_TERM_WIDTH = 40
MAX_EXCERPT = 56

BOLD, DIM = "1", "2"
RED, GREEN, CYAN, GRAY = "31", "32", "36", "90"


# Los caracteres de dibujo y el separador se eligen segun lo que acepte stdout
# (en un terminal cp1252 no hay "┌", y pintarlo reventaria con UnicodeEncodeError).
def _unicode_output():
    encoding = sys.stdout.encoding or "utf-8"
    try:
        "┌─│·…".encode(encoding)
    except (LookupError, UnicodeEncodeError):
        return False
    return True


UNICODE_OK = _unicode_output()
SEP = " · " if UNICODE_OK else " - "
USE_COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ


class ReportError(Exception):
    """Fallo esperado: se cuenta al usuario sin traza de pila."""


def paint(text, *codes):
    """Envoltorio ANSI; devuelve el texto tal cual si no hay color."""
    if not USE_COLOR or not codes:
        return text
    return "\033[" + ";".join(codes) + "m" + text + "\033[0m"


def char_width(char):
    if unicodedata.combining(char):
        return 0
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def text_width(text):
    return sum(char_width(ch) for ch in text)


def clean(value):
    """Quita controles (ESC incluido), colapsa espacios y recorta extremos."""
    chars = []
    for char in str(value if value is not None else ""):
        if char in "\r\n\t":
            chars.append(" ")
        elif unicodedata.category(char).startswith("C"):
            continue
        else:
            chars.append(char)
    return " ".join("".join(chars).split())


def truncate(text, limit):
    """Recorta por ancho de pantalla, no por numero de caracteres."""
    if text_width(text) <= limit:
        return text
    suffix = "…" if UNICODE_OK else "..."
    room = max(0, limit - text_width(suffix))
    chars = []
    for char in text:
        if room < char_width(char):
            break
        chars.append(char)
        room -= char_width(char)
    return "".join(chars).rstrip() + suffix


def box_style():
    if UNICODE_OK:
        return {"tl": "┌", "tm": "┬", "tr": "┐", "ml": "├", "mm": "┼",
                "mr": "┤", "bl": "└", "bm": "┴", "br": "┘", "h": "─", "v": "│"}
    return {"tl": "+", "tm": "+", "tr": "+", "ml": "+", "mm": "+",
            "mr": "+", "bl": "+", "bm": "+", "br": "+", "h": "-", "v": "|"}


def load_notes(include_private):
    """Devuelve las notas como filas de sqlite3; nunca escribe en la base."""
    if not os.path.isfile(DB_PATH):
        raise ReportError(
            "no encuentro %s.\n"
            "  crea la base arrancando la demo (python3 app.py) o con GET /reset."
            % DB_PATH
        )
    # mode=ro: aunque hubiera un error, esta herramienta no puede modificar nada.
    uri = "file:%s?mode=ro" % urllib.parse.quote(DB_PATH)
    try:
        with contextlib.closing(sqlite3.connect(uri, uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            # Las dos consultas son literales: no se interpola nada en el SQL.
            if include_private:
                sql = "SELECT id, owner, title, body, private FROM notes ORDER BY id"
            else:
                sql = ("SELECT id, owner, title, body, private FROM notes "
                       "WHERE private = 0 ORDER BY id")
            return conn.execute(sql).fetchall()
    except sqlite3.Error as exc:
        detail = str(exc)
        if "no such table" in detail:
            hint = "la base no parece de vulndemo (le falta la tabla notes)"
        elif "not a database" in detail:
            hint = "el fichero no es una base SQLite valida"
        else:
            hint = "revisa permisos o si el fichero esta corrupto"
        raise ReportError("%s: %s" % (hint, detail)) from exc


def notes_as_cells(rows):
    cells = []
    for row in rows:
        private = bool(row["private"])
        cells.append({
            "id": str(row["id"]),
            "owner": clean(row["owner"]) or "-",
            "title": clean(row["title"]) or "(sin titulo)",
            "privacy": "privada" if private else "publica",
            "excerpt": clean(row["body"]) or "-",
            "private": private,
        })
    return cells


def plural(count, one, many):
    return "%d %s" % (count, one if count == 1 else many)


def render(rows, include_private):
    width = max(shutil.get_terminal_size((80, 24)).columns, MIN_TERM_WIDTH)
    style = box_style()
    cells = notes_as_cells(rows)

    header = ("id", "propietario", "titulo", "privacidad", "extracto")
    aligns = ("right", "left", "left", "left", "left")

    id_w = max([len(header[0])] + [len(c["id"]) for c in cells])
    privacy_w = max([len(header[3])] + [len(c["privacy"]) for c in cells])
    # Ancho de la tabla: 1 borde + sum(ancho + 2 espacios) + (n-1) bordes + 1.
    available = max(width - (id_w + privacy_w + 3 * len(header) + 1), 24)
    owner_w = min(
        max([len(header[1])] + [text_width(c["owner"]) for c in cells]),
        max(len(header[1]), available // 4),
    )
    title_w = min(
        max([len(header[2])] + [text_width(c["title"]) for c in cells]),
        max(len(header[2]), available // 3),
    )
    excerpt_w = max(10, min(MAX_EXCERPT, available - owner_w - title_w))
    widths = (id_w, owner_w, title_w, privacy_w, excerpt_w)
    # Si el terminal es tan estrecho que la tabla no cabe, la cabecera sigue a
    # la tabla; asi el bloque mantiene el borde alineado en vez de partirlo.
    frame = max(width, sum(widths) + 3 * len(widths) + 1)

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    title_plain = "vulndemo" + SEP + "notas"
    gap = max(2, frame - text_width(title_plain) - len(stamp))
    out = [paint("vulndemo", BOLD, RED) + paint(SEP + "notas", DIM)
           + " " * gap + paint(stamp, DIM)]
    out.append(paint(style["h"] * frame, GRAY))
    out.append("")

    if not cells:
        out.append(paint("No hay notas que mostrar.", DIM))
        if not include_private:
            out.append(paint("Usa --private para incluir tambien las privadas.", DIM))
        return "\n".join(out)

    def border(left, mid, right):
        return paint(left + mid.join(style["h"] * (w + 2) for w in widths) + right, GRAY)

    def line(items):
        parts = []
        for (plain, painted), cell_width, align in zip(items, widths, aligns):
            pad = " " * max(0, cell_width - text_width(plain))
            body = pad + painted if align == "right" else painted + pad
            parts.append(" " + body + " ")
        bar = paint(style["v"], GRAY)
        return bar + bar.join(parts) + bar

    out.append(border(style["tl"], style["tm"], style["tr"]))
    out.append(line([(h, paint(h, BOLD, CYAN)) for h in header]))
    out.append(border(style["ml"], style["mm"], style["mr"]))

    for cell in cells:
        owner = truncate(cell["owner"], owner_w)
        title = truncate(cell["title"], title_w)
        excerpt = truncate(cell["excerpt"], excerpt_w)
        privacy_codes = (BOLD, RED) if cell["private"] else (GREEN,)
        entries = [
            (cell["id"], paint(cell["id"], CYAN)),
            (owner, owner),
            (title, paint(title, BOLD)),
            (cell["privacy"], paint(cell["privacy"], *privacy_codes)),
            (excerpt, excerpt),
        ]
        out.append(line(entries))

    out.append(border(style["bl"], style["bm"], style["br"]))
    out.append("")

    private_count = sum(1 for c in cells if c["private"])
    public_count = len(cells) - private_count
    summary = "%s%s%s" % (plural(len(cells), "nota", "notas"), SEP,
                          plural(public_count, "publica", "publicas"))
    if include_private:
        summary += SEP + plural(private_count, "privada incluida", "privadas incluidas")
    elif private_count:
        summary += (SEP + plural(private_count, "privada oculta", "privadas ocultas")
                    + " (--private para verlas)")
    out.append(paint(summary + "  " + DB_PATH, DIM))
    return "\n".join(out)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="report.py",
        description="Lista las notas de vulndemo.db en una tabla, sin arrancar el servidor.",
        epilog="Ejemplo: python3 tools/report.py --private",
    )
    parser.add_argument(
        "--private",
        action="store_true",
        dest="include_private",
        help="incluye tambien las notas privadas",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        rows = load_notes(args.include_private)
    except ReportError as exc:
        print(paint("error:", BOLD, RED) + " " + str(exc), file=sys.stderr)
        return 1
    print(render(rows, args.include_private))
    return 0


if __name__ == "__main__":
    sys.exit(main())
