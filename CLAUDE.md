# CLAUDE.md — NoteVault project context

This file gives an AI assistant (Claude Code) the full background of this project so it
can help without the history being explained again. Read it before making changes.

## Who and what

- **Project:** NoteVault, a stand-alone desktop note-taking app.
- **Class:** Software Engineering, Youngstown State University (YSU), Fall 2026.
- **Team:** LeBraun Hall and Andrew Gibson.
- **GitHub:** https://github.com/Lh2806/notevault (public).
- **Language/tools:** Python 3.10+, SQLite (built in), tkinter (built in) for the window,
  pytest for tests, Pillow for JPG photos.
- The class allows and encourages AI use. **Claude must be listed in the references** of
  every NoteVault deliverable (report, slides).

## The product idea

Students' class notes get scattered, lost, or stuck on one device. NoteVault keeps notes
organized in nested subjects, with formatting, tags, search, pictures of handwritten
notes, and automatic saving to the computer and the cloud.

Headline non-functional requirements (used throughout the presentations):
1. **Offline operation** — notes always open and save without internet.
2. **Reliability** — autosave; nothing is lost if the upload fails.
3. **Portability and storage** — notes go to the cloud so they are not tied to one device
   and do not fill up the computer.

Key design decisions the team made:
- **Autosave goes to the cloud.** The current version of each note is always kept on the
  computer (so it opens offline). A temporary autosave copy (PendingSave) is kept until the
  cloud confirms the upload, then only that temporary copy is deleted. If offline, the copy
  waits and is retried later.
- **Handwritten notes:** pictures of handwritten pages can be placed anywhere in a note
  (like Word), and the original photo is also shown below the notes.
- **Formatting:** bold, italic and underline.
- Notes are made of numbered lines; subjects can be nested; tags are case-insensitive.

## Assignment history

1. **Topic presentation (Oct 2026)** — PowerPoint deck introducing NoteVault. Colors:
   **red, black, white, grey**. Later restyled to a business-plan template layout (angled
   shapes, image panels, circle icons) with the same words, mockups and colors.
2. **Assignment #3 — System and Program Design (Ch. 5 and 6)** — Word report: cover page,
   system overview, architecture with diagram, architectural pattern, UML (use case, class,
   sequence), conclusion, references. Partner drafted the use case and sequence diagrams;
   diagram style follows the class slides (Ch5 system modeling, Ch6 architecture).
3. **Assignment #4 — Unit and Component Testing** — one PDF with report, README section and
   GitHub link. Exactly **18 tests: 12 unit (4 units x 3) and 6 component (2 components x 3)**.
   All 18 pass. Two bugs were found and fixed during testing (see `docs/TESTING_NOTES.md`).
   14 deliberate code breaks were each caught by at least one test.
4. **Final Project Presentation (current)** — see below.

## NEXT TASK: add the remaining features (decided Dec 2, 2026)

The team decided to build the features that are still missing, before the in-class demo.
Build them in the app; do NOT change the 18 existing tests or the core classes' behavior.

1. **AI summary** — a "Summarize" button sends the note text to the Claude API (use a cheap
   Haiku model) and shows a short summary, saved with the note.
2. **Handwriting to text** — after a photo is inserted, offer "Convert to text": send the
   image to the Claude API (image input), insert the returned text, and keep the original
   photo shown below the note (as in the Assignment 3 design).
3. **Export** — save a note as PDF and as Word (.docx), keeping bold/italic/underline and
   pictures.
4. **Share by email** — export the note and open it in the user's email app ready to send.
5. **Real cloud backup** — let the user choose a folder for the cloud (for example their
   OneDrive folder), so LocalFolderCloud really backs up to a cloud service.

Rules:
- The Anthropic API key is loaded from a `.env` file with python-dotenv
  (`ANTHROPIC_API_KEY=...`). `.env` is in `.gitignore`. Never put the key in code, never
  print it, and never ask the user to paste it into the chat. The repo is PUBLIC.
- If there is no key or no internet, show "AI service unavailable" instead of crashing
  (matches the alt/offline paths in the Assignment 3 sequence diagrams).
- Add new packages to `requirements.txt` (anthropic, python-dotenv, and the PDF/Word libraries).
- When done, update the README (move these from "Not built yet" into Features) and update
  the "What works" section of this file.

## Final presentation

Status: a 15-slide PowerPoint was built on Nov 30, 2026 (due that night). Still to do: update the feature
slides after the new features are built, write the demo script with a backup plan, and
prepare likely Q&A answers.

Instructions from the professor (the only guidelines given):
- Submit **PowerPoint slides, no more than 15 slides**, by **Nov 30, 2026, 11:59 PM ET**.
- Present the **problem, solution, major designs, working features, testing results, and
  key outcomes**. Use visuals.
- Be prepared to **demonstrate the project and answer questions**. **Most of the class
  time is the demo.**

Planned 15-slide outline:
1. Title  2. The Problem  3. Our Solution  4. Key Requirements (offline, reliability,
portability/storage)  5. System Architecture  6. Architectural Pattern  7. UML: Use Case +
Class  8. UML: Sequence (autosave to cloud)  9. Working Features: notes and formatting
10. Working Features: handwritten photos and autosave/sync  11. Testing Approach
12. Testing Results  13. Key Outcomes and Lessons Learned  14. Live Demo  15. Future Work,
References (include Claude) and Questions.

Still to do: run the app and take screenshots, build the PowerPoint (.pptx) in the
red/black/white/grey style, write a step-by-step demo script with a backup plan, and
prepare likely Q&A answers.

## Code layout

```
run_app.py                       starts the desktop app
src/notevault/
    models.py                    Note, NoteLine, FormatRange, Subject, Tag, PendingSave
    repositories.py              Database, NoteRepository, SubjectRepository (SQLite)
    note_manager.py              NoteManager (create, autosave, open)
    sync_service.py              SyncService (upload, retry pending copies)
    search_filter_service.py     SearchFilterService (keyword search, tag filter)
    cloud.py                     CloudStorageClient interface
    errors.py                    NoteVault errors
    app.py                       tkinter window (added Nov 30 for the demo)
    app_support.py               LocalFolderCloud (simulated cloud), ImageStore (photos),
                                 editor <-> note conversion, sample notes
tests/unit, tests/component      the 18 tests (do NOT add or remove tests; keep it at 18)
tests/fakes.py                   FakeCloudStorage used by the tests
docs/                            saved test runs and TESTING_NOTES.md
notevault_data/                  created by the app: database, images, simulated cloud
```

## How to run

```
python -m venv .venv
.venv\Scripts\activate            (Mac: source .venv/bin/activate)
python -m pip install -r requirements.txt
python run_app.py                 the app
python -m pytest -v               the 18 tests
```

Delete `notevault_data/` to reset the app to the sample notes.

## What works and what does not (be honest about this in the presentation)

Working in the app: nested subjects (create inside the selected subject, move, rename),
create/rename/delete notes, bold/italic/underline, a font name and size per note, numbered
lines, autosave, offline mode with pending uploads and retry, View Cloud window, inserting
handwritten-note photos inline (right-click to resize: small/medium/large/extra large) plus
originals shown below, tags, keyword search and tag filter (also within a subject). The
window has a Windows 11 style (rounded controls, toggle switch, black title bar).

Tag filter note: the window matches part of a tag ("fin" finds "Final Exam") with its own
code in `app.py`. The tested `SearchFilterService.filter_by_tag` still matches whole tag
names only (that is what the 18 tests check). Per-note fonts and picture sizes are stored
by `app_support.py` (NoteFontStore, ImageStore) on this computer, not in the cloud copy.

Not real / not built yet:
- The **cloud is simulated** by a local folder (`notevault_data/cloud`), like the fake cloud
  in the tests. No real cloud service is connected.
- Not built: handwriting-to-text conversion, AI summaries, export, email, user accounts,
  moving notes between subjects, deleting subjects from the window, different fonts
  inside one note.
- Known limits (from testing): set_text drops old formatting on rewritten lines; search
  does not match a phrase split across two lines; no conflict handling for two devices.

The app window was written on Nov 30 2026 without being run on a screen first, so the first
run on a real computer may show small errors; fix them in `app.py` without changing the
core classes or the tests.

## Style preferences for deliverables

- Reports should look **student-made**: plain cover page, black bold headings, no colored
  lines, simple wording.
- Slides use the NoteVault colors **red, black, white, grey**.
- Do not reorder references the team has already set.
- Keep explanations simple and clear; the team wants a good grade, so correctness of
  diagrams and content matters more than keeping earlier drafts unchanged.
