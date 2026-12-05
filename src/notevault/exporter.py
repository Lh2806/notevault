"""Export a note as PDF or Word (.docx), and hand the file to the user's email app.

Bold, italic, underline and the pictures inside the note are kept. If the note has
an AI summary, it is added at the end.

PDF uses fpdf2 and Word uses python-docx (both in requirements.txt).
"""

import ctypes
import io
import os
import re
import subprocess
import sys

try:
    from PIL import Image, ImageOps
except ImportError:
    Image = ImageOps = None

PX_TO_MM = 25.4 / 96     # editor pixels -> millimetres (96 pixels per inch)
DEFAULT_PICTURE_PX = 320  # same as the normal picture size in the window


# ---------------------------------------------------------------- note -> pieces

def safe_file_name(title):
    """A file name made from the note title (no characters Windows does not allow)."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title).strip().rstrip(".")
    return name[:80] or "Note"


def line_pieces(text, formats, pictures):
    """Split one line into pieces in reading order.

    formats  - list of (start, end, style) for this line
    pictures - list of (col, file_name, width) for this line
    Returns a list of ("text", piece, set_of_styles) and ("picture", file_name, width).
    """
    cuts = {0, len(text)}
    for start, end, _style in formats:
        cuts.update((start, end))
    by_col = {}
    for col, file_name, width in pictures:
        col = max(0, min(col, len(text)))
        cuts.add(col)
        by_col.setdefault(col, []).append((file_name, width))

    points = sorted(c for c in cuts if 0 <= c <= len(text))
    pieces = []
    for i, start in enumerate(points):
        for file_name, width in by_col.get(start, []):
            pieces.append(("picture", file_name, width))
        if i + 1 < len(points):
            end = points[i + 1]
            styles = {s for a, b, s in formats if a <= start and end <= b}
            pieces.append(("text", text[start:end], styles))
    return pieces


def note_lines(note, images):
    """The pieces of every line of a note.

    images: list of (image_id, line_number, col, file_name, width) from ImageStore.for_note.
    """
    pictures_by_line = {}
    for _image_id, line_number, col, file_name, width in images:
        pictures_by_line.setdefault(line_number, []).append((col, file_name, width))
    result = []
    for line in note.lines:
        formats = [(r.start, r.end, r.style) for r in line.formats]
        result.append(line_pieces(line.text, formats, pictures_by_line.get(line.number, [])))
    return result


def _open_picture(path):
    """The picture as a Pillow image, turned upright (phone photos), or None."""
    if Image is None or not os.path.exists(path):
        return None
    try:
        img = ImageOps.exif_transpose(Image.open(path))
        return img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")
    except OSError:
        return None


def _picture_px(width):
    return width or DEFAULT_PICTURE_PX


# ---------------------------------------------------------------- PDF

def _pdf_font(pdf):
    """Use Arial from Windows (handles most characters); otherwise the built-in Helvetica."""
    folder = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    files = {"": "arial.ttf", "B": "arialbd.ttf", "I": "ariali.ttf", "BI": "arialbi.ttf"}
    paths = {style: os.path.join(folder, name) for style, name in files.items()}
    if all(os.path.exists(p) for p in paths.values()):
        try:
            for style, path in paths.items():
                pdf.add_font("NoteFont", style, path)
            return "NoteFont", lambda s: s
        except Exception:
            pass

    replacements = {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                    "\u2013": "-", "\u2014": "-", "\u2022": "-", "\u203a": ">", "\u2026": "..."}

    def latin1(s):
        for old, new in replacements.items():
            s = s.replace(old, new)
        return s.encode("latin-1", "replace").decode("latin-1")

    return "Helvetica", latin1


def export_pdf(path, note, images, image_folder, summary=None, font_size=12, compress=True):
    """Save the note as a PDF file at path.

    compress=False writes the page contents as readable text (used by the tests to
    check that bold, italic and underline are really in the PDF).
    """
    from fpdf import FPDF

    pdf = FPDF(format="Letter")
    pdf.set_compression(compress)
    pdf.set_margins(20, 20, 20)
    pdf.set_auto_page_break(True, margin=20)
    pdf.set_title(note.title)
    pdf.add_page()
    family, clean = _pdf_font(pdf)
    line_height = font_size * 0.5   # millimetres

    pdf.set_font(family, "B", 20)
    pdf.write(9, clean(note.title))
    pdf.ln(11)
    if note.tags:
        pdf.set_font(family, "", 10)
        pdf.set_text_color(107, 107, 107)
        pdf.write(5, clean("Tags: " + ", ".join(t.name for t in note.tags)))
        pdf.set_text_color(0, 0, 0)
        pdf.ln(9)

    for pieces in note_lines(note, images):
        for piece in pieces:
            if piece[0] == "text":
                _kind, text, styles = piece
                style = ("B" if "bold" in styles else "") + ("I" if "italic" in styles else "")
                style += "U" if "underline" in styles else ""
                pdf.set_font(family, style, font_size)
                pdf.write(line_height, clean(text))
            else:
                _kind, file_name, width = piece
                img = _open_picture(os.path.join(image_folder, file_name))
                if img is None:
                    continue
                if pdf.get_x() > pdf.l_margin + 0.5:   # pictures start on their own row
                    pdf.ln(line_height)
                pdf.image(img, w=min(_picture_px(width) * PX_TO_MM, pdf.epw))
        pdf.ln(line_height)

    if summary:
        pdf.ln(line_height)
        pdf.set_font(family, "B", 13)
        pdf.write(7, "AI summary")
        pdf.ln(8)
        pdf.set_font(family, "", font_size)
        pdf.write(line_height, clean(summary))
        pdf.ln(line_height)

    pdf.output(path)


# ---------------------------------------------------------------- Word

def export_docx(path, note, images, image_folder, summary=None, font=("Calibri", 12)):
    """Save the note as a Word (.docx) file at path, in the note's font."""
    from docx import Document
    from docx.shared import Inches, Pt, RGBColor

    family, size = font
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = family
    normal.font.size = Pt(size)
    doc.core_properties.title = note.title

    doc.add_heading(note.title, level=1)
    if note.tags:
        run = doc.add_paragraph().add_run("Tags: " + ", ".join(t.name for t in note.tags))
        run.italic = True
        run.font.color.rgb = RGBColor(0x6B, 0x6B, 0x6B)

    for pieces in note_lines(note, images):
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(2)
        for piece in pieces:
            if piece[0] == "text":
                _kind, text, styles = piece
                run = paragraph.add_run(text)
                run.bold = "bold" in styles
                run.italic = "italic" in styles
                run.underline = "underline" in styles
            else:
                _kind, file_name, width = piece
                picture = _docx_picture(os.path.join(image_folder, file_name))
                if picture is not None:
                    inches = min(_picture_px(width) / 96, 6.0)   # 6.5 inch wide text area
                    paragraph.add_run().add_picture(picture, width=Inches(inches))

    if summary:
        doc.add_heading("AI summary", level=2)
        for line in summary.splitlines():
            doc.add_paragraph(line)

    doc.save(path)


def _docx_picture(path):
    """A picture Word can use: turned upright and saved as PNG or JPEG in memory."""
    img = _open_picture(path)
    if img is None:
        return path if os.path.exists(path) else None
    buffer = io.BytesIO()
    if img.mode == "RGBA":
        img.save(buffer, format="PNG")
    else:
        img.save(buffer, format="JPEG", quality=90)
    buffer.seek(0)
    return buffer


# ---------------------------------------------------------------- email

def open_in_mail_app(path, subject, body):
    """Open a new email in the user's email app with the file attached.

    Returns True if an email app opened (or the user closed it), False if no email
    app could take the attachment. Windows uses Simple MAPI (Outlook, Thunderbird
    and other desktop email apps); Mac uses Mail; Linux uses xdg-email.
    """
    try:
        if sys.platform == "win32":
            return _mapi_send(path, subject, body)
        if sys.platform == "darwin":
            return subprocess.run(["open", "-a", "Mail", path]).returncode == 0
        return subprocess.run(["xdg-email", "--subject", subject, "--body", body,
                               "--attach", path]).returncode == 0
    except Exception:
        return False


def _mapi_send(path, subject, body):
    from ctypes import POINTER, Structure, byref, c_char_p, c_size_t, c_ulong, c_void_p

    class MapiFileDesc(Structure):
        _fields_ = [("ulReserved", c_ulong), ("flFlags", c_ulong), ("nPosition", c_ulong),
                    ("lpszPathName", c_char_p), ("lpszFileName", c_char_p),
                    ("lpFileType", c_void_p)]

    class MapiMessage(Structure):
        _fields_ = [("ulReserved", c_ulong), ("lpszSubject", c_char_p),
                    ("lpszNoteText", c_char_p), ("lpszMessageType", c_char_p),
                    ("lpszDateReceived", c_char_p), ("lpszConversationID", c_char_p),
                    ("flFlags", c_ulong), ("lpOriginator", c_void_p),
                    ("nRecipCount", c_ulong), ("lpRecips", c_void_p),
                    ("nFileCount", c_ulong), ("lpFiles", POINTER(MapiFileDesc))]

    def ansi(text):
        return text.encode("mbcs", "replace")

    attachment = MapiFileDesc(0, 0, 0xFFFFFFFF, ansi(os.path.abspath(path)),
                              ansi(os.path.basename(path)), None)
    message = MapiMessage(0, ansi(subject), ansi(body), None, None, None, 0, None,
                          0, None, 1, ctypes.pointer(attachment))
    send = ctypes.windll.mapi32.MAPISendMail
    send.argtypes = [c_size_t, c_size_t, POINTER(MapiMessage), c_ulong, c_ulong]
    send.restype = c_ulong
    MAPI_LOGON_UI, MAPI_DIALOG = 0x1, 0x8
    result = send(0, 0, byref(message), MAPI_LOGON_UI | MAPI_DIALOG, 0)
    return result in (0, 1)   # 0 = sent / opened, 1 = the user closed the email
