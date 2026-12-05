"""Fake external services for the tests. Nothing here touches the internet."""

from types import SimpleNamespace

import anthropic
import httpx2

from notevault.cloud import CloudStorageClient
from notevault.errors import CloudUnavailableError


class FakeCloudStorage(CloudStorageClient):
    """Stands in for the Cloud Storage Service.

    Set online = False to act like the computer has no connection.
    Everything that was "uploaded" is kept in the uploads dictionary.
    """

    def __init__(self):
        self.online = True
        self.uploads = {}
        self.upload_calls = 0

    def upload(self, note_id, content):
        self.upload_calls += 1
        if not self.online:
            raise CloudUnavailableError("fake cloud is offline")
        self.uploads[note_id] = content


class FakeAIClient:
    """Stands in for the Claude API client (anthropic.Anthropic) in the AI tests.

    It has the same client.messages.create(...) method, records every request in
    self.requests, and answers without using the internet, so the tests cost nothing.
    A request with a picture gets handwriting_reply; any other request gets summary_reply.
    Set error to an exception to act like the API failed.
    """

    def __init__(self, summary_reply="- Summary point one\n- Summary point two",
                 handwriting_reply="Handwritten line one\nHandwritten line two",
                 error=None, stop_reason="end_turn"):
        self.summary_reply = summary_reply
        self.handwriting_reply = handwriting_reply
        self.error = error
        self.stop_reason = stop_reason
        self.requests = []
        self.messages = self          # so client.messages.create(...) works

    def create(self, **request):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        content = request["messages"][0]["content"]
        has_picture = isinstance(content, list) and any(b.get("type") == "image" for b in content)
        reply = self.handwriting_reply if has_picture else self.summary_reply
        # like the real API: a (hidden) thinking block first, then the text answer
        return SimpleNamespace(stop_reason=self.stop_reason, content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=reply),
        ])


_FAKE_REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def no_internet_error():
    """The error the real SDK raises when there is no internet connection."""
    return anthropic.APIConnectionError(request=_FAKE_REQUEST)


def api_status_error(error_class, status_code):
    """An error the real SDK raises for an HTTP error, e.g. RateLimitError and 429."""
    response = httpx2.Response(status_code, request=_FAKE_REQUEST)
    return error_class(f"fake {status_code}", response=response, body=None)
