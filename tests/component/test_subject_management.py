"""Component 5: subject management.

Parts working together: Subject (models) + SubjectRepository + NoteRepository +
the subject-list helpers in app_support (all_subjects, note_titles) on a temporary
SQLite database. This is what the subject list in the window is built from.
"""

import pytest

from notevault.app_support import all_subjects, note_titles
from notevault.models import Note, Subject


def reload_path(subject_repo, subject):
    return subject_repo.get(subject.subject_id).path()


def notes_in(subject_id, database):
    return [title for _id, title, sid in note_titles(database) if sid == subject_id]


def test_create_inside_rename_and_file_notes(subject_repo, note_repo, database):
    # normal scenario
    school = Subject("School")
    software = Subject("Software Engineering", parent=school)       # created inside
    week5 = Subject("Week 5", parent=software)
    for subject in (school, software, week5):
        subject_repo.save(subject)
    assert reload_path(subject_repo, week5) == "School / Software Engineering / Week 5"

    week5.name = "Week 5 - Architecture"                             # rename
    subject_repo.save(week5)
    assert reload_path(subject_repo, week5) == "School / Software Engineering / Week 5 - Architecture"

    # a note can go straight into a parent subject, and be moved to another subject later
    note = Note("Lecture 12", subject_id=software.subject_id)
    note_repo.save(note)
    assert notes_in(software.subject_id, database) == ["Lecture 12"]
    note.subject_id = week5.subject_id
    note_repo.save(note)
    assert notes_in(software.subject_id, database) == []
    assert notes_in(week5.subject_id, database) == ["Lecture 12"]
    assert sorted(name for _id, name, _p in all_subjects(database)) == [
        "School", "Software Engineering", "Week 5 - Architecture"]


def test_moving_a_subject_takes_sub_subjects_and_notes_along(subject_repo, note_repo, database):
    # edge scenario: move a subject that has its own sub-subjects and notes
    school = Subject("School")
    math = Subject("Math", parent=school)
    calc = Subject("Calculus", parent=math)
    archive = Subject("Archive")
    for subject in (school, math, calc, archive):
        subject_repo.save(subject)
    note_repo.save(Note("Derivatives", subject_id=calc.subject_id))

    math.move_to(archive)
    subject_repo.save(math)
    assert reload_path(subject_repo, calc) == "Archive / Math / Calculus"
    assert set(subject_repo.descendant_ids(archive.subject_id)) == {math.subject_id, calc.subject_id}
    assert subject_repo.descendant_ids(school.subject_id) == []
    assert notes_in(calc.subject_id, database) == ["Derivatives"]    # note came along

    # moving to the top level (no parent)
    math.move_to(None)
    subject_repo.save(math)
    assert reload_path(subject_repo, calc) == "Math / Calculus"


def test_blocked_moves_bad_names_and_deleting_keeps_notes(subject_repo, note_repo, database):
    # error scenarios
    school = Subject("School")
    software = Subject("Software Engineering", parent=school)
    week5 = Subject("Week 5", parent=software)
    for subject in (school, software, week5):
        subject_repo.save(subject)

    with pytest.raises(ValueError):
        software.move_to(software)                                   # into itself
    with pytest.raises(ValueError):
        school.move_to(week5)                                        # into its own sub-subject
    assert reload_path(subject_repo, week5) == "School / Software Engineering / Week 5"  # unchanged

    with pytest.raises(ValueError):
        Subject("   ")                                               # empty name

    # deleting a subject removes its sub-subjects but keeps the notes (they become unfiled)
    note_repo.save(Note("UML", subject_id=week5.subject_id))
    subject_repo.delete(software.subject_id)
    assert subject_repo.get(software.subject_id) is None
    assert subject_repo.get(week5.subject_id) is None
    assert notes_in(None, database) == ["UML"]
