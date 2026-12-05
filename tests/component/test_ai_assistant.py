"""Component 3: AI assistant (summary + handwriting to text).

Parts working together: AIService + SummaryStore + ImageStore + NoteManager /
NoteRepository (temporary SQLite database) + a fake Cloud Storage Service + a fake
Claude API client (tests/fakes.py), so no real API call is made and nothing costs money.
"""

import base64
import io
import json

import anthropic
import pytest
from PIL import Image

from fakes import FakeAIClient, api_status_error, no_internet_error
from notevault.ai_service import MODEL, AIService, AIUnavailableError
from notevault.app_support import delete_note


def test_summary_is_saved_and_handwriting_text_is_added_to_the_note(
        note_manager, summary_store, image_store, make_picture, cloud):
    # normal scenario
    fake = FakeAIClient(summary_reply="- MVC splits data, view and input",
                        handwriting_reply="Model = data\nView = screen")
    ai = AIService(client=fake)
    note = note_manager.create_note("MVC Pattern")
    note.set_text("Model - the data\nView - what the user sees\nController - input")
    note_manager.autosave(note)

    # summary: the note text goes to the cheap Haiku model, the answer is saved with the note
    summary = ai.summarize(note.title, note.text)
    summary_store.set(note.note_id, summary)
    request = fake.requests[0]
    assert request["model"] == MODEL == "claude-haiku-5-5"
    assert "Controller - input" in request["messages"][0]["content"]
    assert summary_store.get(note.note_id)[0] == "- MVC splits data, view and input"

    # handwriting: the stored photo is sent as a picture and the text is added to the note
    image_id, file_name = image_store.add_file(make_picture("board.png"))
    text = ai.handwriting_to_text(image_store.path_for(file_name))
    picture_block = fake.requests[1]["messages"][0]["content"][0]
    assert picture_block["type"] == "image"
    assert picture_block["source"]["media_type"] == "image/jpeg"
    assert text == "Model = data\nView = screen"

    note.set_text(note.text + "\n" + text)
    assert note_manager.autosave(note) is True
    assert json.loads(cloud.uploads[note.note_id])["lines"][-2:] == ["Model = data", "View = screen"]


def test_blank_page_large_photo_new_summary_and_deleted_note(
        note_manager, summary_store, image_store, make_picture, database):
    # edge scenarios
    fake = FakeAIClient(handwriting_reply="NO TEXT FOUND")
    ai = AIService(client=fake)

    # a picture with no handwriting gives empty text, not the words "NO TEXT FOUND"
    _id, blank = image_store.add_file(make_picture("blank.png", text=""))
    assert ai.handwriting_to_text(image_store.path_for(blank)) == ""

    # a large phone photo is made smaller before it is sent (API size limit)
    _id, big = image_store.add_file(make_picture("big.jpg", size=(4000, 3000)))
    ai.handwriting_to_text(image_store.path_for(big))
    sent = fake.requests[-1]["messages"][0]["content"][0]["source"]["data"]
    width, height = Image.open(io.BytesIO(base64.b64decode(sent))).size
    assert max(width, height) <= 1568

    # summarizing again replaces the old summary (one per note) ...
    note = note_manager.create_note("Week 6")
    note.set_text("Testing")
    note_manager.autosave(note)
    summary_store.set(note.note_id, "first summary")
    summary_store.set(note.note_id, ai.summarize(note.title, note.text))
    assert summary_store.get(note.note_id)[0] == fake.summary_reply

    # ... and the summary is deleted together with its note
    delete_note(database, note.note_id)
    assert summary_store.get(note.note_id) is None


@pytest.mark.parametrize("problem, message", [
    ("no key", "No API key found"),
    (no_internet_error(), "No internet connection"),
    (api_status_error(anthropic.RateLimitError, 429), "Too many requests"),
    (api_status_error(anthropic.AuthenticationError, 401), "was not accepted"),
    (api_status_error(anthropic.InternalServerError, 500), r"returned an error \(500\)"),
    ("refusal", "could not help"),
], ids=["no_key", "no_internet", "rate_limit", "bad_key", "server_error", "refusal"])
def test_ai_service_unavailable_keeps_the_note_unchanged(
        note_manager, note_repo, summary_store, problem, message):
    # error scenarios: every failure becomes AIUnavailableError (shown as
    # "AI service unavailable" in the window) and nothing in the note changes
    note = note_manager.create_note("Chapter 7")
    note.set_text("Design patterns")
    note_manager.autosave(note)

    if problem == "no key":
        ai = AIService()                                 # real client, but no key in .env
    elif problem == "refusal":
        ai = AIService(client=FakeAIClient(stop_reason="refusal"))
    else:
        ai = AIService(client=FakeAIClient(error=problem))

    with pytest.raises(AIUnavailableError, match=message):
        ai.summarize(note.title, note.text)

    assert summary_store.get(note.note_id) is None       # no half-saved summary
    assert note_repo.get(note.note_id).text == "Design patterns"


def test_unreadable_picture_is_reported_not_sent(image_store, tmp_path):
    # error scenario: a broken picture file never reaches the API
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"this is not a picture")
    fake = FakeAIClient()
    _id, file_name = image_store.add_file(str(broken))

    with pytest.raises(AIUnavailableError, match="could not be opened"):
        AIService(client=fake).handwriting_to_text(image_store.path_for(file_name))
    assert fake.requests == []
