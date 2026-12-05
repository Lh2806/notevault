"""Setup for the system (end-to-end) tests.

Each test opens the real NoteVault window (app.py) on a temporary data folder and uses
the real services behind it (NoteManager, SyncService, SearchFilterService, repositories,
exporter, AIService). Only the outside world is replaced:
- the cloud is LocalFolderCloud writing to a temporary folder (the simulated cloud)
- the Claude API is FakeAIClient (no real API calls, no cost)
- dialogs, message boxes, file pickers and the email app are answered by GuiDriver,
  the way a user would click them
"""

import os
import sys
import time
import tkinter as tk
from tkinter import ttk

import pytest

# On Windows, Tcl/Tk inside a virtual environment sometimes cannot find its own library
# files when several windows are opened one after another ("Can't find a usable
# init.tcl"). Pointing it at the folders of the Python that made the venv fixes that.
for _name, _folder in (("TCL_LIBRARY", "tcl8.6"), ("TK_LIBRARY", "tk8.6")):
    _path = os.path.join(sys.base_prefix, "tcl", _folder)
    if os.path.isdir(_path):
        os.environ.setdefault(_name, _path)

from fakes import FakeAIClient
from notevault import app as A
from notevault.ai_service import AIService


class GuiDriver:
    def __init__(self, monkeypatch, tmp_path):
        self.tmp_path = tmp_path
        self.messages = []          # (kind, title, text) of every message box shown
        self.questions = []         # yes/no questions that were asked
        self.yes_no = []            # answers to give to yes/no questions, in order
        self.dialog_answers = []    # answers to give to NoteVault's own dialogs, in order
        self.files = []             # answers to give to file / folder pickers, in order
        self.menus = []             # right-click menus that were shown (item labels)
        self.menu_choice = None     # which right-click menu item to click
        self.opened_links = []      # mailto: links opened
        self.shown_files = []       # files shown in their folder
        self.apps = []

        record = lambda kind: (lambda title, text="", **kw: self.messages.append((kind, title, text)))
        monkeypatch.setattr(A.messagebox, "showinfo", record("info"))
        monkeypatch.setattr(A.messagebox, "showwarning", record("warning"))
        monkeypatch.setattr(A.messagebox, "showerror", record("error"))
        monkeypatch.setattr(A.messagebox, "askyesno", self._ask_yes_no)
        for name in ("askopenfilename", "asksaveasfilename", "askdirectory"):
            monkeypatch.setattr(A.filedialog, name, lambda **kw: self.files.pop(0) if self.files else "")
        monkeypatch.setattr(A.webbrowser, "open", self.opened_links.append)
        monkeypatch.setattr(A, "show_in_folder", self.shown_files.append)
        monkeypatch.setattr(A, "open_path", lambda path: None)

    # ---- starting and closing the app

    def start(self, data_dir=None, ai_client=None):
        root = None
        for attempt in range(5):
            try:
                root = tk.Tk()
                break
            except tk.TclError as e:
                # Tcl on Windows sometimes fails to read one of its own files when many
                # windows are opened in one test run; trying again works
                error = e
                time.sleep(0.2)
        if root is None:
            pytest.skip(f"the system tests need a screen to open the window ({error})")
        A.setup_fonts(root)
        app = A.NoteVaultApp(root, str(data_dir or self.tmp_path / "data"))
        app.ai = AIService(client=ai_client or FakeAIClient())
        app.show_dialog = self._answer_dialog
        app.popup_menu = self._popup_menu
        root.geometry("+0+0")
        root.update()
        app.closed = False
        self.apps.append(app)
        return app

    def close(self, app):
        """Close the window like the user clicking X (saves first)."""
        if not app.closed:
            app.closed = True
            app.on_close()

    # ---- the user's answers

    def _ask_yes_no(self, title, text="", **kw):
        self.questions.append((title, text))
        return self.yes_no.pop(0) if self.yes_no else False

    def _answer_dialog(self, window, focus):
        """Fill in one of NoteVault's dialogs and press a button.

        answer: {"entry": text for the text box, "combo": choice for the dropdown,
                 "press": button text (default: the red main button)}; None = Cancel.
        """
        answer = self.dialog_answers.pop(0) if self.dialog_answers else None
        widgets = list(walk(window))
        if answer is None:
            press(widgets, "Cancel")
            return
        for w in widgets:
            if isinstance(w, ttk.Combobox):
                if "combo" in answer:
                    assert answer["combo"] in w.cget("values"), w.cget("values")
                    w.set(answer["combo"])
            elif isinstance(w, ttk.Entry) and "entry" in answer:
                w.delete(0, "end")
                w.insert(0, answer["entry"])
        press(widgets, answer.get("press"))

    def _popup_menu(self, event, items):
        labels = [item[0] for item in items if item]
        self.menus.append(labels)
        if self.menu_choice:
            [item[1] for item in items if item and item[0] == self.menu_choice][0]()

    # ---- helpers

    def wait_until(self, app, condition, timeout=10):
        """Let the window run (background AI work, timers) until condition() is true."""
        end = time.time() + timeout
        while time.time() < end:
            app.root.update()
            if condition():
                return
            time.sleep(0.02)
        raise AssertionError("timed out waiting for the window")

    def finish_ai(self, app):
        self.wait_until(app, lambda: not app.ai_busy)

    def right_click_tree(self, app, iid, choice):
        """Right-click a row of the subject list and click a menu item."""
        tree = app.subject_tree
        tree.see(iid)
        app.root.update()
        x, y, _w, h = tree.bbox(iid)
        self.menu_choice = choice
        app.subject_menu(type("Event", (), {"x": x + 5, "y": y + h // 2, "x_root": 0, "y_root": 0}))
        self.menu_choice = None


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def press(widgets, text=None):
    buttons = [w for w in widgets if isinstance(w, ttk.Button)]
    if text is None:
        button = [b for b in buttons if b.cget("style") == "Accent.TButton"][0]
    else:
        button = [b for b in buttons if b.cget("text") == text][0]
    button.invoke()


@pytest.fixture
def gui(monkeypatch, tmp_path):
    driver = GuiDriver(monkeypatch, tmp_path)
    yield driver
    for app in driver.apps:
        try:
            driver.close(app)
        except tk.TclError:
            pass
