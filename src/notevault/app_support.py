"""Helpers for the NoteVault desktop window (app.py).

Everything here works without a screen, so it can be checked on its own:
- LocalFolderCloud: a simulated Cloud Storage Service that writes to a folder
- ImageStore: remembers where handwritten-note pictures sit inside a note, and their size
- NoteFontStore: remembers the font name and size chosen for each note
- editor_dump_to_parts: turns the editor contents into lines, formatting and pictures
- helpers for listing subjects, deleting notes and loading sample notes
"""

import json
import os
import shutil
from datetime import datetime

from notevault.cloud import CloudStorageClient
from notevault.errors import CloudUnavailableError
from notevault.models import FormatRange, new_id

STYLES = FormatRange.STYLES  # ("bold", "italic", "underline")


# ---------------------------------------------------------------- cloud

class LocalFolderCloud(CloudStorageClient):
    """Simulated cloud for the demo.

    Uploads are written as JSON files into a folder. Setting online = False acts
    like the computer lost its internet connection, so uploads fail and NoteVault
    keeps the temporary copy until the connection is back.
    """

    def __init__(self, folder):
        self.folder = folder
        self.online = True
        os.makedirs(folder, exist_ok=True)

    def upload(self, note_id, content):
        if not self.online:
            raise CloudUnavailableError("no internet connection (offline mode)")
        record = {
            "note_id": note_id,
            "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "content": json.loads(content),
        }
        path = os.path.join(self.folder, f"{note_id}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2)

    def list_uploads(self):
        """Every note in the cloud folder, newest upload first."""
        records = []
        for name in os.listdir(self.folder):
            if name.endswith(".json"):
                with open(os.path.join(self.folder, name), encoding="utf-8") as f:
                    records.append(json.load(f))
        return sorted(records, key=lambda r: r["uploaded_at"], reverse=True)


# ---------------------------------------------------------------- pictures

class ImageStore:
    """Pictures of handwritten notes, placed anywhere inside a note.

    The picture files are copied into the app's images folder. The table keeps
    which note each picture belongs to, its line and column in the note, and the
    width it is shown at (None means the normal size).
    """

    SCHEMA = """
    CREATE TABLE IF NOT EXISTS note_images (
        image_id    TEXT PRIMARY KEY,
        note_id     TEXT NOT NULL REFERENCES notes(note_id) ON DELETE CASCADE,
        line_number INTEGER NOT NULL,
        col         INTEGER NOT NULL,
        position    INTEGER NOT NULL,
        file_name   TEXT NOT NULL,
        width       INTEGER
    );
    """

    def __init__(self, database, folder):
        self.conn = database.conn
        self.folder = folder
        os.makedirs(folder, exist_ok=True)
        self.conn.executescript(self.SCHEMA)
        # databases made before picture sizes existed get the new column
        columns = [row[1] for row in self.conn.execute("PRAGMA table_info(note_images)")]
        if "width" not in columns:
            with self.conn:
                self.conn.execute("ALTER TABLE note_images ADD COLUMN width INTEGER")

    def add_file(self, source_path):
        """Copy a picture into the images folder. Returns (image_id, file_name)."""
        image_id = "img" + new_id()
        ext = os.path.splitext(source_path)[1].lower() or ".png"
        file_name = image_id + ext
        shutil.copyfile(source_path, os.path.join(self.folder, file_name))
        return image_id, file_name

    def path_for(self, file_name):
        return os.path.join(self.folder, file_name)

    def save_positions(self, note_id, images):
        """images: list of (image_id, line_number, col, file_name, width) in note order."""
        with self.conn:
            self.conn.execute("DELETE FROM note_images WHERE note_id = ?", (note_id,))
            for position, (image_id, line_number, col, file_name, width) in enumerate(images):
                self.conn.execute(
                    "INSERT INTO note_images "
                    "(image_id, note_id, line_number, col, position, file_name, width) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (image_id, note_id, line_number, col, position, file_name, width),
                )

    def for_note(self, note_id):
        """List of (image_id, line_number, col, file_name, width) in note order."""
        rows = self.conn.execute(
            "SELECT image_id, line_number, col, file_name, width FROM note_images "
            "WHERE note_id = ? ORDER BY position",
            (note_id,),
        ).fetchall()
        return [(r[0], r[1], r[2], r[3], r[4]) for r in rows]


# ---------------------------------------------------------------- fonts

class NoteFontStore:
    """The font name and size chosen for each note.

    This is a display setting kept on this computer, like the picture positions.
    """

    SCHEMA = """
    CREATE TABLE IF NOT EXISTS note_fonts (
        note_id TEXT PRIMARY KEY REFERENCES notes(note_id) ON DELETE CASCADE,
        family  TEXT NOT NULL,
        size    INTEGER NOT NULL
    );
    """

    def __init__(self, database):
        self.conn = database.conn
        self.conn.executescript(self.SCHEMA)

    def get(self, note_id):
        """(family, size) for the note, or None if it uses the normal font."""
        row = self.conn.execute(
            "SELECT family, size FROM note_fonts WHERE note_id = ?", (note_id,)
        ).fetchone()
        return (row[0], row[1]) if row else None

    def set(self, note_id, family, size):
        with self.conn:
            self.conn.execute(
                "INSERT INTO note_fonts (note_id, family, size) VALUES (?, ?, ?) "
                "ON CONFLICT(note_id) DO UPDATE SET family = excluded.family, "
                "size = excluded.size",
                (note_id, family, size),
            )


# ---------------------------------------------------------------- editor <-> note

def editor_dump_to_parts(dump_items):
    """Turn the result of tkinter Text.dump(text=True, tag=True, image=True)
    into plain note parts.

    Returns (lines, formats, images):
      lines   - list of line strings (pictures are not part of the text)
      formats - list of (line_number, start, end, style)
      images  - list of (image_name, line_number, col), col counted in plain text
    """
    lines = [[]]          # each line is a list of sets of styles, one per character
    texts = [[]]          # the characters of each line
    images = []
    active = set()

    for key, value, _index in dump_items:
        if key == "tagon" and value in STYLES:
            active.add(value)
        elif key == "tagoff" and value in STYLES:
            active.discard(value)
        elif key == "image":
            images.append((value, len(lines), len(texts[-1])))
        elif key == "text":
            for ch in value:
                if ch == "\n":
                    lines.append([])
                    texts.append([])
                else:
                    lines[-1].append(frozenset(active))
                    texts[-1].append(ch)

    formats = []
    for line_number, styles_per_char in enumerate(lines, start=1):
        for style in STYLES:
            start = None
            for i, styles in enumerate(styles_per_char + [frozenset()]):
                if style in styles and start is None:
                    start = i
                elif style not in styles and start is not None:
                    formats.append((line_number, start, i, style))
                    start = None

    return ["".join(t) for t in texts], formats, images


def apply_parts_to_note(note, lines, formats):
    """Put editor lines and formatting into a Note from models.py."""
    note.set_text("\n".join(lines))
    for line_number, start, end, style in formats:
        note.lines[line_number - 1].apply_format(start, end, style)


def note_formats(note):
    """All formatting of a note as (line_number, start, end, style)."""
    return [
        (line.number, r.start, r.end, r.style)
        for line in note.lines
        for r in line.formats
    ]


# ---------------------------------------------------------------- database helpers

def all_subjects(database):
    """Every subject as (subject_id, name, parent_id), sorted by name."""
    rows = database.conn.execute(
        "SELECT subject_id, name, parent_id FROM subjects ORDER BY name"
    ).fetchall()
    return [(r[0], r[1], r[2]) for r in rows]


def delete_note(database, note_id):
    """Delete a note. Its lines, formatting, tags, pictures and pending copy go with it."""
    with database.conn:
        database.conn.execute("DELETE FROM notes WHERE note_id = ?", (note_id,))


def load_sample_notes(note_manager, subject_repo):
    """A few notes so the app is not empty the first time it opens."""
    from notevault.models import Subject

    se = Subject("Software Engineering")
    week5 = Subject("Week 5 - Architecture", parent=se)
    calc = Subject("Calculus")
    for subject in (se, week5, calc):
        subject_repo.save(subject)

    welcome = note_manager.create_note("Welcome to NoteVault")
    welcome.set_text(
        "NoteVault keeps your class notes organized.\n"
        "Make text bold, italic or underlined.\n"
        "Notes are saved on this computer and uploaded to the cloud automatically.\n"
        "Use Insert Photo to add a picture of your handwritten notes."
    )
    welcome.lines[1].apply_format(10, 14, "bold")
    welcome.lines[1].apply_format(16, 22, "italic")
    welcome.lines[1].apply_format(26, 36, "underline")
    welcome.add_tag("Getting Started")
    note_manager.autosave(welcome)

    mvc = note_manager.create_note("MVC Pattern", subject_id=week5.subject_id)
    mvc.set_text(
        "Model - the data and rules\n"
        "View - what the user sees\n"
        "Controller - handles input and updates the model\n"
        "Exam tip: know how MVC separates concerns."
    )
    mvc.lines[0].apply_format(0, 5, "bold")
    mvc.lines[1].apply_format(0, 4, "bold")
    mvc.lines[2].apply_format(0, 10, "bold")
    mvc.lines[3].apply_format(0, 8, "underline")
    mvc.add_tag("Week 5")
    mvc.add_tag("Exam")
    note_manager.autosave(mvc)

    deriv = note_manager.create_note("Derivatives", subject_id=calc.subject_id)
    deriv.set_text(
        "Power rule: d/dx x^n = n x^(n-1)\n"
        "Chain rule: d/dx f(g(x)) = f'(g(x)) g'(x)"
    )
    deriv.lines[0].apply_format(0, 10, "bold")
    deriv.lines[1].apply_format(0, 10, "bold")
    deriv.add_tag("Exam")
    note_manager.autosave(deriv)
