# NoteVault – Assignment 5 Test Tables

Team: LeBraun Hall and Andrew Gibson. Software Engineering, YSU, Fall 2026.

All automated tests were run on December 4, 2026 with `python -m pytest -v`
(Python 3.12.10, pytest 9.2.0, Windows 11). The full output is saved in
`docs/a5_test_output.txt`.

**Result: 38 passed, 0 failed, 0 skipped.**

| Level     | Test functions | Test runs in pytest | Result      |
|-----------|----------------|---------------------|-------------|
| Unit      | 12 (from Assignment 4, unchanged) | 12 | 12 passed |
| Component | 16 (6 from Assignment 4, unchanged + 10 new) | 21 (C3-3 runs 6 error cases) | 21 passed |
| System    | 5 (new)        | 5                   | 5 passed    |
| **Total** | **33**         | **38**              | **38 passed** |

What is real and what is faked in the tests:
- **Real:** all NoteVault classes, the SQLite database (a new temporary one for every test),
  the PDF and Word export, picture storage, and, in the system tests, the real NoteVault
  window (`app.py`).
- **Faked:** the cloud (`FakeCloudStorage`, or a temporary folder for the simulated cloud),
  the Claude API (`FakeAIClient` in `tests/fakes.py`, so no real API calls and no cost),
  and in the system tests the user's clicks on dialogs, file pickers and the email app.
- The tests never read the `.env` file, so the real API key is never used.

---

## Component tests

Each component test checks several parts working together. Every component has a normal,
an edge and an error test.

### Component 1: Autosave and sync (Assignment 4, unchanged)

Parts: NoteManager + NoteRepository (SQLite) + SyncService + PendingSave + fake cloud.
File: `tests/component/test_autosave_sync.py`

| ID | Type | Steps / input | Expected result | Actual result | Pass/Fail |
|----|------|---------------|-----------------|---------------|-----------|
| C1-1 | Normal | Create "Lecture 1", 2 lines, bold on line 1, tag "Week 5"; autosave; reopen | Upload confirmed; cloud has both lines; pending copy deleted; reopened note keeps text, bold and tag | As expected | Pass |
| C1-2 | Error | Cloud offline; create and autosave a note; reopen it; open id "no-such-note" | Autosave returns False; nothing uploaded; 1 pending copy kept; note still opens offline; unknown id raises NoteNotFoundError | As expected | Pass |
| C1-3 | Edge | Offline: save note A twice and note B once; go online; retry pending; retry again | Only 2 pending copies (newest per note); retry uploads 2 with A's newest text; second retry uploads 0 | As expected | Pass |

### Component 2: Search and filter (Assignment 4, unchanged)

Parts: SearchFilterService + NoteRepository + SubjectRepository (SQLite).
File: `tests/component/test_search_filter.py`

| ID | Type | Steps / input | Expected result | Actual result | Pass/Fail |
|----|------|---------------|-----------------|---------------|-----------|
| C2-1 | Normal | Search "diagram", "1789", "chemistry" across all notes | 3 notes in title order; "French Revolution"; empty list | As expected | Pass |
| C2-2 | Edge | Search "diagram" inside Software Engineering, inside Lectures, inside History | Includes the nested subject's notes; only Lectures' note; empty list | As expected | Pass |
| C2-3 | Error | Tag "week 5", unused tag, tag in wrong subject; search "   "; delete a subject and search in it / save a note into it | Correct matches or empty lists; ValueError for empty keyword; SubjectNotFoundError for deleted subject; notes not lost | As expected | Pass |

### Component 3: AI assistant (new)

Parts: AIService + SummaryStore + ImageStore + NoteManager/NoteRepository (SQLite) + fake
cloud + fake Claude API client.
File: `tests/component/test_ai_assistant.py`

| ID | Type | Steps / input | Expected result | Actual result | Pass/Fail |
|----|------|---------------|-----------------|---------------|-----------|
| C3-1 | Normal | Save note "MVC Pattern" (3 lines); summarize; save summary; add a photo to ImageStore; convert to text; add text to the note; autosave | Request uses model `claude-haiku-5-5` and contains the note text; summary saved and read back; photo sent as a JPEG image; returned text added; cloud copy ends with the 2 handwritten lines | As expected | Pass |
| C3-2 | Edge | Blank photo (AI answers "NO TEXT FOUND"); 4000×3000 photo; summarize the same note twice; delete the note | Blank page gives empty text; big photo is shrunk to 1568 px or less before sending; second summary replaces the first; summary deleted with the note | As expected | Pass |
| C3-3a | Error | No API key, summarize | AIUnavailableError "No API key found…"; no summary saved; note text unchanged | As expected | Pass |
| C3-3b | Error | No internet (SDK APIConnectionError) | AIUnavailableError "No internet connection."; note unchanged | As expected | Pass |
| C3-3c | Error | Rate limit (HTTP 429) | AIUnavailableError "Too many requests…"; note unchanged | As expected | Pass |
| C3-3d | Error | Wrong API key (HTTP 401) | AIUnavailableError "…was not accepted."; note unchanged | As expected | Pass |
| C3-3e | Error | Server error (HTTP 500) | AIUnavailableError "…returned an error (500)."; note unchanged | As expected | Pass |
| C3-3f | Error | AI refuses (stop_reason "refusal") | AIUnavailableError "Claude could not help…"; note unchanged | As expected | Pass |
| C3-4 | Error | A "photo" file that is not really a picture; convert to text | AIUnavailableError "…could not be opened."; nothing sent to the AI | As expected | Pass |

In the window, every AIUnavailableError is shown as **"AI service unavailable"** with the
reason (checked in system test S3).

### Component 4: Export and share (new)

Parts: exporter (PDF/Word/email) + NoteRepository (note saved and loaded again) + ImageStore
+ SummaryStore.
File: `tests/component/test_export_share.py`

| ID | Type | Steps / input | Expected result | Actual result | Pass/Fail |
|----|------|---------------|-----------------|---------------|-----------|
| C4-1 | Normal | Note "Circuits" with bold, italic, underline, tag "Exam", a Large (480 px) photo inside line 2 and a summary; export Word and PDF | Word: each word has the right style, 1 picture 5.0 in wide, tags and "AI summary" included. PDF: valid file with the picture; bold, italic and underline styles used; underline line drawn (and not drawn for a note without underline) | As expected | Pass |
| C4-2 | Edge | Note with a title only; note titled `Week 5: "MVC" vs. MVP?` with curly quotes, dash, bullet and text that is bold and italic at once | Both export without errors; empty note gives just the title; file name becomes `Week 5 MVC vs. MVP`; bold+italic run kept | As expected | Pass |
| C4-3 | Error | Picture file deleted from disk; export to a folder that does not exist; note with a blank title; email when no email app can take the file | Export still works, missing picture left out; OSError for the bad folder (window shows a message); ValueError for blank title; email hand-off returns False (window then uses the fallback) | As expected | Pass |

### Component 5: Subject management (new)

Parts: Subject (models) + SubjectRepository + NoteRepository + subject-list helpers
(`all_subjects`, `note_titles`) on SQLite.
File: `tests/component/test_subject_management.py`

| ID | Type | Steps / input | Expected result | Actual result | Pass/Fail |
|----|------|---------------|-----------------|---------------|-----------|
| C5-1 | Normal | Create School › Software Engineering › Week 5; rename Week 5; save a note into the parent subject; move it to Week 5 | Path read back from the database is right after create and rename; note listed under the parent, then only under Week 5 | As expected | Pass |
| C5-2 | Edge | Move "Math" (with sub-subject Calculus and a note) into "Archive"; then to the top level | Calculus path becomes "Archive / Math / Calculus", then "Math / Calculus"; note still in Calculus; School has no sub-subjects left | As expected | Pass |
| C5-3 | Error | Move a subject into itself; move School into its own sub-subject; subject with a blank name; delete a subject that has a sub-subject with a note | ValueError for both moves and nothing changes in the database; ValueError for blank name; subject and sub-subject deleted, note kept as Unfiled | As expected | Pass |

---

## System tests (end-to-end)

Each scenario opens the real NoteVault window on a new temporary data folder (with the
sample notes) and uses it the way a user would. File: `tests/system/test_end_to_end.py`.

| ID | Steps / input | Expected result | Actual result | Pass/Fail |
|----|---------------|-----------------|---------------|-----------|
| S1 – Write, organize, sync, search | 1. With "All notes" selected, New note "Lecture 12 - Testing", subject "Software Engineering". 2. Type 2 lines. 3. Bold "Unit tests", underline "Component". 4. Add tag "Final Exam". 5. Save. 6. Search "component". 7. Tag filter "fin". 8. Close the app and open it again; open the note | Note is in Software Engineering (also in the subject list); cloud has both lines; no pending copies; status "All notes synced to cloud"; search finds it; "fin" finds only it; after restart text, bold, underline and tag are still there | As expected | Pass |
| S2 – Photo to text, summary, export, email | 1. New note "Physics - Week 3" (Unfiled), type "Newton's laws", italic "Newton's". 2. Insert photo, answer Yes to "Convert to text?". 3. Summarize. 4. Export Word and PDF. 5. Email as Word | Photo sent to the AI; handwriting text appears under the photo; photo stays in the note and in the pictures strip; summary shown and saved; Word file has the text, picture, italic and summary; PDF is valid; email app gets `Physics - Week 3.docx` with subject "NoteVault note: Physics - Week 3" | As expected | Pass |
| S3 – Failure: offline + AI unavailable + invalid input | 1. Open "MVC Pattern". 2. Turn the Online switch off. 3. Type "Written offline", save. 4. Summarize. 5. Search with an empty box; New note with a blank title; add a blank tag. 6. Turn Online back on. 7. Summarize while the AI cannot be reached | Note saved on the computer, 1 pending copy, cloud not changed, status says Offline; "AI service unavailable" warning, no AI request, no summary, no crash; invalid inputs give a message or are ignored and nothing is saved; going online uploads the waiting copy; AI failure online shows "AI service unavailable" with "No internet connection" and the note is unchanged | As expected | Pass |
| S4 – Real cloud backup folder | 1. Insert a photo into "Welcome to NoteVault". 2. View cloud → Choose cloud folder → a temporary "OneDrive" folder. 3. Close and reopen the app. 4. Make the OneDrive folder disappear, edit and save the note. 5. Bring the folder back, click Sync now. 6. Switch back to the simulated cloud | Backup goes to `OneDrive\NoteVault`: one file per note and the picture in `pictures`; choice remembered after restart; while missing, the edit is saved locally and waits (no crash); Sync now uploads 1 note; switching back clears the setting | As expected | Pass |
| S5 – Subject list: move, delete, email fallback | 1. Check the subject list shows "MVC Pattern" under Week 5. 2. Move "Derivatives" into "Software Engineering". 3. Right-click "MVC Pattern" in the subject list → Delete note → Yes. 4. Right-click "Software Engineering" → Delete subject → Yes. 5. Email "Derivatives" as PDF when the email app cannot attach files | Notes appear under their subjects; moved note appears under Software Engineering; note menu is Rename / Move / Delete and the note is gone; subject and its sub-subject are gone, "Derivatives" is kept under Unfiled; a mailto: email opens, the PDF's folder is shown and the user is told to drag the file in | As expected | Pass |

### Steps that must be checked by hand in the GUI

These need a person, a real account or a real outside service, so they are not automated.
The team checked them by hand in the app before the in-class demo. Since then the app has
not changed in a way that affects them: Assignment 5 only added tests, plus two optional
settings used by the tests (a fake AI client can be passed to `AIService`, and
`export_pdf` can skip compression). Neither is used when the app runs normally.

| ID | Steps | Expected result | Actual result | Pass/Fail |
|----|-------|-----------------|---------------|-----------|
| M1 | With a real key in `.env`, open a note and click **Summarize** | A short summary from Claude appears under the note | Summary appeared under the note (checked by the team before the demo) | Pass |
| M2 | Insert a real photo of handwritten notes; answer Yes to "Convert to text?" | The handwriting appears as typed text under the photo | Typed text appeared under the photo; photo stayed in the note (checked before the demo) | Pass |
| M3 | Click **Email** with an email app installed | A new email opens with the note attached (or, for apps that cannot attach, a new email and the file's folder) | Worked as expected (checked before the demo) | Pass |
| M4 | Choose the real OneDrive folder in View cloud, then check onedrive.com | `NoteVault` folder with the notes and pictures appears online | NoteVault folder appeared in OneDrive (checked before the demo) | Pass |
| M5 | Open the exported PDF and Word files | Layout looks right: title, styles, picture size, summary | Looked right (checked before the demo) | Pass |
| M6 | Use the mouse: right-click menus, resize a picture, Online switch, arrows in the subject list | Menus and controls respond and look right | Worked as expected (checked before the demo) | Pass |

---

## Are the new tests meaningful?

We broke the code on purpose in 6 places, one at a time, and ran all the tests each time.
Every broken version made at least one test fail:

| Change made on purpose | Caught by |
|------------------------|-----------|
| AI ignores the offline switch | S3 |
| PDF export drops underline | C4-1 |
| Word export drops underline | C4-1 |
| Converted handwriting text is never inserted | S2 |
| A missing cloud folder crashes instead of waiting | S4 |
| "NO TEXT FOUND" is shown as if it were the text | C3-2 |

The PDF underline change was missed at first, because the PDF test only checked that a
valid PDF with a picture was made. We made the test stronger (it now checks the styles used
and the underline line inside the PDF) and then it caught the change.

## Problem found while testing

When all the tests ran together, 1 or 2 system tests were sometimes skipped with
"Can't find a usable tk.tcl". Tcl/Tk on Windows sometimes fails to read one of its own
files when many windows are opened in one run. The test setup now points Tcl/Tk at its
library folder and tries again (up to 5 times). After this, four full runs in a row had
38 passed and nothing skipped.

## Limitations

- The AI is faked in the automated tests, so they show that NoteVault sends the right
  request and handles every kind of answer and failure, not how good Claude's summaries
  or handwriting reading are (that is M1 and M2).
- The email app and the real OneDrive upload are outside NoteVault and are checked by hand
  (M3, M4).
- The system tests need a screen because they open the real window. On a computer without
  a screen they are skipped and say why.
