"""Window for Dolphin Classic Mapper (started by dolphin_classic_mapper.py)."""

from __future__ import annotations

import json
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import dolphin_classic_mapper as core

APP_ID = "DolphinClassicMapper.App"
VERSION = "1.3.1"
HERE = Path(__file__).resolve().parent          # bundled files (icons)
# Saved choices live next to the program; for the .exe that is the .exe's
# folder, not the temporary folder it unpacks into.
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else HERE
SETTINGS = Path(os.environ.get("DCM_SETTINGS") or APP_DIR / "settings.json")

C = dict(bg="#eef1f7", card="#ffffff", line="#d9dfeb", text="#18202f", muted="#5d6678",
         head="#0b214f", head2="#1b4597", sub="#bccbeb", accent="#1f63e0",
         accent_dk="#174fb8", good="#1d8f4e", warn="#b36b00", lit="#ffd84d")

# Classic Controller buttons, grouped for the Buttons tab (3 columns)
COLUMNS = [
    [("Face buttons", [("A", "A"), ("B", "B"), ("X", "X"), ("Y", "Y")]),
     ("Menu", [("+", "Plus"), ("-", "Minus"), ("Home", "Home")])],
    [("Shoulders", [("L", "L"), ("R", "R"), ("ZL", "ZL"), ("ZR", "ZR")]),
     ("D-pad", [("DUp", "Up"), ("DDown", "Down"), ("DLeft", "Left"), ("DRight", "Right")])],
    [("Left stick", [("LSUp", "Up"), ("LSDown", "Down"), ("LSLeft", "Left"),
                     ("LSRight", "Right"), ("L3", "Click")]),
     ("Right stick", [("RSUp", "Up"), ("RSDown", "Down"), ("RSLeft", "Left"),
                      ("RSRight", "Right"), ("R3", "Click")])],
]

SDL_NAMES = ["Button S", "Button E", "Button W", "Button N", "Shoulder L", "Shoulder R",
             "Trigger L", "Trigger R", "Back", "Start", "Guide", "Misc 1", "Thumb L",
             "Thumb R", "Pad N", "Pad S", "Pad W", "Pad E", "Left X-", "Left X+",
             "Left Y+", "Left Y-", "Right X-", "Right X+", "Right Y+", "Right Y-",
             "Paddle 1", "Paddle 2", "Paddle 3", "Paddle 4"]
XINPUT_NAMES = ["Button A", "Button B", "Button X", "Button Y"] + \
    [n for n in SDL_NAMES[4:] if not n.startswith(("Misc", "Paddle"))]
RAW_NAMES = [f"Button {i}" for i in range(16)] + \
    [f"Axis {i}{s}" for i in range(6) for s in "-+"] + [f"Hat 0 {d}" for d in "NESW"]

WHERE = {
    "Button S": "bottom button", "Button E": "right button",
    "Button W": "left button", "Button N": "top button",
    "Shoulder L": "left bumper", "Shoulder R": "right bumper",
    "Trigger L": "left trigger", "Trigger R": "right trigger",
    "Back": "select / minus", "Start": "start / plus",
    "Guide": "home / guide", "Misc 1": "capture / share",
    "Thumb L": "left stick press", "Thumb R": "right stick press",
    "Pad N": "D-pad up", "Pad S": "D-pad down", "Pad W": "D-pad left", "Pad E": "D-pad right",
    "Left X-": "left stick left", "Left X+": "left stick right",
    "Left Y+": "left stick up", "Left Y-": "left stick down",
    "Right X-": "right stick left", "Right X+": "right stick right",
    "Right Y+": "right stick up", "Right Y-": "right stick down",
}
WHERE_XINPUT = dict(WHERE, **{"Button A": "bottom button", "Button B": "right button",
                              "Button X": "left button", "Button Y": "top button"})


NO_PLAYER = "None"
SAME_ON = "Player 1's controls on "   # + Dolphin device of a connected pad

MOTION_MODES = ["Auto: when the controller has a gyro",
                "Always (controller must have a gyro)", "Never: buttons and sticks only"]


def show_expr(expr: str) -> str:
    s = (expr or "").strip()
    if s.startswith("`") and s.endswith("`") and s.count("`") == 2:
        return s[1:-1]
    return s


def to_expr(text: str) -> str:
    s = text.strip()
    if not s or any(c in s for c in "`|&!()"):
        return s
    return f"`{s}`" if " " in s else s

# --------------------------------------------------------------------------
# Reading the real controller (pygame / SDL), for Detect and the live check
# --------------------------------------------------------------------------


class PadReader:
    GC_BUTTONS = {0: "Button S", 1: "Button E", 2: "Button W", 3: "Button N", 4: "Back",
                  5: "Guide", 6: "Start", 7: "Thumb L", 8: "Thumb R", 9: "Shoulder L",
                  10: "Shoulder R", 11: "Pad N", 12: "Pad S", 13: "Pad W", 14: "Pad E",
                  15: "Misc 1", 16: "Paddle 1", 17: "Paddle 2", 18: "Paddle 3", 19: "Paddle 4"}
    XINPUT_FACE = {0: "Button A", 1: "Button B", 2: "Button X", 3: "Button Y"}

    def __init__(self, start: bool = True):
        self.ok, self.error = False, ""
        self._open: dict[tuple, object] = {}
        if not start:
            self.error = "starting"
            return
        try:
            # Positional face buttons (south/east/...) exactly like Dolphin's SDL
            # names, NOT the letters printed on Nintendo pads.
            os.environ["SDL_GAMECONTROLLER_USE_BUTTON_LABELS"] = "0"
            os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
            os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
            import pygame
            from pygame._sdl2 import controller
            pygame.display.init()
            pygame.joystick.init()
            controller.init()
            self.pg, self.ctl = pygame, controller
            self.ok = True
        except Exception as e:  # pygame missing or SDL failed: Detect is off
            self.error = str(e)

    def _pump(self):
        try:
            self.pg.event.get()
        except Exception:
            pass

    def devices(self) -> list[str]:
        """Connected pads as Dolphin names them: SDL/<n>/<name>, n counting pads with that name."""
        if not self.ok:
            return []
        self._pump(); out, count = [], {}
        for i in range(self.pg.joystick.get_count()):
            try:
                name = (self.ctl.Controller(i).name if self.ctl.is_controller(i)
                        else self.pg.joystick.Joystick(i).get_name())
            except Exception:
                continue
            k = count.get(name, 0); count[name] = k + 1
            out.append(f"SDL/{k}/{name}")
        return out

    def find(self, layout: core.Layout):
        """(kind, device object) for the layout's controller, or None."""
        if not self.ok:
            return None
        self._pump()
        parts = layout.device.split("/", 2)
        if len(parts) < 3:
            return None
        backend, idx, name = parts[0], parts[1], parts[2]
        try:
            want = int(idx)
        except ValueError:
            return None
        n = self.pg.joystick.get_count()
        seen = 0
        for i in range(n):
            is_gc = self.ctl.is_controller(i)
            try:
                jname = self.pg.joystick.Joystick(i).get_name()
                gname = self.ctl.Controller(i).name if is_gc else jname
            except Exception:
                continue
            if backend == "SDL":
                if name not in (gname, jname):
                    continue
            elif backend.startswith("XInput"):
                if not is_gc:
                    continue
            else:
                return None
            if seen == want:
                self.last_index = i
                raw = layout.is_raw or not is_gc
                kind = "raw" if raw else ("xinput" if backend.startswith("XInput") else "gc")
                key = (kind, i)
                if key not in self._open:
                    self._open[key] = (self.pg.joystick.Joystick(i) if raw
                                       else self.ctl.Controller(i))
                return kind, self._open[key]
            seen += 1
        return None

    def has_motion(self, layout: core.Layout) -> bool | None:
        """True/False if the pad is plugged in and SDL can tell, else None."""
        found = self.find(layout)
        if not found or found[0] == "raw":
            return None if not found else False
        try:
            import ctypes
            if not hasattr(self, "_sdl"):
                sdl = ctypes.CDLL(os.path.join(os.path.dirname(self.pg.__file__), "SDL2.dll"))
                sdl.SDL_GameControllerOpen.restype = ctypes.c_void_p
                sdl.SDL_GameControllerOpen.argtypes = [ctypes.c_int]
                sdl.SDL_GameControllerHasSensor.argtypes = [ctypes.c_void_p, ctypes.c_int]
                self._sdl = sdl
            gc = self._sdl.SDL_GameControllerOpen(self.last_index)
            if not gc:
                return None
            # SDL_SENSOR_ACCEL = 1, SDL_SENSOR_GYRO = 2
            return bool(self._sdl.SDL_GameControllerHasSensor(gc, 1)
                        and self._sdl.SDL_GameControllerHasSensor(gc, 2))
        except Exception:
            return None

    def snapshot(self, found) -> dict[str, float]:
        kind, dev = found
        self._pump()
        out: dict[str, float] = {}
        try:
            if kind == "raw":
                for i in range(dev.get_numbuttons()):
                    out[f"Button {i}"] = float(dev.get_button(i))
                for i in range(dev.get_numaxes()):
                    v = dev.get_axis(i)
                    out[f"Axis {i}+"], out[f"Axis {i}-"] = max(0.0, v), max(0.0, -v)
                for i in range(dev.get_numhats()):
                    x, y = dev.get_hat(i)
                    out[f"Hat {i} N"], out[f"Hat {i} S"] = float(y > 0), float(y < 0)
                    out[f"Hat {i} E"], out[f"Hat {i} W"] = float(x > 0), float(x < 0)
                return out
            for b, name in self.GC_BUTTONS.items():
                if kind == "xinput":
                    if b >= 15:
                        continue
                    name = self.XINPUT_FACE.get(b, name)
                try:
                    out[name] = float(dev.get_button(b))
                except Exception:
                    pass
            for a, stick in ((0, "Left X"), (1, "Left Y"), (2, "Right X"), (3, "Right Y")):
                v = dev.get_axis(a) / 32767.0
                if "Y" in stick:
                    v = -v  # SDL: down is positive; Dolphin: Y+ is up
                out[stick + "+"], out[stick + "-"] = max(0.0, v), max(0.0, -v)
            out["Trigger L"] = max(0.0, dev.get_axis(4) / 32767.0)
            out["Trigger R"] = max(0.0, dev.get_axis(5) / 32767.0)
        except Exception:
            pass
        return out

# --------------------------------------------------------------------------
# The window
# --------------------------------------------------------------------------


class App:
    def __init__(self, root: tk.Tk, user_dir: Path | None):
        self.root = root
        self.user_dir = user_dir
        self.layouts: list[core.Layout] = []
        self.edits: dict[str, core.Layout] = {}
        self.pad = PadReader(start=False)  # loaded once the window is up
        self.detecting: tuple | None = None
        self.settings = self._load_settings()

        self.scale = root.winfo_fpixels("1i") / 96.0
        root.title("Dolphin Classic Mapper")
        root.configure(bg=C["bg"])
        root.geometry(f"{int(1140 * self.scale)}x{int(790 * self.scale)}")
        root.minsize(int(1060 * self.scale), int(700 * self.scale))
        self._icons()
        self._style()
        self._header()
        self._toolbar()
        self._footer()   # packed before the body so it never gets squeezed off
        self._body()
        root.bind("<Escape>", lambda e: self._cancel_detect())
        root.protocol("WM_DELETE_WINDOW", self._close)

        self.reload()
        root.after(150, self._start_pad)

    def _start_pad(self):
        self.pad = PadReader()
        self._conn_info()
        self.refresh_preview()
        self._live_tick()

    # ---- setup ------------------------------------------------------------

    def _icons(self):
        self.icon_big = None
        png, ico = HERE / "icon.png", HERE / "icon.ico"
        try:
            if ico.exists():
                self.root.iconbitmap(default=str(ico))
            if png.exists():
                full = tk.PhotoImage(file=str(png))
                self.root.iconphoto(True, full)
                self.icon_big = full.subsample(4)
                self._icon_full = full
        except tk.TclError:
            pass

    def _style(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        base = ("Segoe UI", 10)
        self.root.option_add("*Font", base)
        self.root.option_add("*TCombobox*Listbox.font", base)
        s.configure(".", background=C["bg"], foreground=C["text"], font=base,
                    bordercolor=C["line"], lightcolor=C["line"], darkcolor=C["line"])
        s.configure("TFrame", background=C["bg"])
        s.configure("Card.TFrame", background=C["card"])
        s.configure("TLabel", background=C["bg"])
        s.configure("Card.TLabel", background=C["card"])
        s.configure("Muted.TLabel", background=C["bg"], foreground=C["muted"])
        s.configure("CardMuted.TLabel", background=C["card"], foreground=C["muted"])
        s.configure("CardTitle.TLabel", background=C["card"], font=("Segoe UI Semibold", 11))
        s.configure("Section.TLabel", background=C["card"], foreground=C["accent"],
                    font=("Segoe UI Semibold", 9))
        s.configure("Card.TCheckbutton", background=C["card"], font=("Segoe UI Semibold", 10),
                    indicatorbackground="white", indicatorforeground=C["accent"],
                    indicatormargin=(0, 0, 6, 0))
        s.map("Card.TCheckbutton", background=[("active", C["card"])])
        s.configure("CardPlain.TCheckbutton", background=C["card"],
                    indicatorbackground="white", indicatorforeground=C["accent"],
                    indicatormargin=(0, 0, 6, 0))
        s.map("CardPlain.TCheckbutton", background=[("active", C["card"])])
        s.configure("TButton", background=C["card"], padding=(12, 5), relief="flat")
        s.map("TButton", background=[("active", "#e4eaf6"), ("disabled", C["bg"])])
        s.configure("Small.TButton", padding=(8, 1), font=("Segoe UI", 9))
        s.configure("Tiny.TButton", padding=(4, 0), font=("Segoe UI", 9))
        s.configure("Accent.TButton", background=C["accent"], foreground="white",
                    padding=(22, 7), font=("Segoe UI Semibold", 10), bordercolor=C["accent"])
        s.map("Accent.TButton", background=[("active", C["accent_dk"]), ("disabled", "#9fb7e8")])
        s.configure("TNotebook", background=C["bg"], borderwidth=0, tabmargins=(0, 0, 0, 0))
        s.configure("TNotebook.Tab", background=C["bg"], foreground=C["muted"],
                    padding=(18, 8), font=("Segoe UI Semibold", 10), borderwidth=0)
        s.map("TNotebook.Tab", background=[("selected", C["card"])],
              foreground=[("selected", C["accent"])])
        s.configure("TCombobox", fieldbackground="white", padding=3)
        s.configure("TEntry", fieldbackground="white", padding=3)
        s.configure("Status.TLabel", background=C["bg"], foreground=C["muted"])

    def _header(self):
        h = int(86 * self.scale)
        cv = tk.Canvas(self.root, height=h, highlightthickness=0, bd=0, bg=C["head"])
        cv.pack(fill="x")

        def draw(_=None):
            cv.delete("all")
            w = max(cv.winfo_width(), 1)
            a = [int(C["head"][i:i + 2], 16) for i in (1, 3, 5)]
            b = [int(C["head2"][i:i + 2], 16) for i in (1, 3, 5)]
            step = 4
            for x in range(0, w, step):
                t = x / w
                col = "#%02x%02x%02x" % tuple(int(p + (q - p) * t) for p, q in zip(a, b))
                cv.create_rectangle(x, 0, x + step, h, fill=col, outline=col)
            x0 = int(22 * self.scale)
            if self.icon_big:
                cv.create_image(x0, h // 2, image=self.icon_big, anchor="w")
                x0 += self.icon_big.width() + int(16 * self.scale)
            cv.create_text(x0, h // 2 - int(12 * self.scale), anchor="w", fill="white",
                           text="Dolphin Classic Mapper", font=("Segoe UI Semibold", 18))
            cv.create_text(x0, h // 2 + int(16 * self.scale), anchor="w", fill=C["sub"],
                           text="Play Wii Remote games on your Classic Controller layout",
                           font=("Segoe UI", 10))
            cv.create_text(w - int(22 * self.scale), h // 2, anchor="e", fill=C["sub"],
                           text=f"Version {VERSION}", font=("Segoe UI", 9))
        cv.bind("<Configure>", draw)

    def _toolbar(self):
        bar = ttk.Frame(self.root, padding=(18, 10, 18, 4))
        bar.pack(fill="x")
        ttk.Label(bar, text="Dolphin folder", style="Muted.TLabel").pack(side="left")
        self.dir_var = tk.StringVar(value=str(self.user_dir or "not found"))
        ttk.Label(bar, textvariable=self.dir_var).pack(side="left", padx=(8, 8))
        ttk.Button(bar, text="Change…", style="Small.TButton",
                   command=self._browse).pack(side="left")
        ttk.Button(bar, text="Reload", style="Small.TButton",
                   command=self.reload).pack(side="left", padx=6)

    def _body(self):
        wrap = ttk.Frame(self.root, padding=(18, 4, 18, 0))
        wrap.pack(fill="both", expand=True)
        self.nb = ttk.Notebook(wrap)
        self.nb.pack(fill="both", expand=True)
        self.tab_games = ttk.Frame(self.nb, style="Card.TFrame", padding=16)
        self.tab_buttons = ttk.Frame(self.nb, style="Card.TFrame", padding=16)
        self.tab_log = ttk.Frame(self.nb, style="Card.TFrame", padding=16)
        self.nb.add(self.tab_games, text="  Games  ")
        self.nb.add(self.tab_buttons, text="  Controller buttons  ")
        self.nb.add(self.tab_log, text="  Log  ")
        self._games_tab()
        self._buttons_tab()
        self._log_tab()

    def _footer(self):
        bar = ttk.Frame(self.root, padding=(18, 12))
        bar.pack(side="bottom", fill="x")
        self.status = tk.StringVar()
        ttk.Label(bar, textvariable=self.status, style="Status.TLabel").pack(side="left")
        ttk.Button(bar, text="Install", style="Accent.TButton",
                   command=self.do_install).pack(side="right")
        ttk.Button(bar, text="Remove", command=self.do_remove).pack(side="right", padx=8)

    # ---- Games tab --------------------------------------------------------

    def _games_tab(self):
        t = self.tab_games
        t.columnconfigure(1, weight=1)
        t.rowconfigure(0, weight=1)
        # Left side scrolls, so a long game list never pushes settings off screen
        holder = ttk.Frame(t, style="Card.TFrame")
        holder.grid(row=0, column=0, sticky="nsw", padx=(0, 18))
        holder.rowconfigure(0, weight=1)
        canvas = tk.Canvas(holder, bg=C["card"], highlightthickness=0, bd=0)
        bar = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        canvas.grid(row=0, column=0, sticky="ns")
        left = ttk.Frame(canvas, style="Card.TFrame")
        canvas.create_window((0, 0), window=left, anchor="nw")

        def fit(_=None):
            canvas.configure(width=left.winfo_reqwidth(),
                             scrollregion=(0, 0, left.winfo_reqwidth(), left.winfo_reqheight()))
            if left.winfo_reqheight() > canvas.winfo_height() > 1:
                bar.grid(row=0, column=1, sticky="ns")
            else:
                bar.grid_remove()
                canvas.yview_moveto(0)
        left.bind("<Configure>", fit)
        canvas.bind("<Configure>", fit)

        def wheel(e):
            if bar.winfo_ismapped():
                canvas.yview_scroll(int(-e.delta / 120), "units")
        holder.bind("<Enter>", lambda e: self.root.bind_all("<MouseWheel>", wheel))
        holder.bind("<Leave>", lambda e: self.root.unbind_all("<MouseWheel>"))

        ttk.Label(left, text="GAMES", style="Section.TLabel").pack(anchor="w")
        chosen = set(self.settings.get("games", ["galaxy", "galaxy2", "nsmbw"]))
        self.game_vars = {}
        glist = ttk.Frame(left, style="Card.TFrame")
        glist.pack(anchor="w", fill="x")
        half = (len(core.GAMES) + 1) // 2
        for i, g in enumerate(core.GAMES):
            v = tk.BooleanVar(value=g.key in chosen)
            self.game_vars[g.key] = v
            cell = ttk.Frame(glist, style="Card.TFrame")
            cell.grid(row=i % half, column=i // half, sticky="nw", padx=(0, 16), pady=(6, 0))
            ttk.Checkbutton(cell, text=g.title, variable=v, style="Card.TCheckbutton",
                            command=self._games_changed).pack(anchor="w")
            ttk.Label(cell, text=g.blurb, style="CardMuted.TLabel",
                      wraplength=int(310 * self.scale), justify="left").pack(
                anchor="w", padx=(22, 0))

        ttk.Label(left, text="PLAYERS", style="Section.TLabel").pack(anchor="w", pady=(20, 4))
        grid = ttk.Frame(left, style="Card.TFrame")
        grid.pack(anchor="w", fill="x")
        self.player_vars = {n: tk.StringVar() for n in (1, 2, 3, 4)}
        self.p1_var = self.player_vars[1]
        self.player_combos = {}
        for n in (1, 2, 3, 4):
            ttk.Label(grid, text=f"Player {n}", style="Card.TLabel").grid(
                row=n - 1, column=0, sticky="w", pady=3)
            cb = ttk.Combobox(grid, textvariable=self.player_vars[n], state="readonly",
                              width=46)
            cb.grid(row=n - 1, column=1, sticky="w", padx=8)
            cb.bind("<<ComboboxSelected>>", lambda e: self.refresh_preview())
            self.player_combos[n] = cb
        self.p1_combo = self.player_combos[1]
        ttk.Label(grid, text="Players 2-4 get the same controls as player 1 on their own "
                  "controller, in games that have co-op. Pick \"Player 1's controls on\" a "
                  "connected pad, or a layout; two players never share one controller.", style="CardMuted.TLabel",
                  wraplength=int(560 * self.scale), justify="left").grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(2, 0))

        ttk.Label(left, text="MOTION CONTROLS", style="Section.TLabel").pack(
            anchor="w", pady=(16, 4))
        mot = ttk.Frame(left, style="Card.TFrame")
        mot.pack(anchor="w", fill="x")
        self.motion_var = tk.StringVar(value=self.settings.get("motion", MOTION_MODES[0]))
        if self.motion_var.get() not in MOTION_MODES:
            self.motion_var.set(MOTION_MODES[0])
        ttk.Label(mot, text="Shake, tilt and aim", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", pady=3)
        mc = ttk.Combobox(mot, textvariable=self.motion_var, values=MOTION_MODES,
                          state="readonly", width=34)
        mc.grid(row=0, column=1, sticky="w", padx=8)
        mc.bind("<<ComboboxSelected>>", lambda e: self.refresh_preview())
        ttk.Label(mot, text="The pointer always stays on the right stick.",
                  style="CardMuted.TLabel").grid(row=1, column=0, columnspan=2,
                                                 sticky="w", pady=(2, 0))
        self.motion_info = tk.StringVar()
        ttk.Label(mot, textvariable=self.motion_info, style="CardMuted.TLabel").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(2, 0))


        right = ttk.Frame(t, style="Card.TFrame")
        right.grid(row=0, column=1, sticky="nsew")
        ttk.Label(right, text="CONTROLS", style="Section.TLabel").pack(anchor="w")
        self.preview = tk.Text(right, wrap="word", relief="flat", bd=0, bg="#f7f9fd",
                               padx=14, pady=10, font=("Segoe UI", 10), cursor="arrow",
                               highlightthickness=1, highlightbackground=C["line"])
        self.preview.pack(fill="both", expand=True, pady=(6, 0))
        self.preview.tag_configure("h", font=("Segoe UI Semibold", 12), spacing1=10, spacing3=4)
        self.preview.tag_configure("who", foreground=C["muted"], font=("Segoe UI", 9))
        self.preview.tag_configure("btn", foreground=C["accent"], font=("Segoe UI Semibold", 10))
        self.preview.tag_configure("note", foreground=C["muted"], font=("Segoe UI", 9, "italic"),
                                   lmargin1=0, spacing1=4)
        tab = int(170 * self.scale)
        self.preview.configure(tabs=(tab,))
        self.preview.tag_configure("row", lmargin2=tab)

    def _games_changed(self):
        self.refresh_preview()

    def motion_for(self, layout: core.Layout | None) -> bool:
        if layout is None:
            return False
        mode = MOTION_MODES.index(self.motion_var.get()) if self.motion_var.get() in MOTION_MODES else 0
        if mode == 2:
            return False
        if layout.is_raw or layout.backend not in ("SDL", "DSUClient"):
            return False
        if mode == 1:
            return True
        live = self.pad.has_motion(layout) if self.pad.ok else None
        return core.motion_capable_by_name(layout) if live is None else live

    def _motion_text(self, layout: core.Layout | None) -> str:
        if layout is None:
            return ""
        name = layout.device.split("/", 2)[-1]
        return f"{name}: {'motion on' if self.motion_for(layout) else 'no motion, buttons and sticks'}"

    def chosen_games(self) -> list[core.Game]:
        return [g for g in core.GAMES if self.game_vars[g.key].get()]

    def refresh_preview(self):
        if hasattr(self, "motion_info"):
            self.motion_info.set(self._motion_text(self._layout_by_label(self.p1_var.get())))
        p = self.preview
        p.configure(state="normal")
        p.delete("1.0", "end")
        if not self.layouts:
            p.insert("end", "No Classic Controller layout found.\n", "h")
            p.insert("end", "In Dolphin, open Controllers > Wii Remote 1 > Configure, set "
                     "Extension to Classic and map it to your pad. Then press Reload.\n")
        for g in self.chosen_games():
            p.insert("end", g.title + "\n", "h")
            p1 = self._layout_by_label(self.p1_var.get())
            motion, gyro = self.motion_for(p1) and g.motion_ok, False
            seats = [n for n in (1, 2, 3, 4) if n <= g.players and
                     (n == 1 or self.player_vars[n].get() != NO_PLAYER)]
            who = []
            for n in seats:
                lay = self._layout_by_label(self.player_vars[n].get())
                name = lay.device.split("/", 2)[-1] if lay else "?"
                mot = " (motion)" if lay and g.motion_ok and self.motion_for(lay) else ""
                who.append(f"P{n} {name}{mot}")
            cap = "1 player" if g.players == 1 else f"up to {g.players} players"
            p.insert("end", f"{cap}: " + ", ".join(who) + "\n", "who")
            for btn, action in core.game_sheet(g, motion, gyro):
                p.insert("end", btn, ("btn", "row"))
                p.insert("end", f"\t{action}\n", "row")
            if g.note:
                p.insert("end", g.note + "\n", "note")
        p.configure(state="disabled")

    # ---- Buttons tab ------------------------------------------------------

    def _buttons_tab(self):
        t = self.tab_buttons
        top = ttk.Frame(t, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="Layout", style="Card.TLabel").pack(side="left")
        self.edit_var = tk.StringVar()
        self.edit_combo = ttk.Combobox(top, textvariable=self.edit_var, state="readonly", width=52)
        self.edit_combo.pack(side="left", padx=8)
        self.edit_combo.bind("<<ComboboxSelected>>", lambda e: self.load_editor())
        self.conn_var = tk.StringVar()
        self.conn_lbl = ttk.Label(top, textvariable=self.conn_var, style="CardMuted.TLabel")
        self.conn_lbl.pack(side="left", padx=8)

        info = ttk.Frame(t, style="Card.TFrame")
        info.pack(fill="x", pady=(10, 6))
        self.face_var = tk.StringVar()
        self.face_lbl = tk.Label(info, textvariable=self.face_var, bg=C["card"],
                                 font=("Segoe UI Semibold", 10), anchor="w")
        self.face_lbl.pack(side="left")
        ttk.Button(info, text="Save as Dolphin profile…", style="Small.TButton",
                   command=self.save_profile).pack(side="right")
        ttk.Button(info, text="Undo changes", style="Small.TButton",
                   command=self.revert_layout).pack(side="right", padx=6)
        ttk.Button(info, text="Xbox positions (A bottom)", style="Small.TButton",
                   command=lambda: self.apply_preset("xbox")).pack(side="right", padx=6)
        ttk.Button(info, text="Nintendo positions (A right)", style="Small.TButton",
                   command=lambda: self.apply_preset("nintendo")).pack(side="right")

        ttk.Label(t, text="Each Classic Controller button and the input on your pad it comes "
                  "from. Press buttons on your pad to see which one lights up, or use Detect "
                  "to set a button by pressing it.", style="CardMuted.TLabel",
                  wraplength=int(980 * self.scale), justify="left").pack(anchor="w", pady=(0, 8))

        grid = ttk.Frame(t, style="Card.TFrame")
        grid.pack(fill="both", expand=True)
        self.rows = {}
        for ci, column in enumerate(COLUMNS):
            col = ttk.Frame(grid, style="Card.TFrame")
            col.grid(row=0, column=ci, sticky="nw", padx=(0, 18))
            r = 0
            for title, items in column:
                ttk.Label(col, text=title.upper(), style="Section.TLabel").grid(
                    row=r, column=0, columnspan=4, sticky="w", pady=(8 if r else 0, 2))
                r += 1
                for key, label in items:
                    badge = tk.Label(col, text=label, width=6, bg="#e8eefb", fg=C["text"],
                                     font=("Segoe UI Semibold", 9), padx=4, pady=2)
                    badge.grid(row=r, column=0, sticky="w", pady=2)
                    var = tk.StringVar()
                    combo = ttk.Combobox(col, textvariable=var, width=11)
                    combo.grid(row=r, column=1, padx=5)
                    combo.bind("<<ComboboxSelected>>", lambda e, k=key: self.row_changed(k))
                    combo.bind("<FocusOut>", lambda e, k=key: self.row_changed(k))
                    combo.bind("<Return>", lambda e, k=key: self.row_changed(k))
                    hint = ttk.Label(col, text="", style="CardMuted.TLabel", width=15)
                    hint.grid(row=r, column=2, sticky="w")
                    ttk.Button(col, text="Detect", style="Tiny.TButton", width=6,
                               command=lambda k=key: self.start_detect(k)).grid(row=r, column=3)
                    self.rows[key] = dict(var=var, combo=combo, badge=badge, hint=hint)
                    r += 1

    def current_edit(self) -> core.Layout | None:
        return self._layout_by_label(self.edit_var.get())

    def _layout_by_label(self, label: str) -> core.Layout | None:
        if label.startswith(SAME_ON):
            p1 = self._layout_by_label(self.p1_var.get())
            return core.on_device(p1, label[len(SAME_ON):], label) if p1 else None
        if label in self.edits:
            return self.edits[label]
        return next((l for l in self.layouts if l.label == label), None)

    def _editable(self) -> core.Layout | None:
        lay = self.current_edit()
        if lay is None:
            return None
        if lay.label not in self.edits:
            self.edits[lay.label] = lay.copy()
        return self.edits[lay.label]

    def load_editor(self):
        lay = self.current_edit()
        names = SDL_NAMES
        if lay is not None:
            if lay.is_raw:
                names = RAW_NAMES
            elif lay.backend.startswith("XInput"):
                names = XINPUT_NAMES
        for key, row in self.rows.items():
            row["combo"]["values"] = names
            val = show_expr(lay.inputs.get(key, "")) if lay else ""
            row["var"].set(val)
            self._hint(key, lay)
        self._face_info()
        self._conn_info()

    def _hint(self, key, lay):
        row = self.rows[key]
        val = row["var"].get()
        where = WHERE_XINPUT if lay and lay.backend.startswith("XInput") else WHERE
        text = where.get(val, "")
        if lay and key in lay.guessed:
            text = (text + " (guess)").strip()
        if not val:
            text = "not set"
        row["hint"].configure(text=text)

    def row_changed(self, key):
        lay = self._editable()
        if lay is None:
            return
        val = to_expr(self.rows[key]["var"].get())
        if lay.inputs.get(key, "") == val:
            return
        if val:
            lay.inputs[key] = val
        else:
            lay.inputs.pop(key, None)
        lay.guessed.discard(key)
        self._hint(key, lay)
        self._face_info()
        self._save_settings()
        self.refresh_preview()

    def _face_info(self):
        lay = self.current_edit()
        if lay is None:
            self.face_var.set("")
            return
        style = core.face_style(lay)
        a = WHERE.get(show_expr(lay.inputs.get("A", "")), show_expr(lay.inputs.get("A", "")))
        if style == "nintendo":
            self.face_var.set("✓  Nintendo positions: A is the right face button")
            self.face_lbl.configure(fg=C["good"])
        elif style == "xbox":
            self.face_var.set("⚠  Xbox positions: A is the bottom face button")
            self.face_lbl.configure(fg=C["warn"])
        else:
            self.face_var.set(f"Custom: A is {a or 'not set'}")
            self.face_lbl.configure(fg=C["text"])
        edited = lay.label in self.edits and self._differs(lay)
        if edited:
            self.face_var.set(self.face_var.get() + "    •  edited (used when you Install)")

    def _differs(self, lay) -> bool:
        orig = next((l for l in self.layouts if l.label == lay.label), None)
        return orig is not None and orig.inputs != lay.inputs

    def _conn_info(self):
        lay = self.current_edit()
        if not self.pad.ok:
            self.conn_var.set("Checking for controllers…" if self.pad.error == "starting"
                              else "Live check off (pygame not available)")
            return
        if lay and self.pad.find(lay):
            self.conn_var.set("●  Controller connected")
            self.conn_lbl.configure(foreground=C["good"])
        else:
            self.conn_var.set("○  Controller not connected")
            self.conn_lbl.configure(foreground=C["muted"])

    def apply_preset(self, style):
        lay = self._editable()
        if lay is None:
            return
        if lay.is_raw or lay.backend not in core.BACKEND_DEFAULTS:
            messagebox.showinfo(
                "Dolphin Classic Mapper",
                "This controller shows up with numbered buttons, so there is no standard "
                "layout to apply. Use Detect on each button instead.")
            return
        lay.inputs.update(core.face_preset(lay.backend, style))
        lay.guessed.clear()
        lay.missing = [k for k in core.CLASSIC_KEYS if k not in lay.inputs]
        self.load_editor()
        self._save_settings()

    def revert_layout(self):
        lay = self.current_edit()
        if lay and lay.label in self.edits:
            del self.edits[lay.label]
            self.load_editor()
            self._save_settings()
            self.refresh_preview()

    def save_profile(self):
        lay = self.current_edit()
        if lay is None or not self.user_dir:
            return
        name = simpledialog.askstring(
            "Save as Dolphin profile",
            "Profile name (it also shows up in Dolphin's Wii Remote profiles):",
            initialvalue="My Classic Layout", parent=self.root)
        if not name:
            return
        name = "".join(c for c in name if c not in '\\/:*?"<>|').strip()
        path = self.user_dir / "Config" / "Profiles" / "Wiimote" / f"{name}.ini"
        if path.exists() and not messagebox.askyesno(
                "Dolphin Classic Mapper", f"A profile called '{name}' exists. Replace it?"):
            return
        core.save_layout(self.user_dir, name, lay)
        self.edits.pop(lay.label, None)
        self.reload(select=f"Profile '{name}' ({lay.device})")
        self.status.set(f"Saved profile '{name}'")

    # ---- detect + live check ---------------------------------------------

    def start_detect(self, key):
        lay = self.current_edit()
        if lay is None:
            return
        found = self.pad.find(lay) if self.pad.ok else None
        if not found:
            msg = ("Plug in the controller for this layout first." if self.pad.ok else
                   "Detect needs pygame (pip install pygame).")
            messagebox.showinfo("Dolphin Classic Mapper", msg)
            return
        self._cancel_detect()
        base = self.pad.snapshot(found)
        self.detecting = (key, found, base, 0)
        row = self.rows[key]
        row["badge"].configure(bg=C["accent"], fg="white")
        row["hint"].configure(text="press it now… (Esc)")
        self.status.set(f"Press the button or push the stick you want as Classic {key}")
        self.root.after(30, self._detect_tick)

    def _detect_tick(self):
        if not self.detecting:
            return
        key, found, base, n = self.detecting
        snap = self.pad.snapshot(found)
        best, best_v = None, 0.6
        for name, v in snap.items():
            if v > best_v and base.get(name, 0.0) < 0.35:
                best, best_v = name, v
        if best:
            self._cancel_detect()
            self.rows[key]["var"].set(best)
            self.row_changed(key)
            self.status.set(f"Classic {key} = {best}")
            return
        if n > 300:  # ~9 s
            self._cancel_detect()
            self.status.set("Detect timed out")
            return
        self.detecting = (key, found, base, n + 1)
        self.root.after(30, self._detect_tick)

    def _cancel_detect(self):
        if self.detecting:
            key = self.detecting[0]
            self.detecting = None
            self.rows[key]["badge"].configure(bg="#e8eefb", fg=C["text"])
            self._hint(key, self.current_edit())

    def _live_tick(self):
        try:
            if (self.pad.ok and not self.detecting
                    and self.nb.select() == str(self.tab_buttons)):
                lay = self.current_edit()
                found = self.pad.find(lay) if lay else None
                snap = self.pad.snapshot(found) if found else {}
                for key, row in self.rows.items():
                    name = row["var"].get()
                    on = snap.get(name, 0.0) > 0.5
                    row["badge"].configure(bg=C["lit"] if on else "#e8eefb")
        finally:
            self.root.after(60, self._live_tick)

    # ---- data -------------------------------------------------------------

    def _browse(self):
        d = filedialog.askdirectory(initialdir=str(self.user_dir or Path.home()))
        if d:
            self.user_dir = Path(d)
            self.dir_var.set(d)
            self.reload()

    def reload(self, select: str | None = None):
        ok = self.user_dir and (self.user_dir / "Config").is_dir()
        self.layouts = core.find_layouts(self.user_dir) if ok else []
        self._restore_edits()
        labels = [l.label for l in self.layouts]
        for combo, var, key, fallback in (
                (self.p1_combo, self.p1_var, "p1", 0),
                (self.edit_combo, self.edit_var, "edit", 0)):
            combo["values"] = labels
            want = select if (select and key == "edit") else self.settings.get(key)
            if want in labels:
                var.set(want)
            elif labels:
                var.set(labels[min(fallback, len(labels) - 1)])
            else:
                var.set("")
        same = [SAME_ON + d for d in self.pad.devices()] if self.pad.ok else []
        for n in (2, 3, 4):
            want = self.settings.get(f"p{n}", NO_PLAYER)
            if want.startswith(SAME_ON) and want not in same:
                same.append(want)          # saved choice for a pad that is unplugged right now
            self.player_combos[n]["values"] = [NO_PLAYER] + same + labels
            self.player_vars[n].set(want if want in same + labels else NO_PLAYER)
        self._games_changed()
        self.load_editor()
        n = len(self.layouts)
        self.status.set(f"Found {n} Classic Controller layout{'s' if n != 1 else ''}"
                        if ok else "Dolphin folder not found: use Change…")

    def _load_settings(self) -> dict:
        try:
            return json.loads(SETTINGS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _restore_edits(self):
        self.edits = {}
        for label, data in self.settings.get("edits", {}).items():
            orig = next((l for l in self.layouts if l.label == label), None)
            if orig:
                lay = orig.copy()
                lay.inputs = dict(data.get("inputs", {}))
                lay.guessed = set()
                lay.missing = [k for k in core.CLASSIC_KEYS if k not in lay.inputs]
                self.edits[label] = lay

    def _save_settings(self):
        self.settings.update(
            games=[g.key for g in self.chosen_games()],
            p1=self.p1_var.get(), p2=self.player_vars[2].get(),
            p3=self.player_vars[3].get(), p4=self.player_vars[4].get(),
            edit=self.edit_var.get(),
            motion=self.motion_var.get(),
            edits={k: {"inputs": v.inputs} for k, v in self.edits.items() if self._differs(v)})
        try:
            SETTINGS.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _close(self):
        self._save_settings()
        self.root.destroy()

    # ---- actions ----------------------------------------------------------

    def _log(self, msg=""):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _log_tab(self):
        self.log = tk.Text(self.tab_log, wrap="word", relief="flat", bd=0, bg="#f7f9fd",
                           padx=14, pady=10, font=("Consolas", 10), state="disabled",
                           highlightthickness=1, highlightbackground=C["line"])
        self.log.pack(fill="both", expand=True)

    def _clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def do_install(self):
        games = self.chosen_games()
        p1 = self._layout_by_label(self.p1_var.get())
        if not games or not p1 or not self.user_dir:
            messagebox.showinfo("Dolphin Classic Mapper",
                                "Pick at least one game and a controller layout first.")
            return
        self._clear_log()
        self.nb.select(self.tab_log)
        try:
            others = {n: self._layout_by_label(self.player_vars[n].get())
                      for n in (2, 3, 4) if self.player_vars[n].get() != NO_PLAYER}
            core.install(self.user_dir, p1, games, player_layouts=others,
                         log=self._log, motion_for=self.motion_for)
        except OSError as e:
            messagebox.showerror("Dolphin Classic Mapper", str(e))
            self.status.set("Install failed")
            return
        self._log("\nDone. If Dolphin's controller window is open, close it, then start "
                  "the game: the profiles load by themselves.")
        self.status.set("✓  Installed. Start the game in Dolphin.")
        self._save_settings()

    def do_remove(self):
        games = self.chosen_games()
        if not games or not self.user_dir:
            return
        if not messagebox.askyesno(
                "Dolphin Classic Mapper",
                "Remove the mapper's profiles and auto-load settings for the ticked games?"):
            return
        self._clear_log()
        self.nb.select(self.tab_log)
        core.uninstall(self.user_dir, games, log=self._log)
        self._log("Removed.")
        self.status.set("Removed")


def run(user_dir: Path | None) -> None:
    if sys.platform == "win32":
        import ctypes
        try:  # own taskbar button + icon instead of Python's
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass
        try:  # sharp text on scaled displays
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    App(root, user_dir)
    root.mainloop()
