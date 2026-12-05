"""Component 4: export and share.

Parts working together: exporter (PDF with fpdf2, Word with python-docx, email hand-off)
+ NoteRepository (the note is saved and loaded again from a temporary SQLite database)
+ ImageStore (pictures placed inside the note) + SummaryStore (AI summary).
"""

import os

import pytest
from docx import Document

from notevault import exporter
from notevault.models import Note


def save_and_reload(note_repo, note):
    note_repo.save(note)
    return note_repo.get(note.note_id)


def formatted_runs(docx_path):
    """(text, bold, italic, underline) for every run with text in the Word file."""
    return [(r.text, bool(r.bold), bool(r.italic), bool(r.underline))
            for p in Document(docx_path).paragraphs for r in p.runs if r.text.strip()]


def all_text(docx_path):
    return "\n".join(p.text for p in Document(docx_path).paragraphs)


def test_pdf_and_word_keep_formatting_pictures_and_summary(
        note_repo, image_store, summary_store, make_picture, tmp_path, monkeypatch):
    # normal scenario
    note = Note("Circuits")
    note.set_text("Ohm's law V = IR\nSee the photo: done")
    note.lines[0].apply_format(0, 9, "bold")
    note.lines[0].apply_format(10, 16, "italic")
    note.lines[1].apply_format(0, 3, "underline")
    note.add_tag("Exam")
    note = save_and_reload(note_repo, note)
    image_id, file_name = image_store.add_file(make_picture("board.jpg"))
    image_store.save_positions(note.note_id, [(image_id, 2, 15, file_name, 480)])
    summary_store.set(note.note_id, "- V = IR")

    images = image_store.for_note(note.note_id)
    summary = summary_store.get(note.note_id)[0]
    word = tmp_path / "Circuits.docx"
    pdf = tmp_path / "Circuits.pdf"
    exporter.export_docx(str(word), note, images, image_store.folder, summary, font=("Calibri", 12))
    exporter.export_pdf(str(pdf), note, images, image_store.folder, summary, font_size=12)

    runs = formatted_runs(word)
    assert ("Ohm's law", True, False, False) in runs
    assert ("V = IR", False, True, False) in runs
    assert ("See", False, False, True) in runs
    document = Document(word)
    assert len(document.inline_shapes) == 1                         # the picture
    assert round(document.inline_shapes[0].width.inches, 1) == 5.0  # 480 px "Large"
    text = all_text(word)
    assert "Tags: Exam" in text and "AI summary" in text and "- V = IR" in text

    data = pdf.read_bytes()
    assert data.startswith(b"%PDF")
    assert b"/Subtype /Image" in data                               # the picture
    assert b"/Type /Page" in data

    # the PDF writes each piece of text with its style ...
    import fpdf
    styles_used = []
    real_set_font = fpdf.FPDF.set_font

    def recording_set_font(self, family=None, style="", size=0):
        styles_used.append(style)
        return real_set_font(self, family, style, size)

    monkeypatch.setattr(fpdf.FPDF, "set_font", recording_set_font)
    plain = tmp_path / "Circuits_plain.pdf"
    exporter.export_pdf(str(plain), note, images, image_store.folder, summary,
                        font_size=12, compress=False)
    assert {"B", "I", "U"} <= set(styles_used)
    # ... and the underline line is really drawn (looked for in the uncompressed PDF)
    assert b" re f" in plain.read_bytes()

    # and a note without underline has no underline line
    no_underline = Note("Plain")
    no_underline.set_text("just text")
    exporter.export_pdf(str(tmp_path / "plain.pdf"), no_underline, [], image_store.folder,
                        compress=False)
    assert b" re f" not in (tmp_path / "plain.pdf").read_bytes()


def test_empty_note_odd_title_and_overlapping_styles(note_repo, tmp_path):
    # edge scenarios
    empty = save_and_reload(note_repo, Note("Nothing yet"))           # title only, no text
    exporter.export_docx(str(tmp_path / "empty.docx"), empty, [], str(tmp_path))
    exporter.export_pdf(str(tmp_path / "empty.pdf"), empty, [], str(tmp_path))
    assert all_text(tmp_path / "empty.docx").strip() == "Nothing yet"
    assert (tmp_path / "empty.pdf").read_bytes().startswith(b"%PDF")

    # a title with characters Windows does not allow in file names, and curly quotes
    odd = Note('Week 5: "MVC" vs. MVP?')
    odd.set_text("“quoted” – dash • bullet")
    odd.lines[0].apply_format(0, 8, "bold")
    odd.lines[0].apply_format(0, 8, "italic")                       # bold AND italic
    odd = save_and_reload(note_repo, odd)
    name = exporter.safe_file_name(odd.title)
    assert name == "Week 5 MVC vs. MVP"
    path = tmp_path / (name + ".docx")
    exporter.export_docx(str(path), odd, [], str(tmp_path))
    exporter.export_pdf(str(tmp_path / (name + ".pdf")), odd, [], str(tmp_path))
    assert ("“quoted”", True, True, False) in formatted_runs(path)


def test_missing_picture_bad_folder_invalid_note_and_no_email_app(
        note_repo, image_store, make_picture, tmp_path, monkeypatch):
    # error scenarios
    note = Note("Lab 3")
    note.set_text("Results below")
    note = save_and_reload(note_repo, note)
    image_id, file_name = image_store.add_file(make_picture("lab.png"))
    image_store.save_positions(note.note_id, [(image_id, 1, 13, file_name, None)])
    os.remove(image_store.path_for(file_name))                      # picture file deleted

    # the export still works, the missing picture is just left out
    word = tmp_path / "lab.docx"
    exporter.export_docx(str(word), note, image_store.for_note(note.note_id), image_store.folder)
    exporter.export_pdf(str(tmp_path / "lab.pdf"), note, image_store.for_note(note.note_id),
                        image_store.folder)
    assert len(Document(word).inline_shapes) == 0
    assert "Results below" in all_text(word)

    # saving into a folder that does not exist is reported (the window shows the message)
    with pytest.raises(OSError):
        exporter.export_docx(str(tmp_path / "no_such_folder" / "x.docx"), note, [], str(tmp_path))

    # an invalid note (no title) cannot be made, so it can never be exported
    with pytest.raises(ValueError):
        Note("   ")

    # share by email: when no email app can take the attachment, it reports False
    # (the window then opens a plain email and the file's folder instead of crashing)
    def no_mail_app(*args):
        raise OSError("no email program is set up")

    monkeypatch.setattr(exporter, "_mapi_send", no_mail_app)
    monkeypatch.setattr(exporter.subprocess, "run", no_mail_app)
    assert exporter.open_in_mail_app(str(word), "NoteVault note: Lab 3", "attached") is False
