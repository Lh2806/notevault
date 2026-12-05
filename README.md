# NoteVault

NoteVault is a stand-alone desktop note-taking app (Software Engineering class project,
Youngstown State University). Team: LeBraun Hall and Andrew Gibson.

This repository has the core classes from our Assignment 3 design, the automated tests
from Assignment 4 (Unit and Component Testing), and the NoteVault desktop app built on
top of those classes for the final project.

## Features

### Notes and formatting
- Create, rename (F2 or click the title) and delete notes
- Numbered lines shown beside the editor
- **Bold**, *italic* and underline (toolbar buttons or Ctrl+B, Ctrl+I, Ctrl+U)
- A font name and text size for each note
- Tags on notes (for example "Exam" or "Week 5"), shown as labels in the toolbar

### Subjects
- Subjects inside subjects (for example Math > Calculus)
- New subjects go inside the selected subject
- Put a note in any subject, including parent subjects like "Software Engineering": pick
  the subject in the New note dialog, or move a note later with **Move to subject...**
  (right-click the note, the move button in the toolbar, or click the subject under the title)
- Rename (F2) and move a subject into another subject; its notes and sub-subjects move with it
- A subject cannot be moved inside itself or one of its own sub-subjects
- The subject list shows the notes inside each subject (click the arrow to show or hide
  them); notes with no subject are under "Unfiled". Click a note there to open it
- Right-click a note in the subject list to rename, move or delete it; right-click a
  subject to rename, move or delete it (deleting a subject keeps its notes, which move to
  Unfiled). The Delete key works too

### Search
- Keyword search across all notes, or only inside the selected subject and the subjects in it
- Tag filter that updates while you type and matches part of a tag ("fin" finds "Final Exam")
- Clear search to go back to the normal list

### Pictures of handwritten notes
- Insert Photo puts a picture where the cursor is
- Right-click a picture to resize it (small, medium, large, extra large) or remove it
- The original pictures are shown under the note; click one to view it full size
- PNG and GIF always work; JPG needs Pillow (installed by `requirements.txt`)

### Autosave, offline mode and cloud sync
- Notes save automatically about a second after you stop typing
- Every note is kept on this computer, so notes open and save with no internet
- After each save, a temporary copy is uploaded to the cloud and deleted once the upload
  is confirmed (the autosave design from Assignment 3)
- Turn off the **Online** switch to act like the computer is offline: notes still save and
  the status bar shows how many are waiting to upload
- Turn it back on, or click **Sync now**, and the waiting notes upload
- **View cloud** lists the notes stored in the cloud and when they were uploaded

### Real cloud backup
- By default the cloud is simulated with a local folder (`notevault_data/cloud`), the same
  way the tests use a fake cloud
- In **View cloud**, click **Choose cloud folder...** and pick your OneDrive, Google Drive or
  Dropbox folder. NoteVault saves into a `NoteVault` folder inside it, and your cloud
  service uploads it to the internet, so the notes are really backed up
- Every note and every picture is uploaded to the new folder right away
- If the folder is missing (for example OneDrive was signed out), the notes wait as
  pending copies and upload later, the same as offline mode
- **Use simulated cloud** switches back to the local folder

### AI summaries (Claude API)
- **Summarize** sends the note to Claude (the Haiku model) and shows a short summary
  under the note
- The summary is saved with the note and is included when the note is exported
- Needs an API key in a `.env` file (see "Set up the AI features" below). With no key
  or no internet, NoteVault shows "AI service unavailable" and keeps working

### Handwriting to text
- After you insert a photo, NoteVault asks if it should convert the handwriting to text
- You can also right-click a picture, or use **Convert to text** in the toolbar
- The typed text goes under the picture, and the original photo stays in the note and in
  the pictures shown below it

### Export and share by email
- **Export PDF** and **Export Word** save the note as a `.pdf` or `.docx` file, with bold,
  italic, underline, pictures, tags and the AI summary
- **Email** exports the note and opens a new email in your email app with the file
  attached (Outlook, Thunderbird and other desktop email apps on Windows; Mail on Mac)
- If your email app cannot attach files automatically (for example webmail or the new
  Outlook app), NoteVault opens a new email and the folder with the file, so you can drag
  it in

## What is in here

```
run_app.py                     starts the app
src/notevault/
    models.py                  Note, NoteLine, FormatRange, Subject, Tag, PendingSave
    repositories.py            Database, NoteRepository, SubjectRepository (SQLite)
    note_manager.py            NoteManager (create, autosave, open)
    sync_service.py            SyncService (upload to cloud, retry pending copies)
    search_filter_service.py   SearchFilterService (keyword search, tag filter)
    cloud.py                   interface for the Cloud Storage Service
    errors.py                  NoteVault errors
    app.py                     the NoteVault window (tkinter)
    app_support.py             cloud folder, picture, font, summary and settings storage,
                               sample notes
    ai_service.py              AI summaries and handwriting-to-text (Claude API)
    exporter.py                export to PDF and Word, open the email app
tests/
    unit/                      12 unit tests (4 units, 3 tests each)
    component/                 component tests for 5 components (21 test runs)
    system/                    5 end-to-end scenarios through the real window
    fakes.py                   fake Cloud Storage Service and fake Claude API client
    conftest.py                test setup, temporary SQLite database for every test
docs/                          saved test output, test tables and testing notes
CLAUDE.md                      project background for the AI assistant we used
```

## Install

You need Python 3.10 or newer.

```
git clone https://github.com/Lh2806/notevault.git
cd notevault
python -m venv .venv
.venv\Scripts\activate            (Mac/Linux: source .venv/bin/activate)
python -m pip install -r requirements.txt
```

This installs pytest (for the tests), Pillow (so the app can open JPG pictures),
anthropic and python-dotenv (AI features), fpdf2 (PDF export) and python-docx (Word export).
SQLite and tkinter (the window) come with Python.

### Set up the AI features

1. Copy `.env.example` to a new file named `.env` in the same folder.
2. Put your Anthropic API key after `ANTHROPIC_API_KEY=`.

`.env` is in `.gitignore`, so the key is never uploaded to GitHub. Never put the key in
the code; this repository is public. Without a key, everything else works and the AI
buttons show "AI service unavailable".

## Run the app

```
python run_app.py
```

In VS Code you can also open `run_app.py` and click the Run button.

- If a `.venv` folder exists, `run_app.py` always starts the app with the `.venv` Python
  (where the packages are installed), even if `.venv` was not activated.
- The first time it opens, it adds a few sample subjects and notes.
- Notes, pictures and the simulated cloud are saved in the `notevault_data` folder.
  Delete that folder to start over with the sample notes.

## Run the tests

Run these from the top folder of the repository, with `.venv` activated.

Full suite (38 tests: 12 unit, 21 component, 5 system):

```
python -m pytest -v
```

One level only:

```
python -m pytest tests/unit -v
python -m pytest tests/component -v
python -m pytest tests/system -v
```

On some computers the command is `python3` instead of `python`.

| Level | What is tested | Tests |
|-------|----------------|-------|
| Unit | Line numbering, format ranges, subject nesting, tags and keywords (4 units x 3) | 12 |
| Component | 1 Autosave & sync, 2 Search & filter, 3 AI assistant, 4 Export & share, 5 Subject management (normal, edge and error test for each) | 21 runs (16 test functions; one AI error test runs 6 error cases) |
| System | S1 write/organize/sync/search, S2 photo to text + summary + export + email, S3 offline + AI unavailable + invalid input, S4 backup to a OneDrive-style folder, S5 subject list move/delete + email fallback | 5 |

The latest saved run is `docs/a5_test_output.txt` (38 passed). The test tables with steps,
expected and actual results are in `docs/A5_TEST_TABLES.md`, including the steps that are
checked by hand in the window.

## Notes about the tests

- The tests never use the internet and never cost money. The cloud is replaced by
  `FakeCloudStorage` (or a temporary folder) and the Claude API by `FakeAIClient`, both in
  `tests/fakes.py`. The tests never read `.env`, so the real API key is never used.
- Every test makes a new temporary SQLite database and it is thrown away after the test.
  No real notes or user data are used.
- The system tests open the real NoteVault window, so they need a screen. Without one they
  are skipped and say why.
- The tag filter in the window matches part of a tag name (the tested `filter_by_tag` in
  the core matches whole tag names). The font and picture size of each note are stored on
  this computer only, not in the cloud copy.

## Not built yet

- User accounts and sign-in (the real cloud backup uses the user's own OneDrive, Google
  Drive or Dropbox folder instead of a NoteVault server)
- Handling the same note being changed on two devices at once
