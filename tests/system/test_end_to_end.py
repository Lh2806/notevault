"""System tests: end-to-end scenarios through the real NoteVault window and services.

S1  Write, organize, format, tag, autosave to the cloud, search, reopen after restart
S2  Handwritten photo -> text with AI, AI summary, export to Word and PDF, email
S3  Failure: offline editing, AI service unavailable, invalid input, back online
S4  Real cloud backup to a chosen (OneDrive-style) folder, folder goes missing, recovers
S5  Organize from the subject list: move, right-click delete note / subject, email fallback

See tests/system/conftest.py for how the window is driven and what is faked.
"""

import json
import os
import shutil

from docx import Document

from fakes import FakeAIClient, no_internet_error
from notevault import app as A

SE = "Software Engineering"
WEEK5 = "Software Engineering / Week 5 - Architecture"
UNFILED = "(Unfiled - no subject)"


def note_id(app, title):
    return [n.note_id for n in app.note_repo.all() if n.title == title][0]


def subject_id(app, name):
    return [sid for sid, n, _p in A.all_subjects(app.db) if n == name][0]


def cloud_lines(app, nid):
    with open(os.path.join(app.cloud.folder, f"{nid}.json"), encoding="utf-8") as f:
        return json.load(f)["content"]["lines"]


def type_in(entry, text):
    """Type into a search / tag box (they show grey hint text while empty)."""
    entry._focus_in()
    entry.delete(0, "end")
    entry.insert(0, text)


def docx_text(path):
    return "\n".join(p.text for p in Document(path).paragraphs)


# ----------------------------------------------------------------------------- S1

def test_s1_write_organize_format_sync_search_and_reopen(gui, tmp_path):
    app = gui.start()

    # new note created straight into a parent subject while "All notes" is selected
    app.current_subject = None
    gui.dialog_answers.append({"entry": "Lecture 12 - Testing", "combo": SE})
    app.new_note()
    nid = app.current_note.note_id
    assert app.note_repo.get(nid).subject_id == subject_id(app, SE)
    assert app.subject_tree.parent(A.NOTE_PREFIX + nid) == subject_id(app, SE)

    # write two lines, make words bold and underlined, add a tag
    app.text.insert("1.0", "Unit tests check one class\nComponent tests check parts together")
    app.text.tag_add("sel", "1.0", "1.10")
    app.toggle_format("bold")
    app.text.tag_remove("sel", "1.0", "end")
    app.text.tag_add("sel", "2.0", "2.9")
    app.toggle_format("underline")
    gui.dialog_answers.append({"entry": "Final Exam"})
    app.add_tag()
    app.save_now(force=True)

    # autosave: saved on this computer and uploaded, temporary copy deleted
    assert cloud_lines(app, nid) == ["Unit tests check one class",
                                     "Component tests check parts together"]
    assert app.note_repo.list_pending() == []
    assert app.cloud_text.cget("text") == "All notes synced to cloud"

    # keyword search (inside the selected subject) and partial tag filter
    type_in(app.search_entry, "component")
    app.run_search()
    assert nid in app.list_note_ids
    type_in(app.tag_entry, "fin")
    app.run_tag_filter()
    assert app.list_note_ids == [nid]

    # close and open the app again: the note, formatting and tag are still there
    gui.close(app)
    app = gui.start(data_dir=tmp_path / "data")
    app.open_note(nid)
    assert app.text.get("1.0", "end-1c").startswith("Unit tests check one class")
    assert "bold" in app.text.tag_names("1.2")
    assert "underline" in app.text.tag_names("2.2")
    assert [t.name for t in app.current_note.tags] == ["Final Exam"]


# ----------------------------------------------------------------------------- S2

def test_s2_photo_to_text_summary_export_and_email(gui, make_picture, tmp_path, monkeypatch):
    fake = FakeAIClient(handwriting_reply="F = ma\nForce = mass x acceleration",
                        summary_reply="- Newton's second law: F = ma")
    app = gui.start(ai_client=fake)
    gui.dialog_answers.append({"entry": "Physics - Week 3", "combo": UNFILED})
    app.new_note()
    nid = app.current_note.note_id
    app.text.insert("1.0", "Newton's laws")
    app.text.tag_add("sel", "1.0", "1.8")
    app.toggle_format("italic")
    app.text.mark_set("insert", "end")

    # insert a photo of handwritten notes and say Yes to "Convert to text?"
    gui.files.append(make_picture("board.jpg"))
    gui.yes_no.append(True)
    app.insert_photo()
    gui.finish_ai(app)
    assert fake.requests[0]["messages"][0]["content"][0]["type"] == "image"
    app.save_now()
    assert "F = ma\nForce = mass x acceleration" in app.text.get("1.0", "end")
    assert len(app.pictures_in_editor()) == 1                 # photo stays in the note
    assert len(app.images.for_note(nid)) == 1
    assert len(app.originals.winfo_children()) == 1           # and is shown below the note

    # AI summary is shown and saved with the note
    app.summarize_note()
    gui.finish_ai(app)
    assert app.summaries.get(nid)[0] == "- Newton's second law: F = ma"
    assert app.summary_text.cget("text") == "- Newton's second law: F = ma"

    # export to Word and PDF (say No to "Open it now?")
    word, pdf = tmp_path / "physics.docx", tmp_path / "physics.pdf"
    gui.files += [str(word), str(pdf)]
    gui.yes_no += [False, False]
    app.export_note("docx")
    app.export_note("pdf")
    text = docx_text(word)
    assert "F = ma" in text and "AI summary" in text
    assert len(Document(word).inline_shapes) == 1
    assert ("Newton's", True) in [(r.text, bool(r.italic)) for p in Document(word).paragraphs
                                  for r in p.runs]
    assert pdf.read_bytes().startswith(b"%PDF")

    # share by email: the note is exported and handed to the email app
    sent = []
    monkeypatch.setattr(A, "open_in_mail_app", lambda path, subject, body: sent.append(
        (path, subject)) or True)
    gui.dialog_answers.append({"press": "Word"})
    app.email_note()
    gui.wait_until(app, lambda: app.local_status.cget("text") == "Email ready in your email app")
    path, subject = sent[0]
    assert subject == "NoteVault note: Physics - Week 3"
    assert path.endswith("Physics - Week 3.docx") and os.path.exists(path)


# ----------------------------------------------------------------------------- S3

def test_s3_offline_ai_unavailable_invalid_input_then_back_online(gui):
    fake = FakeAIClient()
    app = gui.start(ai_client=fake)
    nid = note_id(app, "MVC Pattern")
    app.open_note(nid)
    notes_before = len(app.note_repo.all())

    # the internet goes away: editing still saves on this computer
    app.online_var.set(False)
    app.toggle_online()
    app.text.insert("end", "\nWritten offline")
    app.save_now(force=True)
    assert app.note_repo.get(nid).text.endswith("Written offline")
    assert len(app.note_repo.list_pending()) == 1
    assert "Written offline" not in cloud_lines(app, nid)
    assert app.cloud_text.cget("text").startswith("Offline")

    # AI while offline: "AI service unavailable", no request, no crash, no summary
    app.summarize_note()
    assert gui.messages[-1][:2] == ("warning", "AI service unavailable")
    assert fake.requests == [] and app.summaries.get(nid) is None and not app.ai_busy

    # invalid input is refused with a message or ignored, never saved
    app.search_entry.clear()
    app.run_search()                                          # empty keyword
    assert gui.messages[-1][0] == "info"
    gui.dialog_answers.append({"entry": "   ", "combo": SE})  # blank note title
    app.new_note()
    gui.dialog_answers.append({"entry": ""})                  # blank tag
    app.add_tag()
    assert len(app.note_repo.all()) == notes_before
    assert app.current_note.tags and [t.name for t in app.current_note.tags] == ["Exam", "Week 5"]

    # back online: the waiting copy uploads by itself
    app.online_var.set(True)
    app.toggle_online()
    assert app.note_repo.list_pending() == []
    assert cloud_lines(app, nid)[-1] == "Written offline"

    # online, but the AI service cannot be reached: message, note unchanged
    app.ai = A.AIService(client=FakeAIClient(error=no_internet_error()))
    app.summarize_note()
    gui.finish_ai(app)
    assert gui.messages[-1][:2] == ("warning", "AI service unavailable")
    assert "No internet connection" in gui.messages[-1][2]
    assert app.note_repo.get(nid).text.endswith("Written offline")


# ----------------------------------------------------------------------------- S4

def test_s4_backup_to_chosen_cloud_folder_and_recover_when_missing(gui, make_picture, tmp_path):
    app = gui.start()
    nid = note_id(app, "Welcome to NoteVault")
    app.open_note(nid)
    gui.files.append(make_picture("page.png"))
    gui.yes_no.append(False)                                  # do not convert to text
    app.insert_photo()

    # choose the OneDrive folder in View cloud
    onedrive = tmp_path / "OneDrive"
    onedrive.mkdir()
    gui.files.append(str(onedrive))
    app.choose_cloud_folder(A.tk.Toplevel(app.root))
    backup = onedrive / "NoteVault"
    assert app.cloud.folder == str(backup)
    assert len(list(backup.glob("*.json"))) == len(app.note_repo.all())   # every note
    assert len(list((backup / "pictures").iterdir())) == 1                # and the picture
    assert "now backs up to" in gui.messages[-1][2]

    # the choice is remembered after a restart
    gui.close(app)
    app = gui.start(data_dir=tmp_path / "data")
    assert app.cloud.folder == str(backup)
    app.open_note(nid)

    # the folder disappears (e.g. OneDrive signed out): edits wait, nothing is lost
    shutil.move(str(onedrive), str(tmp_path / "OneDrive_moved"))
    (tmp_path / "OneDrive").write_text("not a folder")
    app.text.insert("end", "\nEdited while OneDrive was missing")
    app.save_now(force=True)
    assert len(app.note_repo.list_pending()) == 1
    assert app.note_repo.get(nid).text.endswith("Edited while OneDrive was missing")

    # the folder comes back: Sync now uploads the waiting note
    os.remove(tmp_path / "OneDrive")
    shutil.move(str(tmp_path / "OneDrive_moved"), str(onedrive))
    app.sync_now()
    assert gui.messages[-1][2] == "Uploaded 1 waiting note(s) to the cloud."
    assert cloud_lines(app, nid)[-1] == "Edited while OneDrive was missing"

    # switch back to the simulated cloud
    app.change_cloud_folder(app.default_cloud)
    assert app.settings.get("cloud_folder") is None


# ----------------------------------------------------------------------------- S5

def test_s5_subject_list_move_delete_and_email_fallback(gui, monkeypatch):
    app = gui.start()
    tree = app.subject_tree
    deriv, mvc = note_id(app, "Derivatives"), note_id(app, "MVC Pattern")

    # the subject list shows the notes inside each subject
    assert tree.parent(A.NOTE_PREFIX + mvc) == subject_id(app, "Week 5 - Architecture")

    # move Derivatives into the parent subject Software Engineering
    app.open_note(deriv)
    gui.dialog_answers.append({"combo": SE})
    app.move_note()
    assert tree.parent(A.NOTE_PREFIX + deriv) == subject_id(app, SE)

    # right-click a note in the subject list -> Delete note
    gui.yes_no.append(True)
    gui.right_click_tree(app, A.NOTE_PREFIX + mvc, "Delete note")
    assert gui.menus[-1] == ["Rename note", "Move to subject...", "Delete note"]
    assert app.note_repo.get(mvc) is None and not tree.exists(A.NOTE_PREFIX + mvc)

    # right-click a subject -> Delete subject: sub-subjects go, notes move to Unfiled
    gui.yes_no.append(True)
    gui.right_click_tree(app, subject_id(app, SE), "Delete subject")
    assert "Delete subject" in gui.menus[-1]
    assert [n for _s, n, _p in A.all_subjects(app.db)] == ["Calculus"]
    assert app.note_repo.get(deriv).subject_id is None
    assert tree.parent(A.NOTE_PREFIX + deriv) == A.UNFILED_NODE

    # email when the email app cannot attach files: plain email + the file's folder
    monkeypatch.setattr(A, "open_in_mail_app", lambda *args: False)
    app.open_note(deriv)
    gui.dialog_answers.append({"press": "PDF"})
    app.email_note()
    gui.wait_until(app, lambda: gui.opened_links)
    assert gui.opened_links[0].startswith("mailto:?subject=NoteVault%20note%3A%20Derivatives")
    assert gui.shown_files[0].endswith("Derivatives.pdf") and os.path.exists(gui.shown_files[0])
    assert "Drag" in gui.messages[-1][2]
