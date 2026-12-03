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
- Rename (F2) and move a subject into another subject; its notes and sub-subjects move with it
- A subject cannot be moved inside itself or one of its own sub-subjects
- Right-click a subject or note for a quick menu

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
- For this class project the cloud is simulated with a local folder
  (`notevault_data/cloud`), the same way the tests use a fake cloud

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
    app_support.py             simulated cloud, picture and font storage, sample notes
tests/
    unit/                      12 unit tests (4 units, 3 tests each)
    component/                 6 component tests (2 components, 3 tests each)
    fakes.py                   fake Cloud Storage Service (no live API)
    conftest.py                test setup, temporary SQLite database for every test
docs/                          saved test output and testing notes
CLAUDE.md                      project background for the AI assistant we used
```

## Install

You need Python 3.10 or newer.

```
git clone https://github.com/Lh2806/notevault.git
cd notevault
python -m pip install -r requirements.txt
```

This installs pytest (for the tests) and Pillow (so the app can open JPG pictures).
SQLite and tkinter (the window) come with Python.

## Run the app

```
python run_app.py
```

In VS Code you can also open `run_app.py` and click the Run button.

- The first time it opens, it adds a few sample subjects and notes.
- Notes, pictures and the simulated cloud are saved in the `notevault_data` folder.
  Delete that folder to start over with the sample notes.

## Run the tests

Run these from the top folder of the repository.

Full suite (all 18 tests):

```
python -m pytest -v
```

Unit tests only:

```
python -m pytest tests/unit -v
```

Component tests only:

```
python -m pytest tests/component -v
```

On some computers the command is `python3` instead of `python`.

## Notes about the tests

- The tests never use the internet. The cloud service is replaced by `FakeCloudStorage`
  in `tests/fakes.py`.
- Every test makes a new temporary SQLite database and it is thrown away after the test.
  No real notes or user data are used.
- The tests cover the core classes. The window adds a few things of its own that are not
  part of the 18 tests: the tag filter in the window matches part of a tag name (the tested
  `filter_by_tag` matches whole tag names), and the font and picture size of each note are
  stored on this computer only, not in the cloud copy.

## Not built yet

These are in our Assignment 3 design but are not in the app yet:

- AI summaries of notes
- Converting handwriting to editable text
- Export to PDF and Microsoft Office, and sharing by email
- A real cloud service with sign-in
