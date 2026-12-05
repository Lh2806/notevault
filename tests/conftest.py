"""Shared test setup. Every test gets its own temporary SQLite database."""

import pytest

from fakes import FakeCloudStorage
from notevault.note_manager import NoteManager
from notevault.repositories import Database, NoteRepository, SubjectRepository
from notevault.search_filter_service import SearchFilterService
from notevault.sync_service import SyncService


@pytest.fixture
def database(tmp_path):
    db = Database(tmp_path / "notevault_test.db")
    yield db
    db.close()


@pytest.fixture
def note_repo(database):
    return NoteRepository(database)


@pytest.fixture
def subject_repo(database):
    return SubjectRepository(database)


@pytest.fixture
def cloud():
    return FakeCloudStorage()


@pytest.fixture
def sync_service(note_repo, cloud):
    return SyncService(note_repo, cloud)


@pytest.fixture
def note_manager(note_repo, sync_service):
    return NoteManager(note_repo, sync_service)


@pytest.fixture
def search_service(note_repo, subject_repo):
    return SearchFilterService(note_repo, subject_repo)


# ---- added for Assignment 5 (the fixtures above are unchanged)

@pytest.fixture(autouse=True)
def never_use_the_real_ai(monkeypatch):
    """No test may call the real Claude API: the .env file is never read and the
    key is removed for the test, so only the fake AI client can answer."""
    from notevault import ai_service
    monkeypatch.setattr(ai_service, "load_dotenv", None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.fixture
def image_store(database, tmp_path):
    from notevault.app_support import ImageStore
    return ImageStore(database, tmp_path / "images")


@pytest.fixture
def summary_store(database):
    from notevault.app_support import SummaryStore
    return SummaryStore(database)


@pytest.fixture
def make_picture(tmp_path):
    """Make a made-up photo file (no real student notes are used)."""
    from PIL import Image, ImageDraw

    def make(name="page.png", size=(800, 500), text="hello"):
        img = Image.new("RGB", size, "white")
        ImageDraw.Draw(img).text((20, 20), text, fill="black")
        path = tmp_path / name
        img.save(path)
        return str(path)

    return make
