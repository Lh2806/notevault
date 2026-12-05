"""AI features for NoteVault: note summaries and handwriting-to-text, using the Claude API.

The API key is read from a .env file in the top folder of the project:

    ANTHROPIC_API_KEY=...

.env is listed in .gitignore, so the key never goes to GitHub. The key is never
printed or shown in the window.

If there is no key, no internet, or the anthropic package is missing, every call
raises AIUnavailableError, and the window shows "AI service unavailable" instead
of crashing (the alt / offline path from the Assignment 3 sequence diagrams).
"""

import base64
import io
import os

try:
    import anthropic
except ImportError:  # the app still runs without it; AI buttons say "unavailable"
    anthropic = None

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

try:
    from PIL import Image, ImageOps
except ImportError:
    Image = ImageOps = None

MODEL = "claude-haiku-5-5"        # the cheap Haiku model, as the team decided
MAX_IMAGE_SIDE = 1568             # bigger photos are shrunk before sending
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # the API limit for one picture

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SUMMARY_PROMPT = (
    "You summarize a student's class notes. Write a short summary of the note below: "
    "at most 5 short bullet points, each starting with \"- \". Keep the student's key "
    "terms, formulas and exam tips. Plain text only, no headings and no bold. "
    "Reply with the summary only."
)

HANDWRITING_PROMPT = (
    "This is a photo of a student's handwritten class notes. Write out the handwritten "
    "text exactly as it appears, keeping the line breaks. Do not add, explain or correct "
    "anything. Write [?] for a word you cannot read. If there is a drawing or diagram, "
    "write [diagram] in its place. If there is no handwriting in the photo, reply with "
    "exactly: NO TEXT FOUND. Reply with the text only."
)


class AIUnavailableError(Exception):
    """The AI service cannot be used right now (no key, no internet, or an API error).

    The message is written for the user and never contains the API key.
    """


def _load_key():
    if load_dotenv is not None:
        load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


class AIService:
    """Talks to the Claude API. One object is made when the app starts.

    client: leave out to use the real Claude API. The tests pass a fake client with the
    same messages.create(...) method, so they never call the real API or cost money.
    """

    def __init__(self, client=None):
        self._client = client

    def _get_client(self):
        if self._client is not None:
            return self._client
        if anthropic is None:
            raise AIUnavailableError("The anthropic package is not installed "
                                     "(run: python -m pip install -r requirements.txt).")
        if self._client is None:
            key = _load_key()
            if not key:
                raise AIUnavailableError("No API key found. Add ANTHROPIC_API_KEY to the "
                                         ".env file in the NoteVault folder.")
            self._client = anthropic.Anthropic(api_key=key, timeout=60.0, max_retries=1)
        return self._client

    def _ask(self, content, max_tokens, effort):
        """Send one request and return Claude's text answer."""
        client = self._get_client()
        try:
            response = client.messages.create(
                model=MODEL,
                max_tokens=max_tokens,
                output_config={"effort": effort},
                messages=[{"role": "user", "content": content}],
            )
        except anthropic.AuthenticationError:
            self._client = None  # read the .env file again next time
            raise AIUnavailableError("The API key in the .env file was not accepted.")
        except anthropic.PermissionDeniedError:
            raise AIUnavailableError("The API key is not allowed to use this model.")
        except anthropic.RateLimitError:
            raise AIUnavailableError("Too many requests right now. Try again in a minute.")
        except anthropic.APIConnectionError:
            raise AIUnavailableError("No internet connection.")
        except anthropic.APIStatusError as e:
            raise AIUnavailableError(f"The AI service returned an error ({e.status_code}).")

        if response.stop_reason == "refusal":
            raise AIUnavailableError("Claude could not help with this note.")
        text = "".join(block.text for block in response.content if block.type == "text").strip()
        if not text:
            raise AIUnavailableError("The AI service sent back an empty answer.")
        return text

    def summarize(self, title, text):
        """A short summary of a note (a few bullet points)."""
        note = f"Title: {title}\n\n{text}"
        return self._ask(f"{SUMMARY_PROMPT}\n\n<note>\n{note}\n</note>",
                         max_tokens=4000, effort="low")

    def handwriting_to_text(self, image_path):
        """The text written in a photo of handwritten notes ("" if there is none)."""
        media_type, data = _image_for_api(image_path)
        content = [
            {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}},
            {"type": "text", "text": HANDWRITING_PROMPT},
        ]
        text = self._ask(content, max_tokens=8000, effort="medium")
        return "" if text.strip().upper() == "NO TEXT FOUND" else text


def _image_for_api(path):
    """(media_type, base64 data) for a picture, shrunk and turned upright if Pillow is installed."""
    if Image is not None:
        try:
            img = ImageOps.exif_transpose(Image.open(path))  # phone photos stand upright
            img = img.convert("RGB")
            img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=90)
            return "image/jpeg", base64.standard_b64encode(buffer.getvalue()).decode("ascii")
        except OSError:
            raise AIUnavailableError("This picture could not be opened.")

    ext = os.path.splitext(path)[1].lower()
    media_type = {".png": "image/png", ".gif": "image/gif",
                  ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(ext)
    if media_type is None:
        raise AIUnavailableError("Only PNG, GIF and JPG pictures can be converted.")
    with open(path, "rb") as f:
        raw = f.read()
    if len(raw) > MAX_IMAGE_BYTES:
        raise AIUnavailableError("This picture is too large. Install Pillow so NoteVault "
                                 "can shrink it (pip install pillow).")
    return media_type, base64.standard_b64encode(raw).decode("ascii")
