"""Helpers for the NoteVault desktop window (app.py).

Everything here works without a screen, so it can be checked on its own:
- LocalFolderCloud: cloud storage through a folder (simulated, or a OneDrive-style
  folder that a real cloud service syncs)
- SummaryStore: the AI summary saved with each note
- AppSettings: small settings such as the chosen cloud folder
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
    """Cloud storage through a folder.

    Uploads are written as JSON files into a folder. By default the folder is
    notevault_data/cloud (a simulated cloud, like the fake cloud in the tests).
    When the user chooses a folder that a cloud service syncs, such as their
    OneDrive, Google Drive or Dropbox folder, that service uploads the files, so
    the notes are really backed up online.

    Setting online = False acts like the computer lost its internet connection,
    so uploads fail and NoteVault keeps the temporary copy until the connection
    is back. A folder that cannot be written (for example OneDrive was removed)
    also counts as "cloud unavailable", so nothing is lost.
    """

    PICTURES = "pictures"

    def __init__(self, folder):
        self.folder = folder
        self.online = True
        os.makedirs(folder, exist_ok=True)

    def set_folder(self, folder):
        """Use a different folder for the cloud (raises OSError if it cannot be made)."""
        os.makedirs(folder, exist_ok=True)
        self.folder = folder

    def upload(self, note_id, content):
        if not self.online:
            raise CloudUnavailableError("no internet connection (offline mode)")
        record = {
            "note_id": note_id,
            "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "content": json.loads(content),
        }
        path = os.path.join(self.folder, f"{note_id}.json")
        try:
            os.makedirs(self.folder, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(record, f, indent=2)
        except OSError as e:
            raise CloudUnavailableError(f"cloud folder could not be written ({e})")

    def backup_pictures(self, source_folder, file_names):
        """Copy note pictures into the cloud folder. Returns how many were copied."""
        if not self.online:
            return 0
        target = os.path.join(self.folder, self.PICTURES)
        copied = 0
        try:
            os.makedirs(target, exist_ok=True)
            for name in file_names:
                source = os.path.join(source_folder, name)
                destination = os.path.join(target, name)
                if os.path.exists(source) and not os.path.exists(destination):
                    shutil.copyfile(source, destination)
                    copied += 1
        except OSError:
            pass  # tried again at the next sync
        return copied

    def list_uploads(self):
        """Every note in the cloud folder, newest upload first."""
        records = []
        if not os.path.isdir(self.folder):
            return records
        for name in os.listdir(self.folder):
            if name.endswith(".json"):
                try:
                    with open(os.path.join(self.folder, name), encoding="utf-8") as f:
                        records.append(json.load(f))
                except (OSError, ValueError):
                    continue  # a file the cloud service is still downloading
        return sorted(records, key=lambda r: r.get("uploaded_at", ""), reverse=True)


def suggested_cloud_folders():
    """Cloud-synced folders found on this computer, as (name, path)."""
    home = os.path.expanduser("~")
    found = []
    for name, path in (
        ("OneDrive", os.environ.get("OneDrive")),
        ("OneDrive (school or work)", os.environ.get("OneDriveCommercial")),
        ("Google Drive", os.path.join(home, "Google Drive")),
        ("Google Drive", "G:\\My Drive"),
        ("Dropbox", os.path.join(home, "Dropbox")),
        ("iCloud Drive", os.path.join(home, "iCloudDrive")),
    ):
        if path and os.path.isdir(path) and path not in [p for _n, p in found]:
            found.append((name, path))
    return found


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

    def all_file_names(self):
        """File names of every picture used in any note (for the cloud backup)."""
        return [r[0] for r in self.conn.execute("SELECT DISTINCT file_name FROM note_images")]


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


# ---------------------------------------------------------------- AI summaries

class SummaryStore:
    """The AI summary of each note, saved with the note in the database.

    The summary is deleted together with its note.
    """

    SCHEMA = """
    CREATE TABLE IF NOT EXISTS note_summaries (
        note_id    TEXT PRIMARY KEY REFERENCES notes(note_id) ON DELETE CASCADE,
        summary    TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """

    def __init__(self, database):
        self.conn = database.conn
        self.conn.executescript(self.SCHEMA)

    def get(self, note_id):
        """(summary, created_at) for the note, or None if it has no summary."""
        row = self.conn.execute(
            "SELECT summary, created_at FROM note_summaries WHERE note_id = ?", (note_id,)
        ).fetchone()
        return (row[0], row[1]) if row else None

    def set(self, note_id, summary):
        created_at = datetime.now().strftime("%b %d, %Y %I:%M %p")
        with self.conn:
            self.conn.execute(
                "INSERT INTO note_summaries (note_id, summary, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(note_id) DO UPDATE SET summary = excluded.summary, "
                "created_at = excluded.created_at",
                (note_id, summary, created_at),
            )

    def delete(self, note_id):
        with self.conn:
            self.conn.execute("DELETE FROM note_summaries WHERE note_id = ?", (note_id,))


# ---------------------------------------------------------------- settings

class AppSettings:
    """Small app settings kept on this computer (for example the chosen cloud folder)."""

    SCHEMA = """
    CREATE TABLE IF NOT EXISTS app_settings (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """

    def __init__(self, database):
        self.conn = database.conn
        self.conn.executescript(self.SCHEMA)

    def get(self, key, default=None):
        row = self.conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def set(self, key, value):
        with self.conn:
            if value is None:
                self.conn.execute("DELETE FROM app_settings WHERE key = ?", (key,))
            else:
                self.conn.execute(
                    "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value),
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


def note_titles(database):
    """Every note as (note_id, title, subject_id), sorted by title (for the subject list)."""
    rows = database.conn.execute(
        "SELECT note_id, title, subject_id FROM notes ORDER BY title COLLATE NOCASE"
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
