"""NoteVault desktop window (tkinter, comes with Python), styled like Windows 11.

The window uses the same classes that the 18 tests check:
NoteManager (create / autosave / open), SyncService (cloud upload and retry),
SearchFilterService (keyword search and tag filter), the repositories and models.

Run it with:  python run_app.py
"""

import ctypes
import os
import subprocess
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from types import SimpleNamespace
from urllib.parse import quote

from notevault.ai_service import AIService, AIUnavailableError
from notevault.app_support import (
    STYLES,
    AppSettings,
    ImageStore,
    LocalFolderCloud,
    NoteFontStore,
    SummaryStore,
    all_subjects,
    apply_parts_to_note,
    delete_note,
    editor_dump_to_parts,
    load_sample_notes,
    note_formats,
    note_titles,
    suggested_cloud_folders,
)
from notevault.exporter import export_docx, export_pdf, open_in_mail_app, safe_file_name
from notevault.errors import NoteNotFoundError, SubjectNotFoundError
from notevault.models import Subject
from notevault.note_manager import NoteManager
from notevault.repositories import Database, NoteRepository, SubjectRepository
from notevault.search_filter_service import SearchFilterService
from notevault.sync_service import SyncService

try:  # Pillow opens JPG photos and draws the rounded Windows 11 controls
    from PIL import Image, ImageChops, ImageDraw, ImageOps, ImageTk
except ImportError:  # without Pillow the app still works, with flat controls
    Image = ImageChops = ImageDraw = ImageOps = ImageTk = None

# ---- NoteVault colors (red, black, white, grey) on a Windows 11 layout
RED = "#C8102E"
RED_HOVER = "#B30E29"
RED_PRESSED = "#9A0C23"
RED_TINT = "#FBE9EB"
BLACK = "#1A1A1A"
WHITE = "#FFFFFF"
GREY = "#E6E6E6"
DARK_GREY = "#6B6B6B"
GREEN = "#2E7D32"
BG = "#F3F3F3"           # Windows 11 window background
STROKE = "#E5E5E5"       # thin card and divider lines
CONTROL_STROKE = "#D4D4D4"
HOVER = "#EAEAEA"
PRESSED = "#DEDEDE"
SUBTLE = "#5F5F5F"
PLACEHOLDER = "#8A8A8A"
HEADER_HOVER = "#2F2F2F"
HEADER_PRESSED = "#3B3B3B"

# Segoe Fluent Icons / Segoe MDL2 Assets glyphs
ICON_ADD = ""
ICON_DELETE = ""
ICON_SEARCH = ""
ICON_SYNC = ""
ICON_CLOUD = ""
ICON_PHOTO = ""
ICON_TAG = ""
ICON_MOVE = ""
ICON_BOLD = ""
ICON_ITALIC = ""
ICON_UNDERLINE = ""
ICON_CLEAR = ""
ICON_WARNING = ""
ICON_SAVED = ""
ICON_RENAME = ""
ICON_SUMMARY = ""      # lightning bolt
ICON_TEXT = ""         # document
ICON_PDF = ""          # page
ICON_WORD = ""         # document
ICON_MAIL = ""         # mail
ICON_FOLDER = ""       # folder

AUTOSAVE_DELAY_MS = 1200
INLINE_PHOTO_WIDTH = 320
DEFAULT_NOTE_FONT = ("Segoe UI", 12)
FONT_CHOICES = ("Segoe UI", "Calibri", "Arial", "Verdana", "Times New Roman", "Georgia",
                "Cambria", "Garamond", "Consolas", "Courier New", "Comic Sans MS",
                "Segoe Print", "Ink Free")
FONT_SIZES = (9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 32, 36)
PICTURE_SIZES = (("Small", 200), ("Medium", 320), ("Large", 480), ("Extra large", 680))
ORIGINAL_THUMB_HEIGHT = 110
ALL_NOTES = "__all__"
UNFILED_NODE = "__unfiled__"     # subject list row for notes that have no subject
NOTE_PREFIX = "note:"            # subject list rows for notes are "note:<note_id>"
NOTE_BULLET = "•  "
SUBJECT_TREE_MAX_ROWS = 10

SCALE = 1.0              # display scaling, set in main()
FONTS = {}               # filled in by setup_fonts()
ICON_FONT = None         # None when no icon font is installed


def px(value):
    """Pixels adjusted for the display scaling (100%, 125%, 150% ...)."""
    return int(round(value * SCALE))


def font(kind):
    return FONTS.get(kind, ("Segoe UI", 10))


def setup_fonts(root):
    """Use the Windows 11 fonts when they exist, older Windows fonts otherwise."""
    global ICON_FONT
    families = set(tkfont.families(root))

    def pick(*names):
        for name in names:
            if name in families:
                return name
        return names[-1]

    text = pick("Segoe UI Variable Text", "Segoe UI")
    semibold = pick("Segoe UI Variable Text Semibold", "Segoe UI Semibold", "Segoe UI")
    display = pick("Segoe UI Variable Display Semib", "Segoe UI Semibold", "Segoe UI")
    FONTS.update({
        "body": (text, 10),
        "small": (text, 9),
        "caption": (semibold, 9),
        "semibold": (semibold, 10),
        "subtitle": (display, 14),
        "title": (display, 20),
        "logo": (display, 15),
        "editor": ("Segoe UI", 12),   # Segoe UI has real italics for the editor
    })
    if "Segoe Fluent Icons" in families:
        ICON_FONT = "Segoe Fluent Icons"
    elif "Segoe MDL2 Assets" in families:
        ICON_FONT = "Segoe MDL2 Assets"


def color_title_bar(window, caption=BLACK, text=WHITE):
    """Windows 11 lets apps color the title bar; makes it match the black header."""
    if sys.platform != "win32" or sys.getwindowsversion().build < 22000:
        return
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())

        def colorref(hex_color):
            r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
            return ctypes.c_int(r | (g << 8) | (b << 16))

        for attribute, value in ((35, colorref(caption)), (36, colorref(text))):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


def autohide(scrollbar, first, last):
    """Show a scrollbar only when there is something to scroll, like Windows 11."""
    scrollbar.set(first, last)
    if float(first) <= 0.0 and float(last) >= 1.0:
        scrollbar.pack_forget()
    elif not scrollbar.winfo_ismapped():
        scrollbar.pack(side="right", fill="y", pady=px(4), before=scrollbar.master.winfo_children()[0])


def open_path(path):
    """Open a file or folder with the program the computer normally uses for it."""
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except OSError as e:
        messagebox.showerror("NoteVault", f"Could not open {path}\n\n{e}")


def show_in_folder(path):
    """Open the folder that holds a file, with the file selected where possible."""
    try:
        if sys.platform == "win32":
            subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path)])
    except OSError:
        pass


def center_over(window, parent):
    window.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - window.winfo_width()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - window.winfo_height()) // 3
    window.geometry(f"+{max(x, 0)}+{max(y, 0)}")


# ===================================================================== drawing helpers

def rounded_image(width, height, radius, fill, outline=None, bottom=None, bottom_width=1):
    """A smooth rounded rectangle (drawn 4x bigger, then shrunk for soft edges)."""
    k = 4
    size = (width * k, height * k)
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    shape = Image.new("L", size, 0)
    ImageDraw.Draw(shape).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1),
                                            radius=radius * k, fill=255)
    img.paste(Image.new("RGBA", size, fill), (0, 0), shape)
    if outline:
        ImageDraw.Draw(img).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1),
                                              radius=radius * k, outline=outline, width=k)
    if bottom:  # the colored line under a Windows 11 text box
        line = Image.new("L", size, 0)
        ImageDraw.Draw(line).rectangle((0, size[1] - bottom_width * k, size[0], size[1]), fill=255)
        img.paste(Image.new("RGBA", size, bottom), (0, 0), ImageChops.multiply(line, shape))
    return ImageTk.PhotoImage(img.resize((width, height), Image.LANCZOS))


def switch_image(on, track_off):
    """Windows 11 toggle switch picture (red when on)."""
    k = 4
    w, h = px(40) * k, px(20) * k
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    knob = int(h * 0.55)
    if on:
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=RED)
        cx, color = w - h // 2, WHITE
    else:
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, outline=track_off, width=k)
        cx, color = h // 2, track_off
    d.ellipse((cx - knob // 2, h // 2 - knob // 2, cx + knob // 2, h // 2 + knob // 2), fill=color)
    return ImageTk.PhotoImage(img.resize((w // k, h // k), Image.LANCZOS))


def selection_pill(color):
    """The small accent bar Windows 11 shows next to the selected item in a list."""
    w, h = px(10), px(18)
    if Image is None:
        img = tk.PhotoImage(width=w, height=h)
        if color:
            img.put(color, to=(0, 1, px(3), h - 1))
        return img
    pill = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if color:
        k = 4
        bar = Image.new("RGBA", (px(3) * k, h * k), (0, 0, 0, 0))
        ImageDraw.Draw(bar).rounded_rectangle((0, 0, px(3) * k - 1, h * k - 1),
                                              radius=px(3) * k // 2, fill=color)
        pill.paste(bar.resize((px(3), h), Image.LANCZOS), (0, 0))
    return ImageTk.PhotoImage(pill)


def setup_style(root):
    """ttk styles: rounded buttons and text boxes, thin scrollbars, flat lists."""
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=font("body"), background=BG, foreground=BLACK)
    root.nv_images = images = []

    if Image is not None:
        def make(*args, **kw):
            img = rounded_image(*args, **kw)
            images.append(img)
            return img

        s, r, b = px(32), px(4), px(8)
        style.element_create(
            "NV.Button.border", "image", make(s, s, r, WHITE, CONTROL_STROKE),
            ("disabled", make(s, s, r, BG, STROKE)),
            ("pressed", make(s, s, r, BG, STROKE)),
            ("active", make(s, s, r, "#F7F7F7", CONTROL_STROKE)),
            border=b, padding=px(1), sticky="nsew")
        style.element_create(
            "NV.Accent.border", "image", make(s, s, r, RED),
            ("pressed", make(s, s, r, RED_PRESSED)),
            ("active", make(s, s, r, RED_HOVER)),
            border=b, padding=px(1), sticky="nsew")
        style.element_create(
            "NV.Entry.field", "image", make(s, s, r, WHITE, CONTROL_STROKE, bottom="#8A8A8A"),
            ("focus", make(s, s, r, WHITE, CONTROL_STROKE, bottom=RED, bottom_width=2)),
            border=b, padding=px(1), sticky="nsew")
        style.element_create("NV.Scrollbar.thumb", "image", make(px(6), px(24), px(3), "#C2C2C2"),
                             ("active", make(px(6), px(24), px(3), "#9E9E9E")),
                             border=px(3), sticky="nsew")
        for name, element in (("TButton", "NV.Button.border"), ("Accent.TButton", "NV.Accent.border")):
            style.layout(name, [(element, {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [
                    ("Button.label", {"sticky": "nsew"})]})]})])
        style.layout("TEntry", [("NV.Entry.field", {"sticky": "nsew", "children": [
            ("Entry.padding", {"sticky": "nsew", "children": [
                ("Entry.textarea", {"sticky": "nsew"})]})]})])
        style.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            ("NV.Scrollbar.thumb", {"expand": "1", "sticky": "nsew"})]})])
    else:
        style.configure("TButton", background=WHITE, bordercolor=CONTROL_STROKE,
                        lightcolor=WHITE, darkcolor=WHITE, relief="flat")
        style.map("TButton", background=[("active", "#F7F7F7")])
        style.configure("Accent.TButton", background=RED, bordercolor=RED,
                        lightcolor=RED, darkcolor=RED, relief="flat")
        style.map("Accent.TButton", background=[("active", RED_HOVER)])
        style.configure("TEntry", fieldbackground=WHITE, bordercolor=CONTROL_STROKE,
                        lightcolor=WHITE, darkcolor=WHITE)

    style.configure("TButton", padding=(px(14), px(5)), foreground=BLACK, anchor="center")
    style.map("TButton", foreground=[("disabled", "#A0A0A0")])
    style.configure("Accent.TButton", padding=(px(14), px(6)), foreground=WHITE,
                    font=font("semibold"), anchor="center")
    style.map("Accent.TButton", foreground=[("active", WHITE), ("pressed", WHITE)])
    style.configure("TEntry", padding=(px(10), px(6)), foreground=BLACK, insertcolor=BLACK,
                    selectbackground="#F6CDD3", selectforeground=BLACK)
    style.configure("Placeholder.TEntry", foreground=PLACEHOLDER)
    style.configure("Vertical.TScrollbar", troughcolor=WHITE, bordercolor=WHITE,
                    lightcolor=WHITE, darkcolor=WHITE, gripcount=0, arrowsize=px(8))
    style.configure("Side.Vertical.TScrollbar", troughcolor=BG, bordercolor=BG,
                    lightcolor=BG, darkcolor=BG)

    style.configure("TCombobox", fieldbackground=WHITE, background=WHITE, foreground=BLACK,
                    bordercolor=CONTROL_STROKE, lightcolor=WHITE, darkcolor=WHITE,
                    arrowcolor=SUBTLE, padding=(px(8), px(5)))
    style.map("TCombobox", fieldbackground=[("readonly", WHITE)],
              selectbackground=[("readonly", WHITE)], selectforeground=[("readonly", BLACK)])

    # flat lists like the Windows 11 navigation pane
    style.configure("Nav.Treeview", background=BG, fieldbackground=BG, foreground=BLACK,
                    borderwidth=0, rowheight=px(34), font=font("body"), indent=px(14))
    style.map("Nav.Treeview", background=[("selected", HOVER)], foreground=[("selected", BLACK)])
    style.layout("Nav.Treeview", [("Treeview.treearea", {"sticky": "nsew"})])
    try:  # no dotted focus box around list items
        style.layout("Item", [("Treeitem.padding", {"sticky": "nsew", "children": [
            ("Treeitem.indicator", {"side": "left", "sticky": ""}),
            ("Treeitem.image", {"side": "left", "sticky": ""}),
            ("Treeitem.text", {"side": "left", "sticky": ""})]})])
    except tk.TclError:
        pass
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nsew"})])
    style.configure("Treeview", background=WHITE, fieldbackground=WHITE, borderwidth=0,
                    rowheight=px(30), font=font("body"))
    style.map("Treeview", background=[("selected", HOVER)], foreground=[("selected", BLACK)])
    style.configure("Treeview.Heading", background=BG, foreground=SUBTLE, relief="flat",
                    font=font("caption"), padding=(px(8), px(6)))
    style.map("Treeview.Heading", background=[("active", HOVER)])
    return style


# ===================================================================== small widgets

class Tooltip:
    def __init__(self, widget, text):
        self.widget, self.text, self.tip, self.job = widget, text, None, None
        widget.bind("<Enter>", self.schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def schedule(self, _event=None):
        self.cancel()
        self.job = self.widget.after(500, self.show)

    def cancel(self):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None

    def show(self):
        if self.tip:
            return
        x = self.widget.winfo_rootx() + px(4)
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + px(6)
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, bg="#F9F9F9", fg=BLACK, font=font("small"),
                 padx=px(8), pady=px(4), highlightthickness=1,
                 highlightbackground=CONTROL_STROKE).pack()

    def hide(self, _event=None):
        self.cancel()
        if self.tip:
            self.tip.destroy()
            self.tip = None


class CommandButton(tk.Frame):
    """Flat Windows 11 command-bar button: an icon and/or text, grey when the mouse is over it."""

    def __init__(self, master, text="", icon=None, command=None, fallback="", tooltip=None,
                 bg=WHITE, fg=BLACK, hover=HOVER, pressed=PRESSED, icon_fg=None):
        super().__init__(master, bg=bg, cursor="hand2")
        self.colors = {"normal": bg, "hover": hover, "pressed": pressed}
        self.command = command
        self.parts = [self]
        use_icon = icon and ICON_FONT
        if use_icon:
            label = tk.Label(self, text=icon, font=(ICON_FONT, 11), bg=bg, fg=icon_fg or fg)
            label.pack(side="left", padx=(px(9), px(6) if text else px(9)), pady=px(6))
            self.parts.append(label)
        if text or not use_icon:
            label = tk.Label(self, text=text or fallback, font=font("body"), bg=bg, fg=fg)
            label.pack(side="left", padx=(0 if use_icon else px(10), px(10)), pady=px(5))
            self.parts.append(label)
        for part in self.parts:
            part.bind("<Enter>", lambda e: self.paint("hover"), add="+")
            part.bind("<Leave>", lambda e: self.paint("normal"), add="+")
            part.bind("<ButtonPress-1>", lambda e: self.paint("pressed"), add="+")
            part.bind("<ButtonRelease-1>", self.on_release, add="+")
        if tooltip:
            Tooltip(self, tooltip)

    def paint(self, state):
        for part in self.parts:
            part.configure(bg=self.colors[state])

    def on_release(self, event):
        inside = self.winfo_containing(event.x_root, event.y_root) in self.parts
        self.paint("hover" if inside else "normal")
        if inside and self.command:
            self.command()


class ToggleSwitch(tk.Label):
    """Windows 11 on/off switch tied to a BooleanVar."""

    def __init__(self, master, variable, command, bg, track_off="#BDBDBD"):
        self.variable, self.command = variable, command
        self.images = {True: switch_image(True, track_off), False: switch_image(False, track_off)}
        super().__init__(master, image=self.images[variable.get()], bg=bg, cursor="hand2", bd=0)
        self.bind("<Button-1>", self.toggle)
        variable.trace_add("write", lambda *_: self.configure(image=self.images[variable.get()]))

    def toggle(self, _event=None):
        self.variable.set(not self.variable.get())
        self.command()


class PlaceholderEntry(ttk.Entry):
    """Text box that shows grey hint text while it is empty."""

    def __init__(self, master, placeholder, **kw):
        super().__init__(master, **kw)
        self.placeholder = placeholder
        self.showing = False
        self.bind("<FocusIn>", self._focus_in, add="+")
        self.bind("<FocusOut>", lambda e: self._show(), add="+")
        self._show()

    def _show(self):
        if not self.get():
            self.showing = True
            self.configure(style="Placeholder.TEntry")
            self.insert(0, self.placeholder)

    def _focus_in(self, _event=None):
        if self.showing:
            self.delete(0, "end")
            self.configure(style="TEntry")
            self.showing = False

    def value(self):
        return "" if self.showing else self.get()

    def clear(self):
        self.delete(0, "end")
        self.showing = False
        self.configure(style="TEntry")
        if self.focus_get() is not self:
            self._show()


class LineNumbers(tk.Canvas):
    """Line numbers beside the editor (each note is made of numbered lines)."""

    def __init__(self, master, text_widget, **kw):
        super().__init__(master, width=px(42), highlightthickness=0, bg=WHITE, **kw)
        self.text = text_widget

    def redraw(self):
        self.delete("all")
        index = self.text.index("@0,0")
        while True:
            info = self.text.dlineinfo(index)
            if info is None:
                break
            number = index.split(".")[0]
            self.create_text(px(34), info[1] + px(3), anchor="ne", text=number,
                             fill="#A3A3A3", font=font("small"))
            next_index = self.text.index(f"{index}+1line")
            if next_index == index:
                break
            index = next_index


# ===================================================================== the app

class NoteVaultApp:
    def __init__(self, root, data_dir):
        self.root = root
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)

        # ---- the classes from the design (same ones the tests use)
        self.db = Database(os.path.join(data_dir, "notevault.db"))
        self.note_repo = NoteRepository(self.db)
        self.subject_repo = SubjectRepository(self.db)
        self.settings = AppSettings(self.db)
        self.default_cloud = os.path.join(data_dir, "cloud")
        self.cloud = LocalFolderCloud(self.default_cloud)
        chosen_cloud = self.settings.get("cloud_folder")
        if chosen_cloud:
            # if the chosen folder (e.g. OneDrive) is missing, uploads wait as pending copies
            self.cloud.folder = chosen_cloud
        self.sync = SyncService(self.note_repo, self.cloud)
        self.manager = NoteManager(self.note_repo, self.sync)
        self.search = SearchFilterService(self.note_repo, self.subject_repo)
        self.images = ImageStore(self.db, os.path.join(data_dir, "images"))
        self.fonts = NoteFontStore(self.db)
        self.summaries = SummaryStore(self.db)
        self.ai = AIService()

        if not self.note_repo.all():
            load_sample_notes(self.manager, self.subject_repo)

        # ---- window state
        self.current_note = None
        self.current_subject = None          # None means "All notes"
        self.list_note_ids = []
        self.list_mode = "browse"            # or "search"
        self.photo_cache = {}                # keeps pictures alive while shown
        self.image_files = {}                # image name in editor -> file name
        self.image_widths = {}               # image name in editor -> width shown
        self.autosave_job = None
        self.loading = False
        self.ai_busy = False                 # one AI request at a time
        self.online_var = tk.BooleanVar(value=True)
        self.pill_on = selection_pill(RED)
        self.pill_off = selection_pill(None)

        self._build_window()
        self.refresh_subjects()
        self.refresh_note_list()
        if self.list_note_ids:
            self.open_note(self.list_note_ids[0])
        self.update_cloud_status()

    # ================================================================ layout

    def _build_window(self):
        root = self.root
        root.title("NoteVault")
        root.geometry(f"{px(1200)}x{px(760)}")
        root.minsize(px(940), px(580))
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        setup_style(root)
        color_title_bar(root)

        # ---- header (blends into the black title bar)
        header = tk.Frame(root, bg=BLACK)
        header.pack(fill="x")
        tk.Label(header, text="Note", fg=WHITE, bg=BLACK, font=font("logo"), padx=0, bd=0).pack(
            side="left", padx=(px(18), 0), pady=px(10))
        tk.Label(header, text="Vault", fg=RED, bg=BLACK, font=font("logo"), padx=0, bd=0).pack(side="left")

        online = tk.Frame(header, bg=BLACK)
        online.pack(side="right", padx=(px(8), px(18)))
        self.online_label = tk.Label(online, text="Online", fg=WHITE, bg=BLACK,
                                     font=font("body"), width=7, anchor="e")
        self.online_label.pack(side="left", padx=(0, px(8)))
        if Image is not None:
            switch = ToggleSwitch(online, self.online_var, self.toggle_online, bg=BLACK,
                                  track_off="#9A9A9A")
            switch.pack(side="left")
            self.online_label.bind("<Button-1>", switch.toggle)
            Tooltip(switch, "Internet connection (turn off to show offline mode)")
        else:
            tk.Checkbutton(online, variable=self.online_var, command=self.toggle_online,
                           bg=BLACK, selectcolor=BLACK, activebackground=BLACK).pack(side="left")
        header_colors = dict(bg=BLACK, fg=WHITE, hover=HEADER_HOVER, pressed=HEADER_PRESSED)
        CommandButton(header, "View cloud", ICON_CLOUD, self.show_cloud,
                      tooltip="See which notes are stored in the cloud",
                      **header_colors).pack(side="right", padx=px(2))
        CommandButton(header, "Sync now", ICON_SYNC, self.sync_now,
                      tooltip="Upload notes that are waiting",
                      **header_colors).pack(side="right", padx=px(2))

        # ---- status bar
        status = tk.Frame(root, bg=BG)
        status.pack(fill="x", side="bottom", padx=px(16))
        self.local_status = tk.Label(status, text="", bg=BG, fg=SUBTLE, font=font("small"))
        self.local_status.pack(side="left", pady=px(6))
        self.cloud_text = tk.Label(status, text="", bg=BG, font=font("caption"))
        self.cloud_text.pack(side="right", pady=px(6))
        self.cloud_icon = tk.Label(status, text="", bg=BG,
                                   font=(ICON_FONT, 10) if ICON_FONT else font("small"))
        self.cloud_icon.pack(side="right", padx=(0, px(6)))

        body = tk.PanedWindow(root, orient="horizontal", sashwidth=px(6), bg=BG, bd=0,
                              sashrelief="flat", opaqueresize=True)
        body.pack(fill="both", expand=True)

        # ---- left side: new note, search, subjects, note list
        left = tk.Frame(body, bg=BG)
        body.add(left, width=px(290), minsize=px(230))
        pad = px(14)

        ttk.Button(left, text="+   New note", style="Accent.TButton",
                   command=self.new_note).pack(fill="x", padx=pad, pady=(px(16), px(12)))

        search_row = tk.Frame(left, bg=BG)
        search_row.pack(fill="x", padx=pad)
        self.search_entry = PlaceholderEntry(search_row, "Search notes")
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_entry.bind("<Return>", lambda e: self.run_search())
        CommandButton(search_row, icon=ICON_SEARCH, fallback="Search", command=self.run_search,
                      tooltip="Search (in the selected subject)", bg=BG).pack(side="left", padx=(px(4), 0))
        tag_row = tk.Frame(left, bg=BG)
        tag_row.pack(fill="x", padx=pad, pady=(px(6), 0))
        self.tag_entry = PlaceholderEntry(tag_row, "Filter by tag")
        self.tag_entry.pack(side="left", fill="x", expand=True)
        self.tag_entry.bind("<Return>", lambda e: self.run_tag_filter())
        self.tag_entry.bind("<KeyRelease>", self.on_tag_typing)
        CommandButton(tag_row, icon=ICON_TAG, fallback="Tag", command=self.run_tag_filter,
                      tooltip="Show notes with a tag containing this text (\"fin\" finds \"Final Exam\")",
                      bg=BG).pack(side="left", padx=(px(4), 0))
        self.clear_button = CommandButton(left, "Clear search", ICON_CLEAR, self.clear_search,
                                          bg=BG, fg=SUBTLE)
        self.clear_button.pack(anchor="e", padx=pad, pady=(px(2), 0))

        subject_head = tk.Frame(left, bg=BG)
        subject_head.pack(fill="x", padx=pad, pady=(px(4), px(2)))
        tk.Label(subject_head, text="Subjects", bg=BG, fg=SUBTLE, font=font("caption")).pack(side="left")
        CommandButton(subject_head, icon=ICON_MOVE, fallback="Move", command=self.move_subject,
                      tooltip="Move the selected subject into another subject",
                      bg=BG).pack(side="right")
        CommandButton(subject_head, icon=ICON_RENAME, fallback="Rename", command=self.rename_subject,
                      tooltip="Rename the selected subject (F2)",
                      bg=BG).pack(side="right", padx=px(2))
        CommandButton(subject_head, icon=ICON_ADD, fallback="+", command=self.new_subject,
                      tooltip="New subject (goes inside the selected subject)",
                      bg=BG).pack(side="right", padx=px(2))
        tree_frame = tk.Frame(left, bg=BG)
        tree_frame.pack(fill="x", padx=(px(8), pad))
        self.subject_tree = ttk.Treeview(tree_frame, show="tree", height=6, selectmode="browse",
                                         style="Nav.Treeview")
        tree_scroll = ttk.Scrollbar(tree_frame, command=self.subject_tree.yview,
                                    style="Side.Vertical.TScrollbar")
        self.subject_tree.configure(yscrollcommand=lambda a, b: autohide(tree_scroll, a, b))
        self.subject_tree.pack(side="left", fill="x", expand=True)
        self.subject_tree.tag_configure("note", foreground=SUBTLE)
        self.subject_tree.bind("<<TreeviewSelect>>", self.on_subject_selected)
        self.subject_tree.bind("<Button-3>", self.subject_menu)
        self.subject_tree.bind("<F2>", lambda e: self.rename_tree_item())
        self.subject_tree.bind("<Delete>", lambda e: self.delete_tree_item())
        self.closed_rows = set()      # subjects the user collapsed in the list

        self.list_label = tk.Label(left, text="Notes", bg=BG, fg=SUBTLE, font=font("caption"))
        self.list_label.pack(anchor="w", padx=pad, pady=(px(12), px(2)))
        list_frame = tk.Frame(left, bg=BG)
        list_frame.pack(fill="both", expand=True, padx=(px(8), pad), pady=(0, px(8)))
        self.note_list = ttk.Treeview(list_frame, show="tree", selectmode="browse",
                                      style="Nav.Treeview")
        list_scroll = ttk.Scrollbar(list_frame, command=self.note_list.yview,
                                    style="Side.Vertical.TScrollbar")
        self.note_list.configure(yscrollcommand=lambda a, b: autohide(list_scroll, a, b))
        self.note_list.pack(side="left", fill="both", expand=True)
        self.note_list.bind("<<TreeviewSelect>>", self.on_note_selected)
        self.note_list.bind("<Button-3>", self.note_menu)
        self.note_list.bind("<Double-Button-1>", lambda e: self.rename_note())
        self.note_list.bind("<F2>", lambda e: self.rename_note())

        # ---- right side: the note on a white card
        right = tk.Frame(body, bg=BG)
        body.add(right, minsize=px(480))
        card = tk.Frame(right, bg=WHITE, highlightthickness=1, highlightbackground=STROKE,
                        highlightcolor=STROKE)
        card.pack(fill="both", expand=True, padx=(px(2), px(16)), pady=(px(16), 0))

        self.title_entry = tk.Entry(card, font=font("title"), relief="flat", bg=WHITE, fg=BLACK,
                                    insertbackground=BLACK, insertwidth=1, highlightthickness=0,
                                    selectbackground="#F6CDD3", selectforeground=BLACK)
        self.title_entry.pack(fill="x", padx=px(22), pady=(px(18), 0))
        self.title_entry.bind("<KeyRelease>", lambda e: self.schedule_autosave())
        self.title_entry.bind("<Return>", lambda e: self.text.focus_set())
        Tooltip(self.title_entry, "Click the title to rename the note")
        self.subject_label = tk.Label(card, text="", bg=WHITE, fg=SUBTLE, font=font("small"),
                                      cursor="hand2")
        self.subject_label.pack(anchor="w", padx=px(24), pady=(px(2), px(8)))
        self.subject_label.bind("<Button-1>", lambda e: self.move_note())
        self.subject_label.bind("<Enter>", lambda e: self.subject_label.configure(fg=RED))
        self.subject_label.bind("<Leave>", lambda e: self.subject_label.configure(fg=SUBTLE))
        Tooltip(self.subject_label, "Click to move this note to another subject")

        toolbar = tk.Frame(card, bg=WHITE)
        toolbar.pack(fill="x", padx=px(16), pady=(0, px(6)))
        installed = set(tkfont.families(self.root))
        families = [f for f in FONT_CHOICES if f in installed] or [DEFAULT_NOTE_FONT[0]]
        self.font_box = ttk.Combobox(toolbar, values=families, state="readonly", width=15,
                                     font=font("body"))
        self.font_box.pack(side="left", padx=(px(4), px(4)))
        self.font_box.bind("<<ComboboxSelected>>", self.change_font)
        Tooltip(self.font_box, "Font for this note")
        self.size_box = ttk.Combobox(toolbar, values=FONT_SIZES, state="readonly", width=3,
                                     font=font("body"))
        self.size_box.pack(side="left", padx=(0, px(4)))
        self.size_box.bind("<<ComboboxSelected>>", self.change_font)
        Tooltip(self.size_box, "Text size for this note")
        tk.Frame(toolbar, bg=STROKE, width=1).pack(side="left", fill="y", padx=px(6), pady=px(6))
        for icon, fallback, style_name, tip in (
            (ICON_BOLD, "B", "bold", "Bold (Ctrl+B)"),
            (ICON_ITALIC, "I", "italic", "Italic (Ctrl+I)"),
            (ICON_UNDERLINE, "U", "underline", "Underline (Ctrl+U)"),
        ):
            CommandButton(toolbar, icon=icon, fallback=fallback, tooltip=tip,
                          command=lambda s=style_name: self.toggle_format(s)).pack(side="left", padx=px(1))
        tk.Frame(toolbar, bg=STROKE, width=1).pack(side="left", fill="y", padx=px(8), pady=px(6))
        CommandButton(toolbar, "Insert photo", ICON_PHOTO, self.insert_photo,
                      tooltip="Put a picture of handwritten notes where the cursor is.\n"
                              "Right-click a picture to change its size.").pack(side="left", padx=px(1))
        CommandButton(toolbar, "Add tag", ICON_TAG, self.add_tag).pack(side="left", padx=px(1))
        CommandButton(toolbar, icon=ICON_DELETE, fallback="Delete", command=self.delete_current_note,
                      icon_fg=RED, tooltip="Delete this note").pack(side="right")
        CommandButton(toolbar, icon=ICON_RENAME, fallback="Rename", command=self.rename_note,
                      tooltip="Rename this note (F2)").pack(side="right", padx=px(1))
        CommandButton(toolbar, icon=ICON_MOVE, fallback="Move", command=self.move_note,
                      tooltip="Move this note to a subject").pack(side="right", padx=px(1))
        self.tags_frame = tk.Frame(toolbar, bg=WHITE)
        self.tags_frame.pack(side="left", padx=px(10))

        # ---- second row: AI, export and sharing
        tools = tk.Frame(card, bg=WHITE)
        tools.pack(fill="x", padx=px(16), pady=(0, px(6)))
        CommandButton(tools, "Summarize", ICON_SUMMARY, self.summarize_note,
                      tooltip="Ask AI (Claude) for a short summary of this note.\n"
                              "The summary is saved with the note.").pack(side="left", padx=px(1))
        self.convert_button = CommandButton(
            tools, "Convert to text", ICON_TEXT, self.convert_from_toolbar,
            tooltip="Turn the handwriting in a picture into typed text.\n"
                    "The photo stays in the note.")
        self.convert_button.pack(side="left", padx=px(1))
        tk.Frame(tools, bg=STROKE, width=1).pack(side="left", fill="y", padx=px(8), pady=px(6))
        CommandButton(tools, "Export PDF", ICON_PDF, lambda: self.export_note("pdf"),
                      tooltip="Save this note as a PDF file").pack(side="left", padx=px(1))
        CommandButton(tools, "Export Word", ICON_WORD, lambda: self.export_note("docx"),
                      tooltip="Save this note as a Word document (.docx)").pack(side="left", padx=px(1))
        CommandButton(tools, "Email", ICON_MAIL, self.email_note,
                      tooltip="Open this note in your email app, ready to send").pack(side="left", padx=px(1))

        tk.Frame(card, bg=STROKE, height=1).pack(fill="x")

        # ---- original handwritten pages (shown below the notes)
        originals_box = tk.Frame(card, bg=WHITE)
        originals_box.pack(fill="x", side="bottom", padx=px(22), pady=(px(8), px(12)))
        tk.Label(originals_box, text="Pictures  ·  click one to view it full size",
                 bg=WHITE, fg=SUBTLE, font=font("caption")).pack(anchor="w")
        self.originals = tk.Frame(originals_box, bg=WHITE, height=ORIGINAL_THUMB_HEIGHT + px(8))
        self.originals.pack(fill="x", pady=(px(6), 0))
        tk.Frame(card, bg=STROKE, height=1).pack(fill="x", side="bottom")

        editor_frame = tk.Frame(card, bg=WHITE)
        editor_frame.pack(fill="both", expand=True, padx=(px(6), px(4)), pady=px(4))
        self.editor_frame = editor_frame

        # ---- AI summary (shown between the note and the pictures when the note has one)
        self.summary_box = tk.Frame(card, bg=WHITE)
        tk.Frame(self.summary_box, bg=STROKE, height=1).pack(fill="x")
        summary_head = tk.Frame(self.summary_box, bg=WHITE)
        summary_head.pack(fill="x", padx=px(22), pady=(px(8), 0))
        tk.Label(summary_head, text="AI summary", bg=WHITE, fg=RED,
                 font=font("caption")).pack(side="left")
        self.summary_time = tk.Label(summary_head, text="", bg=WHITE, fg=PLACEHOLDER,
                                     font=font("small"))
        self.summary_time.pack(side="left", padx=px(8))
        CommandButton(summary_head, icon=ICON_CLEAR, fallback="Remove", command=self.remove_summary,
                      tooltip="Remove the summary from this note").pack(side="right")
        self.summary_text = tk.Label(self.summary_box, text="", bg=WHITE, fg=BLACK,
                                     font=font("body"), justify="left", anchor="w",
                                     wraplength=px(600))
        self.summary_text.pack(fill="x", padx=px(22), pady=(px(2), px(10)))
        self.summary_box.bind("<Configure>", lambda e: self.summary_text.configure(
            wraplength=max(px(200), e.width - px(50))))
        self.text = tk.Text(editor_frame, wrap="word", undo=True, font=font("editor"),
                            relief="flat", bd=0, highlightthickness=0, padx=px(10), pady=px(8),
                            spacing1=px(3), spacing3=px(3), fg=BLACK, bg=WHITE,
                            insertbackground=BLACK, insertwidth=1,
                            selectbackground="#F6CDD3", selectforeground=BLACK,
                            inactiveselectbackground="#F6CDD3")
        scroll = ttk.Scrollbar(editor_frame, command=self.text.yview)
        self.gutter = LineNumbers(editor_frame, self.text)
        self.gutter.pack(side="left", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.configure(yscrollcommand=lambda a, b: (autohide(scroll, a, b), self.gutter.redraw()))

        self.apply_note_font(*DEFAULT_NOTE_FONT)
        self.text.tag_configure("underline", underline=True)
        self.text.tag_raise("bold_italic")

        self.text.bind("<<Modified>>", self.on_text_modified)
        self.text.bind("<Button-3>", self.picture_menu)
        self.text.bind("<Double-Button-1>", self.picture_menu, add="+")
        self.text.bind("<Configure>", lambda e: self.gutter.redraw())
        for key, style_name in (("b", "bold"), ("i", "italic"), ("u", "underline")):
            self.text.bind(f"<Control-{key}>", lambda e, s=style_name: self.toggle_format(s) or "break")

    # ================================================================ dialogs

    def dialog(self, title, heading, message=None):
        """A Windows 11 style dialog: white content area and a grey button bar."""
        window = tk.Toplevel(self.root)
        window.withdraw()
        window.title(title)
        window.configure(bg=WHITE)
        window.transient(self.root)
        window.resizable(False, False)
        content = tk.Frame(window, bg=WHITE)
        content.pack(fill="both", expand=True, padx=px(24), pady=(px(20), px(16)))
        tk.Label(content, text=heading, bg=WHITE, fg=BLACK, font=font("subtitle")).pack(anchor="w")
        if message:
            tk.Label(content, text=message, bg=WHITE, fg=SUBTLE, font=font("body"),
                     justify="left", wraplength=px(380)).pack(anchor="w", pady=(px(4), 0))
        footer = tk.Frame(window, bg=BG)
        footer.pack(fill="x")
        window.bind("<Escape>", lambda e: window.destroy())
        return window, content, footer

    def show_dialog(self, window, focus):
        center_over(window, self.root)
        window.deiconify()
        window.grab_set()
        focus.focus_set()
        self.root.wait_window(window)

    def popup_menu(self, event, items):
        """Right-click menu. items: list of (label, command), None for a divider."""
        menu = tk.Menu(self.root, tearoff=0, font=font("body"), bg=WHITE, fg=BLACK,
                       activebackground=HOVER, activeforeground=BLACK, bd=0, relief="flat")
        for item in items:
            if item is None:
                menu.add_separator()
            else:
                menu.add_command(label=item[0], command=item[1])
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def ask_string(self, title, heading, message=None, ok_text="Create", initial=""):
        window, content, footer = self.dialog(title, heading, message)
        entry = ttk.Entry(content, width=44)
        entry.pack(fill="x", pady=(px(14), 0))
        if initial:
            entry.insert(0, initial)
            entry.select_range(0, "end")
        result = {}

        def ok(_event=None):
            result["value"] = entry.get()
            window.destroy()

        entry.bind("<Return>", ok)
        ttk.Button(footer, text=ok_text, style="Accent.TButton", width=12, command=ok).pack(
            side="right", padx=(px(8), px(24)), pady=px(16))
        ttk.Button(footer, text="Cancel", width=12, command=window.destroy).pack(side="right", pady=px(16))
        self.show_dialog(window, entry)
        return result.get("value")

    # ================================================================ selection markers

    def update_pills(self, tree):
        """Put the red bar beside the selected row, like Windows 11 lists."""
        selected = set(tree.selection())

        def walk(parent):
            for iid in tree.get_children(parent):
                tree.item(iid, image=self.pill_on if iid in selected else self.pill_off)
                walk(iid)

        walk("")

    # ================================================================ subjects

    def refresh_subjects(self):
        """Subjects with their notes listed under them (click the arrow to show or hide)."""
        tree = self.subject_tree

        def remember(parent):                # keep collapsed subjects collapsed
            for iid in tree.get_children(parent):
                if tree.get_children(iid):
                    if tree.item(iid, "open"):
                        self.closed_rows.discard(iid)
                    else:
                        self.closed_rows.add(iid)
                    remember(iid)

        remember("")
        tree.delete(*tree.get_children())
        tree.insert("", "end", iid=ALL_NOTES, text="  All notes", open=True, image=self.pill_off)
        children = {}
        for subject_id, name, parent_id in all_subjects(self.db):
            children.setdefault(parent_id, []).append((subject_id, name))
        notes = {}
        for note_id, title, subject_id in note_titles(self.db):
            notes.setdefault(subject_id, []).append((note_id, title))

        def add_notes(parent_iid, subject_id):
            for note_id, title in notes.get(subject_id, []):
                tree.insert(parent_iid, "end", iid=NOTE_PREFIX + note_id,
                            text=NOTE_BULLET + title, image=self.pill_off, tags=("note",))

        def add(parent_iid, parent_id):
            for subject_id, name in children.get(parent_id, []):
                tree.insert(parent_iid, "end", iid=subject_id, text="  " + name,
                            open=subject_id not in self.closed_rows, image=self.pill_off)
                add(subject_id, subject_id)       # sub-subjects first, then the notes
                add_notes(subject_id, subject_id)

        add("", None)
        if notes.get(None):
            tree.insert("", "end", iid=UNFILED_NODE, text="  Unfiled",
                        open=UNFILED_NODE not in self.closed_rows, image=self.pill_off)
            add_notes(UNFILED_NODE, None)
        elif self.list_mode == "unfiled":
            self.list_mode = "browse"

        def count(parent):
            return sum(1 + count(i) for i in tree.get_children(parent))

        tree.configure(height=max(3, min(count(""), SUBJECT_TREE_MAX_ROWS)))
        if self.list_mode == "unfiled":
            select = UNFILED_NODE
        else:
            select = self.current_subject or ALL_NOTES
        if tree.exists(select):
            tree.selection_set(select)
            tree.see(select)
        self.update_pills(tree)

    def subject_name(self, subject_id):
        return self.subject_tree.item(subject_id, "text").strip()

    def on_subject_selected(self, _event=None):
        self.update_pills(self.subject_tree)
        selected = self.subject_tree.selection()
        if not selected:
            return
        iid = selected[0]
        if iid.startswith(NOTE_PREFIX):
            self.select_tree_note(iid)
            return
        if iid == UNFILED_NODE:
            if self.list_mode != "unfiled":
                self.current_subject = None
                self.list_mode = "unfiled"
                self.refresh_note_list()
            return
        new_subject = None if iid == ALL_NOTES else iid
        if new_subject != self.current_subject or self.list_mode != "browse":
            self.current_subject = new_subject
            self.list_mode = "browse"
            self.refresh_note_list()

    def select_tree_note(self, iid):
        """A note was clicked in the subject list: open it and show its subject's notes."""
        note_id = iid[len(NOTE_PREFIX):]
        if self.current_note is None or self.current_note.note_id != note_id:
            self.open_note(note_id)
        parent = self.subject_tree.parent(iid)
        if parent == UNFILED_NODE:
            self.current_subject, self.list_mode = None, "unfiled"
        else:
            self.current_subject, self.list_mode = parent, "browse"
        self.refresh_note_list()

    def rename_tree_item(self):
        selected = self.subject_tree.selection()
        if selected and selected[0].startswith(NOTE_PREFIX):
            self.rename_note()
        else:
            self.rename_subject()

    def delete_tree_item(self):
        """Delete key in the subject list: delete the selected note or subject."""
        selected = self.subject_tree.selection()
        if not selected or selected[0] in (ALL_NOTES, UNFILED_NODE):
            return
        if selected[0].startswith(NOTE_PREFIX):
            self.delete_current_note()
        else:
            self.delete_subject()

    def delete_subject(self):
        """Delete the selected subject and the subjects inside it. Notes are kept (Unfiled)."""
        if self.current_subject is None:
            messagebox.showinfo("Delete subject", "Select the subject you want to delete first.")
            return
        subject = self.subject_repo.get(self.current_subject)
        inside = self.subject_repo.descendant_ids(subject.subject_id)
        removed = {subject.subject_id, *inside}
        note_count = len(self.note_repo.find_by_subjects(removed))
        message = f"Delete the subject \"{subject.name}\""
        if inside:
            message += f" and the {len(inside)} subject(s) inside it"
        message += "?"
        if note_count:
            message += f"\n\nIts {note_count} note(s) will not be deleted. They move to Unfiled."
        if not messagebox.askyesno("Delete subject", message):
            return
        self.save_now()
        self.subject_repo.delete(subject.subject_id)
        if self.current_note is not None and self.current_note.subject_id in removed:
            self.current_note.subject_id = None   # matches the database (the note is Unfiled now)
        self.current_subject = None
        self.list_mode = "browse"
        self.refresh_subjects()
        self.refresh_note_list()
        if self.current_note is not None:
            self.show_note_details()
        self.local_status.config(text=f"Deleted subject {subject.name}")

    def new_subject(self):
        parent = self.subject_repo.get(self.current_subject) if self.current_subject else None
        if parent:
            message = f"It will go inside {parent.path()}.\nSelect \"All notes\" first to make a top-level subject."
        else:
            message = "It will be a top-level subject.\nSelect a subject first to put the new one inside it."
        name = self.ask_string("New subject", "New subject", message)
        if not name or not name.strip():
            return
        subject = Subject(name.strip(), parent=parent)
        self.subject_repo.save(subject)
        self.current_subject = subject.subject_id
        self.refresh_subjects()
        self.refresh_note_list()

    def rename_subject(self):
        if self.current_subject is None:
            messagebox.showinfo("Rename subject", "Select the subject you want to rename first.")
            return
        subject = self.subject_repo.get(self.current_subject)
        name = self.ask_string("Rename subject", "Rename subject", ok_text="Rename",
                               initial=subject.name)
        if not name or not name.strip() or name.strip() == subject.name:
            return
        subject.name = name.strip()
        self.subject_repo.save(subject)
        self.refresh_subjects()
        if self.list_mode == "browse":
            self.refresh_note_list()
        if self.current_note is not None:
            self.show_note_details()

    def subject_menu(self, event):
        iid = self.subject_tree.identify_row(event.y)
        if not iid:
            return
        self.subject_tree.selection_set(iid)
        if iid.startswith(NOTE_PREFIX):
            self.select_tree_note(iid)
            self.popup_menu(event, [("Rename note", self.rename_note),
                                    ("Move to subject...", self.move_note), None,
                                    ("Delete note", self.delete_current_note)])
            return
        if iid == UNFILED_NODE:
            return
        new_subject = None if iid == ALL_NOTES else iid
        if new_subject != self.current_subject or self.list_mode != "browse":
            self.current_subject = new_subject
            self.list_mode = "browse"
            self.refresh_note_list()
        if new_subject is None:
            items = [("New subject", self.new_subject)]
        else:
            items = [("New subject inside", self.new_subject), None,
                     ("Rename", self.rename_subject), ("Move to...", self.move_subject), None,
                     ("Delete subject", self.delete_subject)]
        self.popup_menu(event, items)

    def move_subject(self):
        """Put the selected subject inside another subject (or make it top-level)."""
        if self.current_subject is None:
            messagebox.showinfo("Move subject", "Select the subject you want to move first.")
            return
        subject = self.subject_repo.get(self.current_subject)
        # a subject cannot go inside itself or inside one of its own sub-subjects
        blocked = {subject.subject_id, *self.subject_repo.descendant_ids(subject.subject_id)}
        top_level = "(Top level - no parent)"
        choices = {top_level: None}
        for subject_id, _name, _parent in all_subjects(self.db):
            if subject_id not in blocked:
                choices[self.subject_repo.get(subject_id).path()] = subject_id

        window, content, footer = self.dialog(
            "Move subject", f"Move \"{subject.name}\"",
            "Choose the subject it should go inside. Its notes and sub-subjects move with it.")
        box = ttk.Combobox(content, values=sorted(choices, key=lambda c: (c != top_level, c.lower())),
                           state="readonly", width=42, font=font("body"))
        box.set(top_level)
        box.pack(fill="x", pady=(px(14), 0))

        def do_move():
            target_id = choices[box.get()]
            subject.move_to(self.subject_repo.get(target_id) if target_id else None)
            self.subject_repo.save(subject)
            window.destroy()
            self.refresh_subjects()
            self.refresh_note_list()
            if self.current_note is not None:
                self.show_note_details()

        ttk.Button(footer, text="Move", style="Accent.TButton", width=12, command=do_move).pack(
            side="right", padx=(px(8), px(24)), pady=px(16))
        ttk.Button(footer, text="Cancel", width=12, command=window.destroy).pack(side="right", pady=px(16))
        self.show_dialog(window, box)

    # ================================================================ note list

    def refresh_note_list(self, notes=None, label=None):
        if notes is None and self.list_mode == "unfiled":
            notes = [note for note in self.note_repo.all() if note.subject_id is None]
            label = f"Notes  ·  Unfiled  ({len(notes)})"
        if notes is None:
            if self.current_subject is None:
                notes = self.note_repo.all()
                label = f"Notes  ·  All  ({len(notes)})"
            else:
                ids = [self.current_subject] + self.subject_repo.descendant_ids(self.current_subject)
                notes = self.note_repo.find_by_subjects(ids)
                label = f"Notes  ·  {self.subject_name(self.current_subject)}  ({len(notes)})"
        self.list_label.config(text=label)
        tree = self.note_list
        tree.delete(*tree.get_children())
        self.list_note_ids = []
        for i, note in enumerate(notes):
            tree.insert("", "end", iid=f"n{i}", text="  " + note.title, image=self.pill_off)
            self.list_note_ids.append(note.note_id)
        self.highlight_current_note()

    def highlight_current_note(self):
        if self.current_note and self.current_note.note_id in self.list_note_ids:
            iid = f"n{self.list_note_ids.index(self.current_note.note_id)}"
            self.note_list.selection_set(iid)
            self.note_list.see(iid)
        self.update_pills(self.note_list)

    def on_note_selected(self, _event=None):
        self.update_pills(self.note_list)
        selection = self.note_list.selection()
        if not selection:
            return
        note_id = self.list_note_ids[int(selection[0][1:])]
        if self.current_note is None or note_id != self.current_note.note_id:
            self.open_note(note_id)

    def note_menu(self, event):
        iid = self.note_list.identify_row(event.y)
        if not iid:
            return
        self.note_list.selection_set(iid)
        note_id = self.list_note_ids[int(iid[1:])]
        if self.current_note is None or note_id != self.current_note.note_id:
            self.open_note(note_id)
        self.popup_menu(event, [("Rename", self.rename_note),
                                ("Move to subject...", self.move_note), None,
                                ("Delete", self.delete_current_note)])

    UNFILED = "(Unfiled - no subject)"

    def subject_choices(self):
        """{shown name: subject_id} for every subject (full path, e.g. "Software
        Engineering / Week 5"), plus Unfiled. Returns (choices, names in display order)."""
        choices = {self.UNFILED: None}
        for subject_id, _name, _parent in all_subjects(self.db):
            choices[self.subject_repo.get(subject_id).path()] = subject_id
        names = sorted(choices, key=lambda c: (c != self.UNFILED, c.lower()))
        return choices, names

    def subject_display_name(self, choices, subject_id):
        for name, sid in choices.items():
            if sid == subject_id:
                return name
        return self.UNFILED

    def move_note(self):
        """Put the open note into a subject (any subject, including parent subjects)."""
        if self.current_note is None:
            return
        self.save_now()
        note = self.current_note
        choices, names = self.subject_choices()
        window, content, footer = self.dialog(
            "Move note", f"Move \"{note.title}\"", "Choose the subject this note belongs to.")
        box = ttk.Combobox(content, values=names, state="readonly", width=42, font=font("body"))
        box.set(self.subject_display_name(choices, note.subject_id))
        box.pack(fill="x", pady=(px(14), 0))

        def do_move(_event=None):
            chosen = box.get()
            target_id = choices[chosen]
            window.destroy()
            if target_id == note.subject_id:
                return
            note.subject_id = target_id
            self.save_now(force=True)
            # show the note in its new subject
            self.current_subject = target_id
            self.list_mode = "browse"
            self.refresh_subjects()
            self.refresh_note_list()
            self.show_note_details()
            self.local_status.config(text=f"Moved to {chosen if target_id else 'Unfiled'}")

        box.bind("<Return>", do_move)
        ttk.Button(footer, text="Move", style="Accent.TButton", width=12, command=do_move).pack(
            side="right", padx=(px(8), px(24)), pady=px(16))
        ttk.Button(footer, text="Cancel", width=12, command=window.destroy).pack(side="right", pady=px(16))
        self.show_dialog(window, box)

    def rename_note(self):
        if self.current_note is None:
            return
        old = self.title_entry.get().strip() or self.current_note.title
        title = self.ask_string("Rename note", "Rename note", ok_text="Rename", initial=old)
        if not title or not title.strip() or title.strip() == old:
            return
        self.title_entry.delete(0, "end")
        self.title_entry.insert(0, title.strip())
        self.save_now(force=True)

    def new_note(self):
        """Ask for a title and a subject (any subject, starting with the selected one)."""
        choices, names = self.subject_choices()
        window, content, footer = self.dialog("New note", "New note")
        tk.Label(content, text="Title", bg=WHITE, fg=SUBTLE, font=font("caption")).pack(
            anchor="w", pady=(px(12), 0))
        entry = ttk.Entry(content, width=44)
        entry.pack(fill="x", pady=(px(4), 0))
        tk.Label(content, text="Subject", bg=WHITE, fg=SUBTLE, font=font("caption")).pack(
            anchor="w", pady=(px(12), 0))
        box = ttk.Combobox(content, values=names, state="readonly", width=42, font=font("body"))
        box.set(self.subject_display_name(choices, self.current_subject))
        box.pack(fill="x", pady=(px(4), 0))
        result = {}

        def ok(_event=None):
            result["title"] = entry.get()
            result["subject_id"] = choices[box.get()]
            window.destroy()

        entry.bind("<Return>", ok)
        ttk.Button(footer, text="Create", style="Accent.TButton", width=12, command=ok).pack(
            side="right", padx=(px(8), px(24)), pady=px(16))
        ttk.Button(footer, text="Cancel", width=12, command=window.destroy).pack(side="right", pady=px(16))
        self.show_dialog(window, entry)

        title = result.get("title")
        if not title or not title.strip():
            return
        self.save_now()
        note = self.manager.create_note(title.strip(), subject_id=result["subject_id"])
        self.manager.autosave(note)
        self.current_subject = result["subject_id"]   # show the subject the note went into
        self.refresh_subjects()
        self.list_mode = "browse"
        self.current_note = note
        self.refresh_note_list()
        self.open_note(note.note_id)
        self.text.focus_set()

    def delete_current_note(self):
        if self.current_note is None:
            return
        if not messagebox.askyesno("Delete note", f"Delete \"{self.current_note.title}\"?"):
            return
        self.cancel_autosave()
        delete_note(self.db, self.current_note.note_id)
        self.current_note = None
        self.refresh_subjects()
        self.refresh_note_list()
        self.clear_editor()
        if self.list_note_ids:
            self.open_note(self.list_note_ids[0])
        self.update_cloud_status()

    # ================================================================ search

    def run_search(self):
        keyword = self.search_entry.value()
        try:
            results = self.search.search(keyword, subject_id=self.current_subject)
        except ValueError as e:
            messagebox.showinfo("Search", str(e).capitalize())
            return
        self.list_mode = "search"
        self.refresh_note_list(results, f"Search  ·  \"{keyword.strip()}\"  ({len(results)} found)")

    def notes_in_scope(self):
        """All notes, or the notes in the selected subject and the subjects inside it."""
        if self.current_subject is None:
            return self.note_repo.all()
        ids = [self.current_subject] + self.subject_repo.descendant_ids(self.current_subject)
        return self.note_repo.find_by_subjects(ids)

    def run_tag_filter(self, quiet=False):
        """Show notes with a tag that contains the typed text ("fin" finds "Final Exam").
        Upper and lower case are ignored, like tags everywhere else in NoteVault."""
        typed = self.tag_entry.value().strip()
        if not typed:
            if not quiet:
                messagebox.showinfo("Tag filter", "Type all or part of a tag name first.")
            return
        needle = typed.casefold()
        results = [note for note in self.notes_in_scope()
                   if any(needle in tag.name.casefold() for tag in note.tags)]
        self.list_mode = "search"
        self.refresh_note_list(results, f"Tag  ·  \"{typed}\"  ({len(results)} found)")

    def on_tag_typing(self, event):
        """Filter while typing in the tag box; an empty box shows the normal list again."""
        if event.keysym in ("Return", "Tab", "Shift_L", "Shift_R"):
            return
        if self.tag_entry.value().strip():
            self.run_tag_filter(quiet=True)
        elif self.list_mode == "search":
            self.list_mode = "browse"
            self.refresh_note_list()

    def clear_search(self):
        self.search_entry.clear()
        self.tag_entry.clear()
        self.list_mode = "browse"
        self.refresh_note_list()

    # ================================================================ open / show a note

    def clear_editor(self):
        self.loading = True
        self.title_entry.delete(0, "end")
        self.text.delete("1.0", "end")
        self.text.edit_modified(False)
        self.loading = False
        self.show_tags([])
        self.subject_label.config(text="")
        self.local_status.config(text="")
        self.refresh_originals()
        self.show_summary()

    def open_note(self, note_id):
        self.save_now()
        try:
            note = self.manager.open_note(note_id)
        except NoteNotFoundError as e:
            messagebox.showerror("NoteVault", str(e))
            return
        self.current_note = note
        self.loading = True
        self.title_entry.delete(0, "end")
        self.title_entry.insert(0, note.title)
        self.text.delete("1.0", "end")
        self.text.insert("1.0", note.text)
        for line_number, start, end, style in note_formats(note):
            self.text.tag_add(style, f"{line_number}.{start}", f"{line_number}.{end}")

        family, size = self.fonts.get(note.note_id) or DEFAULT_NOTE_FONT
        self.apply_note_font(family, size)

        # pictures go in from the end of each line backwards, so earlier columns stay right
        self.image_files = {}
        self.image_widths = {}
        for image_id, line_number, col, file_name, width in reversed(self.images.for_note(note.note_id)):
            if width:
                photo = self.load_photo(file_name, width=width)
            else:
                photo = self.load_photo(file_name, max_width=INLINE_PHOTO_WIDTH)
            if photo is None:
                continue
            self.text.image_create(f"{line_number}.{col}", image=photo, name=image_id, padx=4, pady=4)
            self.image_files[image_id] = file_name
            self.image_widths[image_id] = width

        self.refresh_bold_italic()
        self.text.edit_reset()
        self.text.edit_modified(False)
        self.loading = False
        self.show_note_details()
        self.refresh_originals()
        self.show_summary()
        self.highlight_current_note()
        self.local_status.config(text="Opened from this computer (works offline)")
        self.gutter.redraw()

    def show_note_details(self):
        note = self.current_note
        self.show_tags([t.name for t in note.tags])
        if note.subject_id:
            subject = self.subject_repo.get(note.subject_id)
            path = subject.path().replace(" / ", "  ›  ") if subject else "Unfiled"
        else:
            path = "Unfiled"
        self.subject_label.config(text=path)

    def show_tags(self, names):
        for child in self.tags_frame.winfo_children():
            child.destroy()
        if not names and self.current_note is not None:
            tk.Label(self.tags_frame, text="No tags yet", bg=WHITE, fg=PLACEHOLDER,
                     font=font("small")).pack(side="left")
        for name in names:
            tk.Label(self.tags_frame, text=name, bg=RED_TINT, fg=RED, font=font("small"),
                     padx=px(8), pady=px(2)).pack(side="left", padx=px(2))

    # ================================================================ fonts

    def apply_note_font(self, family, size):
        """Show the editor in the note's font; bold and italic use the same font."""
        self.text.configure(font=(family, size))
        self.text.tag_configure("bold", font=(family, size, "bold"))
        self.text.tag_configure("italic", font=(family, size, "italic"))
        self.text.tag_configure("bold_italic", font=(family, size, "bold italic"))
        if family not in self.font_box.cget("values"):
            self.font_box.configure(values=(*self.font_box.cget("values"), family))
        self.font_box.set(family)
        self.size_box.set(size)
        self.gutter.redraw()

    def change_font(self, _event=None):
        if self.current_note is None:
            return
        family, size = self.font_box.get(), int(self.size_box.get())
        self.apply_note_font(family, size)
        self.fonts.set(self.current_note.note_id, family, size)
        self.font_box.selection_clear()
        self.size_box.selection_clear()
        self.text.focus_set()
        self.local_status.config(text=f"Font for this note: {family} {size}")

    # ================================================================ formatting

    def toggle_format(self, style):
        try:
            start, end = self.text.index("sel.first"), self.text.index("sel.last")
        except tk.TclError:
            messagebox.showinfo("Formatting", "Select some text first.")
            return
        if style in self.text.tag_names(start):
            self.text.tag_remove(style, start, end)
        else:
            self.text.tag_add(style, start, end)
        self.refresh_bold_italic()
        self.schedule_autosave()

    def refresh_bold_italic(self):
        """Text that is both bold and italic needs its own font."""
        self.text.tag_remove("bold_italic", "1.0", "end")
        bold = self.text.tag_ranges("bold")
        italic = self.text.tag_ranges("italic")
        for b in range(0, len(bold), 2):
            for i in range(0, len(italic), 2):
                start = bold[b] if self.text.compare(bold[b], ">", italic[i]) else italic[i]
                end = bold[b + 1] if self.text.compare(bold[b + 1], "<", italic[i + 1]) else italic[i + 1]
                if self.text.compare(start, "<", end):
                    self.text.tag_add("bold_italic", start, end)

    # ================================================================ tags

    def add_tag(self):
        if self.current_note is None:
            return
        name = self.ask_string("Add tag", "Add tag", "For example: Week 5, Exam", ok_text="Add")
        if not name:
            return
        try:
            self.current_note.add_tag(name)
        except (ValueError, TypeError) as e:
            messagebox.showinfo("Add tag", str(e).capitalize())
            return
        self.show_note_details()
        self.save_now(force=True)

    # ================================================================ handwritten photos

    def load_photo(self, file_name, max_width=None, max_height=None, width=None):
        """A picture to show. width= shows it at exactly that width (bigger or smaller);
        max_width/max_height only shrink it to fit."""
        path = self.images.path_for(file_name)
        if not os.path.exists(path):
            return None
        key = (file_name, max_width, max_height, width)
        if key in self.photo_cache:
            return self.photo_cache[key]
        try:
            if Image is not None:
                img = ImageOps.exif_transpose(Image.open(path))  # phone photos stand upright
                if width:
                    height = max(1, round(img.height * width / img.width))
                    img = img.resize((width, height), Image.LANCZOS)
                else:
                    img.thumbnail((max_width or 10000, max_height or 10000))
                photo = ImageTk.PhotoImage(img)
            else:
                max_width = max_width or width
                photo = tk.PhotoImage(file=path)
                factor = 1
                while ((max_width and photo.width() / factor > max_width) or
                       (max_height and photo.height() / factor > max_height)):
                    factor += 1
                if factor > 1:
                    photo = photo.subsample(factor)
        except Exception:
            return None
        self.photo_cache[key] = photo
        return photo

    def insert_photo(self):
        if self.current_note is None:
            return
        types = [("Pictures", "*.png *.gif *.jpg *.jpeg")] if Image else [("Pictures", "*.png *.gif")]
        path = filedialog.askopenfilename(title="Picture of handwritten notes", filetypes=types)
        if not path:
            return
        image_id, file_name = self.images.add_file(path)
        photo = self.load_photo(file_name, max_width=INLINE_PHOTO_WIDTH)
        if photo is None:
            messagebox.showerror("Insert photo", "This picture could not be opened.\n"
                                 "Use PNG or GIF, or install Pillow for JPG (pip install pillow).")
            return
        self.text.image_create("insert", image=photo, name=image_id, padx=4, pady=4)
        self.image_files[image_id] = file_name
        self.image_widths[image_id] = None
        self.save_now(force=True)
        self.refresh_originals()
        self.cloud.backup_pictures(self.images.folder, [file_name])
        self.local_status.config(text="Picture added. Right-click it to change its size.")
        if messagebox.askyesno("Convert to text",
                               "Convert the handwriting in this picture to typed text?\n\n"
                               "The text goes under the picture, and the photo stays in the note."):
            self.convert_picture(image_id)

    def picture_at(self, x, y):
        """Name of the picture under the mouse in the editor, or None."""
        for name in self.image_files:
            try:
                box = self.text.bbox(name)
            except tk.TclError:
                continue          # picture was deleted from the note
            if box and box[0] <= x <= box[0] + box[2] and box[1] <= y <= box[1] + box[3]:
                return name
        return None

    def picture_menu(self, event):
        name = self.picture_at(event.x, event.y)
        if name is None:
            return None
        current = self.image_widths.get(name) or INLINE_PHOTO_WIDTH
        items = [(("✓  " if width == current else "     ") + f"{label}  ({width} px wide)",
                  lambda w=width: self.resize_picture(name, w))
                 for label, width in PICTURE_SIZES]
        items += [None, ("     Convert handwriting to text", lambda: self.convert_picture(name)),
                  ("     Remove picture from note", lambda: self.remove_picture(name))]
        self.popup_menu(event, items)
        return "break"

    def resize_picture(self, name, width):
        photo = self.load_photo(self.image_files[name], width=width)
        if photo is None:
            return
        self.text.image_configure(name, image=photo)
        self.image_widths[name] = width
        self.save_now(force=True)

    def remove_picture(self, name):
        self.text.delete(name)
        self.save_now(force=True)

    def refresh_originals(self):
        for child in self.originals.winfo_children():
            child.destroy()
        if self.current_note is None:
            return
        pictures = self.images.for_note(self.current_note.note_id)
        if not pictures:
            tk.Label(self.originals, text="No pictures in this note.", bg=WHITE,
                     fg=PLACEHOLDER, font=font("small")).pack(anchor="w")
            return
        for _image_id, _line, _col, file_name, _width in pictures:
            photo = self.load_photo(file_name, max_height=ORIGINAL_THUMB_HEIGHT)
            if photo is None:
                continue
            label = tk.Label(self.originals, image=photo, bg=WHITE, cursor="hand2",
                             highlightthickness=1, highlightbackground=STROKE, bd=0)
            label.pack(side="left", padx=(0, px(8)))
            label.bind("<Button-1>", lambda e, f=file_name: self.show_full_photo(f))
            label.bind("<Enter>", lambda e, w=label: w.configure(highlightbackground=RED))
            label.bind("<Leave>", lambda e, w=label: w.configure(highlightbackground=STROKE))

    def show_full_photo(self, file_name):
        window = tk.Toplevel(self.root)
        window.title("Picture")
        window.configure(bg=BLACK)
        color_title_bar(window)
        photo = self.load_photo(file_name, max_width=1000, max_height=700)
        tk.Label(window, image=photo, bg=BLACK).pack(padx=px(12), pady=px(12))

    # ================================================================ background work

    def run_in_background(self, work, done):
        """Run work() on another thread so the window does not freeze, then call
        done(result, error) back on the window's thread."""
        result = {}

        def worker():
            try:
                result["value"] = work()
            except Exception as e:  # handed to done(), never crashes the app
                result["error"] = e

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

        def check():
            if thread.is_alive():
                self.root.after(100, check)
            else:
                done(result.get("value"), result.get("error"))

        self.root.after(100, check)

    # ================================================================ AI (Claude API)

    def ai_start(self, status):
        """Returns False if the AI cannot be asked right now."""
        if self.ai_busy:
            messagebox.showinfo("AI", "Please wait, the AI is still working on the last request.")
            return False
        if not self.cloud.online:
            self.ai_failed(AIUnavailableError("No internet connection (offline mode)."))
            return False
        self.ai_busy = True
        self.local_status.config(text=status)
        self.root.configure(cursor="watch")
        return True

    def ai_finish(self):
        self.ai_busy = False
        self.root.configure(cursor="")

    def ai_failed(self, error):
        """The alt path from the design: show "AI service unavailable" instead of crashing."""
        if isinstance(error, AIUnavailableError):
            reason = str(error)
        else:
            reason = "Something went wrong while asking the AI. Try again later."
        self.local_status.config(text="AI service unavailable")
        messagebox.showwarning("AI service unavailable",
                               f"AI service unavailable.\n\n{reason}\n\nYour note is still saved.")

    def summarize_note(self):
        if self.current_note is None:
            return
        self.save_now(force=True)
        note = self.current_note
        text = note.text.strip()
        if not text:
            messagebox.showinfo("Summarize", "This note has no text to summarize yet.")
            return
        if not self.ai_start("Asking AI for a summary..."):
            return
        note_id, title = note.note_id, note.title

        def done(summary, error):
            self.ai_finish()
            if error is not None:
                self.ai_failed(error)
                return
            self.summaries.set(note_id, summary)
            if self.current_note is not None and self.current_note.note_id == note_id:
                self.show_summary()
                self.local_status.config(text="Summary saved with the note")

        self.run_in_background(lambda: self.ai.summarize(title, text), done)

    def show_summary(self):
        """Show the saved summary of the open note, or hide the box if it has none."""
        saved = self.summaries.get(self.current_note.note_id) if self.current_note else None
        if not saved:
            self.summary_box.pack_forget()
            return
        summary, created_at = saved
        self.summary_text.config(text=summary)
        self.summary_time.config(text=f"made {created_at}")
        if not self.summary_box.winfo_ismapped():
            self.summary_box.pack(fill="x", side="bottom", before=self.editor_frame)

    def remove_summary(self):
        if self.current_note is None:
            return
        if messagebox.askyesno("Remove summary", "Remove the AI summary from this note?"):
            self.summaries.delete(self.current_note.note_id)
            self.show_summary()

    def pictures_in_editor(self):
        """Names of the pictures in the open note, in order."""
        return [name for _key, name, _index in self.text.dump("1.0", "end", image=True)
                if name in self.image_files]

    def convert_from_toolbar(self):
        if self.current_note is None:
            return
        names = self.pictures_in_editor()
        if not names:
            messagebox.showinfo("Convert to text", "Insert a photo of handwritten notes first.")
        elif len(names) == 1:
            self.convert_picture(names[0])
        else:
            button = self.convert_button
            spot = SimpleNamespace(x_root=button.winfo_rootx(),
                                   y_root=button.winfo_rooty() + button.winfo_height())
            items = [(f"Picture {i}  (line {self.text.index(name).split('.')[0]})",
                      lambda n=name: self.convert_picture(n))
                     for i, name in enumerate(names, start=1)]
            self.popup_menu(spot, items)

    def convert_picture(self, name):
        """Send the picture to the AI and put the handwriting under it as typed text."""
        if self.current_note is None or name not in self.image_files:
            return
        if not self.ai_start("Reading the handwriting..."):
            return
        note_id = self.current_note.note_id
        path = self.images.path_for(self.image_files[name])

        def done(text, error):
            self.ai_finish()
            if error is not None:
                self.ai_failed(error)
                return
            if not text:
                self.local_status.config(text="No handwriting found")
                messagebox.showinfo("Convert to text", "No handwriting was found in this picture.")
                return
            still_open = (self.current_note is not None and self.current_note.note_id == note_id
                          and name in self.pictures_in_editor())
            if not still_open:
                self.root.clipboard_clear()
                self.root.clipboard_append(text)
                messagebox.showinfo("Convert to text", "The note is no longer open, so the text "
                                    "was copied instead. Paste it with Ctrl+V.")
                return
            after = self.text.index(f"{name} + 1c")
            block = "\n" + text
            if self.text.get(after) != "\n":   # more text after the picture on that line
                block += "\n"
            self.text.insert(after, block)
            self.text.see(after)
            self.schedule_autosave()
            self.local_status.config(text="Handwriting converted to text. The photo stays in the note.")

        self.run_in_background(lambda: self.ai.handwriting_to_text(path), done)

    # ================================================================ export and email

    def write_export(self, kind, path):
        """Write the open note to path as "pdf" or "docx"."""
        note = self.current_note
        images = self.images.for_note(note.note_id)
        saved = self.summaries.get(note.note_id)
        summary = saved[0] if saved else None
        family, size = self.fonts.get(note.note_id) or DEFAULT_NOTE_FONT
        if kind == "pdf":
            export_pdf(path, note, images, self.images.folder, summary, font_size=size)
        else:
            export_docx(path, note, images, self.images.folder, summary, font=(family, size))

    def try_export(self, kind, path):
        """Export and report problems in a message. Returns True if it worked."""
        try:
            self.write_export(kind, path)
        except ImportError:
            messagebox.showerror("Export", "Export needs extra packages. Run:\n\n"
                                 "python -m pip install -r requirements.txt")
            return False
        except PermissionError:
            messagebox.showerror("Export", "The file could not be saved. If it is open in "
                                 "another program, close it and try again.")
            return False
        except Exception as e:
            messagebox.showerror("Export", f"The note could not be exported.\n\n{e}")
            return False
        return True

    def export_note(self, kind):
        if self.current_note is None:
            return
        self.save_now(force=True)
        ext = ".pdf" if kind == "pdf" else ".docx"
        types = [("PDF file", "*.pdf")] if kind == "pdf" else [("Word document", "*.docx")]
        path = filedialog.asksaveasfilename(
            title="Export as PDF" if kind == "pdf" else "Export as Word document",
            defaultextension=ext, filetypes=types,
            initialfile=safe_file_name(self.current_note.title) + ext)
        if not path or not self.try_export(kind, path):
            return
        self.local_status.config(text=f"Exported to {os.path.basename(path)}")
        if messagebox.askyesno("Export", f"Saved as {os.path.basename(path)}.\n\nOpen it now?"):
            open_path(path)

    def ask_attachment_kind(self):
        """Ask whether to attach the note as PDF or Word. Returns "pdf", "docx" or None."""
        window, content, footer = self.dialog("Share by email", "Share by email",
                                              "How should the note be attached?")
        result = {}

        def pick(kind):
            result["kind"] = kind
            window.destroy()

        pdf_button = ttk.Button(footer, text="PDF", style="Accent.TButton", width=12,
                                command=lambda: pick("pdf"))
        ttk.Button(footer, text="Cancel", width=10, command=window.destroy).pack(
            side="right", padx=(px(8), px(24)), pady=px(16))
        ttk.Button(footer, text="Word", width=12, command=lambda: pick("docx")).pack(
            side="right", pady=px(16))
        pdf_button.pack(side="right", padx=px(8), pady=px(16))
        self.show_dialog(window, pdf_button)
        return result.get("kind")

    def email_note(self):
        if self.current_note is None:
            return
        kind = self.ask_attachment_kind()
        if kind is None:
            return
        self.save_now(force=True)
        title = self.current_note.title
        folder = os.path.join(self.data_dir, "exports")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, safe_file_name(title) + (".pdf" if kind == "pdf" else ".docx"))
        if not self.try_export(kind, path):
            return
        subject = f"NoteVault note: {title}"
        body = f"Hi,\n\nHere are my notes on \"{title}\" (attached).\n\nSent from NoteVault"
        self.local_status.config(text="Opening your email app...")

        def done(opened, _error):
            if opened:
                self.local_status.config(text="Email ready in your email app")
            else:
                self.email_fallback(path, subject, body)

        self.run_in_background(lambda: open_in_mail_app(path, subject, body), done)

    def email_fallback(self, path, subject, body):
        """No email app took the attachment: open a new email and show the file to drag in."""
        webbrowser.open(f"mailto:?subject={quote(subject)}&body={quote(body)}")
        show_in_folder(path)
        self.local_status.config(text="Attach the exported file to the new email")
        messagebox.showinfo("Share by email",
                            "A new email was opened, but your email app could not attach the "
                            "file by itself.\n\nThe folder with the file is now open. Drag "
                            f"\"{os.path.basename(path)}\" into the email to attach it.")

    # ================================================================ autosave

    def on_text_modified(self, _event=None):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            if not self.loading:
                self.schedule_autosave()
        self.gutter.redraw()

    def schedule_autosave(self):
        if self.loading or self.current_note is None:
            return
        self.cancel_autosave()
        self.local_status.config(text="Typing...")
        self.autosave_job = self.root.after(AUTOSAVE_DELAY_MS, self.save_now)

    def cancel_autosave(self):
        if self.autosave_job is not None:
            self.root.after_cancel(self.autosave_job)
            self.autosave_job = None

    def save_now(self, force=False):
        """Autosave from the design: save locally, keep a pending copy, upload it."""
        if self.current_note is None or (self.autosave_job is None and not force):
            return
        self.cancel_autosave()
        note = self.current_note

        title = self.title_entry.get().strip()
        if title:
            note.title = title
        dump = self.text.dump("1.0", "end-1c", text=True, tag=True, image=True)
        lines, formats, images = editor_dump_to_parts(dump)
        apply_parts_to_note(note, lines, formats)

        try:
            uploaded = self.manager.autosave(note)
        except SubjectNotFoundError as e:
            messagebox.showerror("NoteVault", str(e))
            return
        self.images.save_positions(
            note.note_id,
            [(name, line, col, self.image_files[name], self.image_widths.get(name))
             for name, line, col in images if name in self.image_files],
        )

        now = datetime.now().strftime("%I:%M:%S %p").lstrip("0")
        self.local_status.config(text=f"Saved on this computer at {now}")
        self.refresh_originals()
        tree_row = NOTE_PREFIX + note.note_id
        if self.subject_tree.exists(tree_row):      # keep the name right in the subject list
            self.subject_tree.item(tree_row, text=NOTE_BULLET + note.title)
        if self.list_mode in ("browse", "unfiled"):
            self.refresh_note_list()
        elif note.note_id in self.list_note_ids:   # keep a renamed note's name right in search results
            iid = f"n{self.list_note_ids.index(note.note_id)}"
            self.note_list.item(iid, text="  " + note.title)
        self.update_cloud_status(uploaded)

    # ================================================================ cloud

    def toggle_online(self):
        self.cloud.online = self.online_var.get()
        self.online_label.config(text="Online" if self.cloud.online else "Offline")
        if self.cloud.online:
            self.sync_now(quiet=True)
        self.update_cloud_status()

    def sync_now(self, quiet=False):
        self.save_now()
        count = self.sync.retry_pending()
        self.cloud.backup_pictures(self.images.folder, self.images.all_file_names())
        self.update_cloud_status()
        if not quiet:
            if not self.cloud.online:
                messagebox.showinfo("Sync", "No internet connection. Notes stay saved on this "
                                    "computer and will upload when the connection is back.")
            else:
                messagebox.showinfo("Sync", f"Uploaded {count} waiting note(s) to the cloud.")

    def update_cloud_status(self, _last_upload=None):
        pending = len(self.note_repo.list_pending())
        if pending == 0:
            icon, symbol, text, color = ICON_CLOUD, "☁", "All notes synced to cloud", GREEN
        elif not self.cloud.online:
            icon, symbol, text, color = ICON_WARNING, "⚠", f"Offline  ·  {pending} note(s) waiting to upload", RED
        else:
            icon, symbol, text, color = ICON_SYNC, "↻", f"{pending} note(s) waiting to upload", RED
        self.cloud_icon.config(text=icon if ICON_FONT else symbol, fg=color)
        self.cloud_text.config(text=text, fg=color)

    def using_real_cloud(self):
        return os.path.normcase(os.path.abspath(self.cloud.folder)) != \
            os.path.normcase(os.path.abspath(self.default_cloud))

    def show_cloud(self):
        window = tk.Toplevel(self.root)
        window.title("Cloud storage")
        window.geometry(f"{px(640)}x{px(460)}")
        window.configure(bg=WHITE)
        window.transient(self.root)
        tk.Label(window, text="Notes in the cloud", bg=WHITE, fg=BLACK,
                 font=font("subtitle")).pack(anchor="w", padx=px(20), pady=(px(16), 0))
        if self.using_real_cloud():
            where = (f"Cloud folder: {self.cloud.folder}\nYour cloud service (for example "
                     "OneDrive) uploads this folder to the internet automatically.")
        else:
            where = (f"Simulated cloud folder: {self.cloud.folder}\nChoose your OneDrive, "
                     "Google Drive or Dropbox folder to back up to the real cloud.")
        tk.Label(window, text=where, bg=WHITE, fg=SUBTLE, font=font("small"),
                 wraplength=px(600), justify="left").pack(anchor="w", padx=px(20))

        buttons = tk.Frame(window, bg=WHITE)
        buttons.pack(fill="x", padx=px(16), pady=(px(8), 0))
        CommandButton(buttons, "Choose cloud folder...", ICON_CLOUD,
                      lambda: self.choose_cloud_folder(window),
                      tooltip="Back up to a folder your cloud service syncs, such as OneDrive"
                      ).pack(side="left", padx=px(2))
        CommandButton(buttons, "Open folder", ICON_FOLDER,
                      lambda: open_path(self.cloud.folder)).pack(side="left", padx=px(2))
        if self.using_real_cloud():
            CommandButton(buttons, "Use simulated cloud", ICON_SYNC,
                          lambda: self.change_cloud_folder(self.default_cloud, window)
                          ).pack(side="left", padx=px(2))

        frame = tk.Frame(window, bg=WHITE, highlightthickness=1, highlightbackground=STROKE)
        frame.pack(fill="both", expand=True, padx=px(20), pady=px(14))
        tree = ttk.Treeview(frame, columns=("title", "time"), show="headings")
        tree.heading("title", text="Note", anchor="w")
        tree.heading("time", text="Last uploaded", anchor="center")
        tree.column("title", anchor="w")
        tree.column("time", width=px(180), anchor="center", stretch=False)
        scroll = ttk.Scrollbar(frame, command=tree.yview)
        tree.configure(yscrollcommand=lambda a, b: autohide(scroll, a, b))
        tree.pack(fill="both", expand=True)
        for record in self.cloud.list_uploads():
            title = record.get("content", {}).get("title", "(no title)")
            tree.insert("", "end", values=("  " + title, record.get("uploaded_at", "")))
        center_over(window, self.root)

    def choose_cloud_folder(self, cloud_window):
        found = suggested_cloud_folders()
        hint = ("Found on this computer: " + ", ".join(name for name, _p in found)
                if found else "No OneDrive, Google Drive or Dropbox folder was found.")
        folder = filedialog.askdirectory(
            parent=cloud_window, mustexist=True,
            title=f"Choose your cloud folder (for example OneDrive). {hint}",
            initialdir=found[0][1] if found else os.path.expanduser("~"))
        if not folder:
            return
        folder = os.path.normpath(folder)
        if os.path.basename(folder).lower() != "notevault":
            folder = os.path.join(folder, "NoteVault")   # keep NoteVault files in their own folder
        self.change_cloud_folder(folder, cloud_window)

    def change_cloud_folder(self, folder, cloud_window=None):
        """Back up to a new folder and upload every note (and picture) there."""
        try:
            self.cloud.set_folder(folder)
        except OSError as e:
            messagebox.showerror("Cloud folder", f"This folder cannot be used.\n\n{e}")
            return
        self.settings.set("cloud_folder", folder if self.using_real_cloud() else None)
        self.save_now()
        uploaded = sum(1 for note in self.note_repo.all() if self.manager.autosave(note))
        self.cloud.backup_pictures(self.images.folder, self.images.all_file_names())
        self.update_cloud_status()
        if cloud_window is not None:
            cloud_window.destroy()
        if self.cloud.online:
            message = f"NoteVault now backs up to:\n{folder}\n\n{uploaded} note(s) uploaded."
        else:
            message = (f"NoteVault will back up to:\n{folder}\n\nYou are offline, so the notes "
                       "will upload when the connection is back.")
        messagebox.showinfo("Cloud folder", message)
        self.show_cloud()

    # ================================================================ closing

    def on_close(self):
        self.save_now()
        self.db.close()
        self.root.destroy()


def main(data_dir=None):
    global SCALE
    if data_dir is None:
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        data_dir = os.path.join(project_root, "notevault_data")
    if sys.platform == "win32":
        try:  # sharp text on high-resolution screens instead of blurry stretching
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    SCALE = root.winfo_fpixels("1i") / 96
    setup_fonts(root)
    NoteVaultApp(root, data_dir)
    root.mainloop()


if __name__ == "__main__":
    main()
