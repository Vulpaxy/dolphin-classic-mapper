"""
Dolphin Classic Mapper
======================

Super Mario Galaxy, Super Mario Galaxy 2 and New Super Mario Bros. Wii have no
Classic Controller support, so they want a Wii Remote + Nunchuk with pointing,
shaking and tilting. This tool reads the Classic Controller layout you already
set up in Dolphin and turns it into a tuned Wii Remote + Nunchuk profile for
each game:

  * buttons go where a Classic Controller player expects them
  * shake (spin) is a button, the right stick moves the pointer
  * tilt is on a stick (behind a modifier for Galaxy)

It also writes a per-game setting so Dolphin loads the right profile by itself
when you boot that game. Everything else stays as it was.

Run with no arguments for the window, or see --help for the command line.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

PROFILE_PREFIX = "Classic Mapper - "

# --------------------------------------------------------------------------
# Logical inputs: the Classic Controller, named as Dolphin names its inputs.
# --------------------------------------------------------------------------

# logical name -> key in Dolphin's Classic extension
CLASSIC_KEYS = {
    "A": "Classic/Buttons/A", "B": "Classic/Buttons/B",
    "X": "Classic/Buttons/X", "Y": "Classic/Buttons/Y",
    "ZL": "Classic/Buttons/ZL", "ZR": "Classic/Buttons/ZR",
    "-": "Classic/Buttons/-", "+": "Classic/Buttons/+",
    "Home": "Classic/Buttons/Home",
    "L": "Classic/Triggers/L", "R": "Classic/Triggers/R",
    "DUp": "Classic/D-Pad/Up", "DDown": "Classic/D-Pad/Down",
    "DLeft": "Classic/D-Pad/Left", "DRight": "Classic/D-Pad/Right",
    "LSUp": "Classic/Left Stick/Up", "LSDown": "Classic/Left Stick/Down",
    "LSLeft": "Classic/Left Stick/Left", "LSRight": "Classic/Left Stick/Right",
    "RSUp": "Classic/Right Stick/Up", "RSDown": "Classic/Right Stick/Down",
    "RSLeft": "Classic/Right Stick/Left", "RSRight": "Classic/Right Stick/Right",
    # Stick clicks are not Classic buttons, but people often bind the stick
    # modifier to them, so use that when it is there.
    "L3": "Classic/Left Stick/Modifier", "R3": "Classic/Right Stick/Modifier",
}

# Fallbacks when a layout leaves something out, by Dolphin input backend.
# Classic letters follow Nintendo positions: A right, B bottom, X top, Y left.
_SDL = {
    "A": "`Button E`", "B": "`Button S`", "X": "`Button N`", "Y": "`Button W`",
    "ZL": "`Trigger L`", "ZR": "`Trigger R`", "L": "`Shoulder L`", "R": "`Shoulder R`",
    "-": "Back", "+": "Start", "Home": "Guide",
    "DUp": "`Pad N`", "DDown": "`Pad S`", "DLeft": "`Pad W`", "DRight": "`Pad E`",
    "LSUp": "`Left Y+`", "LSDown": "`Left Y-`", "LSLeft": "`Left X-`", "LSRight": "`Left X+`",
    "RSUp": "`Right Y+`", "RSDown": "`Right Y-`", "RSLeft": "`Right X-`", "RSRight": "`Right X+`",
    "L3": "`Thumb L`", "R3": "`Thumb R`",
}
_XINPUT = dict(_SDL, **{
    "A": "`Button B`", "B": "`Button A`", "X": "`Button Y`", "Y": "`Button X`",
})
BACKEND_DEFAULTS = {"SDL": _SDL, "XInput": _XINPUT, "XInput2": _XINPUT}

BUTTON_LABELS = {
    "A": "A", "B": "B", "X": "X", "Y": "Y", "ZL": "ZL", "ZR": "ZR", "L": "L", "R": "R",
    "-": "Minus", "+": "Plus", "Home": "Home", "L3": "Left stick click",
    "R3": "Right stick click",
}

# --------------------------------------------------------------------------
# Game presets
# --------------------------------------------------------------------------
# Each binding is a tiny expression over logical inputs:
#   "A | B"         either button
#   "LSUp & !ZR"    left stick up while ZR is NOT held
# Shorthand groups expand to four directions:
#   "@LS" / "@RS" / "@DPAD"  -> Up/Down/Left/Right


@dataclass
class Game:
    key: str
    title: str
    id_prefixes: list[str]          # 3-letter IDs: cover every region
    bindings: dict[str, str]
    options: dict[str, str] = field(default_factory=dict)
    cheat_sheet: list[tuple[str, str]] = field(default_factory=list)
    note: str = ""
    players: int = 1                # most players the game takes (Wii Remotes 1..n)
    blurb: str = ""                 # one line for the window
    # With motion controls on: binding changes (None removes one) and controls list
    motion_bindings: dict[str, str | None] = field(default_factory=dict)
    motion_sheet: list[tuple[str, str]] = field(default_factory=list)
    gyro_aim: bool = False          # pointer can follow where the controller points
    motion_ok: bool = True          # False for sideways games (pad orientation differs)


# Real motion: the pad's accelerometer and gyroscope drive the Wii Remote's.
# "=" marks a literal Dolphin input name (not a Classic button).
IMU_BINDINGS = {
    **{f"IMUAccelerometer/{d}": f"=`Accel {d}`"
       for d in ("Up", "Down", "Left", "Right", "Forward", "Backward")},
    **{f"IMUGyroscope/{d}": f"=`Gyro {d}`"
       for d in ("Pitch Up", "Pitch Down", "Roll Left", "Roll Right", "Yaw Left", "Yaw Right")},
}

# Pads whose names say they have a gyro + accelerometer (used when the pad is not
# plugged in to ask SDL directly).
MOTION_NAME_HINTS = ("pro controller", "joy-con", "joycon", "dualsense", "dualshock 4",
                     "ps4 controller", "ps5 controller", "wireless controller", "switch 2",
                     "steam controller", "steam deck", "nso ", "gamecube controller (nso)")


def motion_capable_by_name(layout: "Layout") -> bool:
    if layout.backend not in ("SDL", "DSUClient") or layout.is_raw:
        return False
    if layout.backend == "DSUClient":
        return True
    name = layout.device.split("/", 2)[-1].lower()
    return any(h in name for h in MOTION_NAME_HINTS)


def _stick(target: str, source: str, extra: str = "") -> dict[str, str]:
    """Bind a 4-way control group (stick, D-pad, tilt) to a 4-way source."""
    dirs = {"Up": "Up", "Down": "Down", "Left": "Left", "Right": "Right"}
    if target.startswith("Tilt"):
        dirs = {"Forward": "Up", "Backward": "Down", "Left": "Left", "Right": "Right"}
    out = {}
    for tdir, sdir in dirs.items():
        parts = [f"{src}{sdir}{extra}" for src in source.split("+")]
        out[f"{target}/{tdir}"] = " | ".join(parts)
    return out


GALAXY_BINDINGS = {
    "Buttons/A": "A | B",                 # jump
    "Buttons/B": "X | R",                 # shoot Star Bits / grab / Yoshi tongue
    "Shake/X": "Y", "Shake/Y": "Y", "Shake/Z": "Y",   # spin
    "Nunchuk/Buttons/Z": "ZL",            # crouch, ground pound, long jump
    "Nunchuk/Buttons/C": "L",             # recentre camera
    "Buttons/-": "-", "Buttons/+": "+", "Buttons/Home": "Home",
    "IR/Recenter": "R3",
    **_stick("D-Pad", "D"),
    **_stick("Nunchuk/Stick", "LS", " & !ZR"),   # hold ZR: left stick tilts instead
    **_stick("Tilt", "LS", " & ZR"),
    **_stick("IR", "RS"),                 # right stick moves the pointer
}
GALAXY_OPTIONS = {
    "Extension": "Nunchuk",
    "IR/Relative Input": "True",          # pointer stays where you leave it
    "IR/Auto-Hide": "False",
}
GALAXY_SHEET = [
    ("Left stick", "Move"),
    ("A or B", "Jump"),
    ("Y", "Spin"),
    ("ZL", "Crouch / ground pound (ZL + B = long jump)"),
    ("Right stick", "Move the pointer (Star Bits, Pull Stars)"),
    ("X or R", "Shoot Star Bits / grab (Wii B)"),
    ("Right stick click", "Re-centre the pointer"),
    ("L", "Recentre camera (Nunchuk C)"),
    ("D-pad", "Wii D-pad (camera, first person)"),
    ("Hold ZR + left stick", "Tilt the Wii Remote (Star Ball, Manta, Fluzzard)"),
    ("Plus / Minus / Home", "Same as the Wii Remote"),
]
GALAXY_MOTION_BINDINGS = {
    **{k: None for k in _stick("Tilt", "LS")},          # tilt for real instead
    **_stick("Nunchuk/Stick", "LS"),                    # ZR no longer a modifier
}
GALAXY_MOTION_SHEET = [
    ("Left stick", "Move"),
    ("A or B", "Jump"),
    ("Y, or shake the pad", "Spin"),
    ("ZL", "Crouch / ground pound (ZL + B = long jump)"),
    ("Right stick", "Move the pointer (Star Bits, Pull Stars)"),
    ("X or R", "Shoot Star Bits / grab (Wii B)"),
    ("Right stick click", "Re-centre the pointer"),
    ("L", "Recentre camera (Nunchuk C)"),
    ("D-pad", "Wii D-pad (camera, first person)"),
    ("Tilt the pad", "Tilt the Wii Remote (Star Ball, Manta, Fluzzard)"),
    ("Plus / Minus / Home", "Same as the Wii Remote"),
]

GAMES = [
    Game(
        key="galaxy", players=2, title="Super Mario Galaxy", id_prefixes=["RMG"],
        bindings=GALAXY_BINDINGS, options=GALAXY_OPTIONS, cheat_sheet=GALAXY_SHEET,
        motion_bindings=GALAXY_MOTION_BINDINGS, motion_sheet=GALAXY_MOTION_SHEET,
        note="If a tilt level rolls the wrong way, swap Tilt Forward/Backward in "
             "Dolphin's controller window for this profile.",
        blurb="Wii Remote + Nunchuk, pointer on the right stick",
    ),
    Game(
        key="galaxy2", players=2, title="Super Mario Galaxy 2", id_prefixes=["SB4"],
        bindings=GALAXY_BINDINGS, options=GALAXY_OPTIONS, cheat_sheet=GALAXY_SHEET,
        motion_bindings=GALAXY_MOTION_BINDINGS, motion_sheet=GALAXY_MOTION_SHEET,
        note="Yoshi's tongue is X or R while aiming with the right stick.",
        blurb="Same layout as Galaxy, Yoshi's tongue on X / R",
    ),
    Game(
        key="nsmbw", players=4, title="New Super Mario Bros. Wii", id_prefixes=["SMN"],
        bindings={
            "Buttons/A": "A | B",                       # jump / swim
            "Buttons/B": "X | Y",                       # run / fireball / carry
            "Shake/X": "L | R | ZR", "Shake/Y": "L | R | ZR", "Shake/Z": "L | R | ZR",
            "Nunchuk/Buttons/Z": "ZL",
            "Buttons/-": "-", "Buttons/+": "+", "Buttons/Home": "Home",
            # Move with the left stick or the D-pad
            **_stick("Nunchuk/Stick", "LS+D"),
            # Right stick tilts (tilting platforms, bolt lifts, Mini mushroom boats)
            **_stick("Tilt", "RS"),
        },
        options={"Extension": "Nunchuk"},
        cheat_sheet=[
            ("Left stick or D-pad", "Move"),
            ("A or B", "Jump / swim"),
            ("X or Y", "Run, fireball, hold to carry (Wii B)"),
            ("L, R or ZR", "Spin jump, propeller, shake (pick up, bubble)"),
            ("Right stick", "Tilt the Wii Remote"),
            ("Plus / Minus / Home", "Same as the Wii Remote"),
        ],
        motion_bindings={k: None for k in _stick("Tilt", "RS")},
        motion_sheet=[
            ("Left stick or D-pad", "Move"),
            ("A or B", "Jump / swim"),
            ("X or Y", "Run, fireball, hold to carry (Wii B)"),
            ("L, R, ZR, or shake", "Spin jump, propeller, shake (pick up, bubble)"),
            ("Tilt the pad", "Tilt the Wii Remote (platforms, bolt lifts)"),
            ("Plus / Minus / Home", "Same as the Wii Remote"),
        ],
        note="Uses the game's Wii Remote + Nunchuk mode, so leave any Classic "
             "Controller Gecko code for this game turned off.",
        blurb="Nunchuk mode: run on X / Y, spin on the shoulders, tilt by motion or stick",
    ),
    Game(
        key="dkcr", players=2, title="Donkey Kong Country Returns", id_prefixes=["SF8"],
        bindings={
            "Buttons/A": "A | B",                       # jump
            "Buttons/B": "X | Y",                       # grab / hold barrels
            "Nunchuk/Buttons/Z": "ZL",                  # grab too
            "Shake/X": "L | R | ZR", "Shake/Y": "L | R | ZR", "Shake/Z": "L | R | ZR",
            "Buttons/-": "-", "Buttons/+": "+", "Buttons/Home": "Home",
            **_stick("Nunchuk/Stick", "LS+D"),
        },
        options={"Extension": "Nunchuk"},
        cheat_sheet=[
            ("Left stick or D-pad", "Move"),
            ("A or B", "Jump"),
            ("X, Y or ZL", "Grab, hold barrels (Wii B / Z)"),
            ("L, R or ZR", "Shake: roll while running, pound standing still, "
                           "blow while crouching"),
            ("Plus / Minus / Home", "Same as the Wii Remote"),
        ],
        motion_sheet=[
            ("Left stick or D-pad", "Move"),
            ("A or B", "Jump"),
            ("X, Y or ZL", "Grab, hold barrels (Wii B / Z)"),
            ("L, R, ZR, or shake", "Roll while running, pound standing still, "
                                   "blow while crouching"),
            ("Plus / Minus / Home", "Same as the Wii Remote"),
        ],
        note="Uses the game's Wii Remote + Nunchuk mode.",
        blurb="Nunchuk mode: roll / pound / blow on the shoulders",
    ),
    Game(
        key="tp", title="Zelda: Twilight Princess (Wii)", id_prefixes=["RZD"],
        bindings={
            "Buttons/A": "A",                           # action, roll, talk
            "Shake/X": "B", "Shake/Y": "B", "Shake/Z": "B",            # sword
            "Nunchuk/Shake/X": "X", "Nunchuk/Shake/Y": "X", "Nunchuk/Shake/Z": "X",
            "Buttons/B": "Y | ZR",                      # use item, aim with pointer
            "Nunchuk/Buttons/Z": "ZL",                  # lock on
            "Nunchuk/Buttons/C": "L",                   # look around
            "Buttons/1": "R",
            "Buttons/2": "L3",
            "Buttons/-": "-", "Buttons/+": "+", "Buttons/Home": "Home",
            "IR/Recenter": "R3",
            **_stick("D-Pad", "D"),
            **_stick("Nunchuk/Stick", "LS"),
            **_stick("IR", "RS"),
        },
        options=GALAXY_OPTIONS,
        cheat_sheet=[
            ("Left stick", "Move"),
            ("A", "Action, roll, talk (Wii A)"),
            ("B", "Sword (shakes the Wii Remote)"),
            ("X", "Spin attack (shakes the Nunchuk)"),
            ("Y or ZR", "Use item (Wii B), aim with the right stick"),
            ("Right stick", "Move the pointer"),
            ("Right stick click", "Re-centre the pointer"),
            ("ZL", "Lock on (Z)"),
            ("L", "Look around (C)"),
            ("R", "Wii 1"),
            ("Left stick click", "Wii 2"),
            ("D-pad", "Wii D-pad (item slots, Midna)"),
            ("Plus / Minus / Home", "Same as the Wii Remote"),
        ],
        note="With motion on, swinging the controller also swings the sword.",
        blurb="Sword on B, spin attack on X, items on Y / ZR with stick aiming",
    ),
    Game(
        key="ss", title="Zelda: Skyward Sword", id_prefixes=["SOU"],
        bindings={
            "Buttons/A": "A | B",                       # action, run
            "Buttons/B": "Y",                           # items (hold for the wheel)
            "Nunchuk/Shake/X": "X", "Nunchuk/Shake/Y": "X", "Nunchuk/Shake/Z": "X",
            "Nunchuk/Buttons/Z": "ZL",                  # target
            "Nunchuk/Buttons/C": "L",                   # look / Fi
            "Buttons/1": "L3",
            "Buttons/-": "-", "Buttons/+": "+", "Buttons/Home": "Home",
            **_stick("D-Pad", "D"),
            **_stick("Nunchuk/Stick", "LS"),
            # Right stick swings the sword in its direction...
            "Swing/Up": "RSUp & !ZR",
            "Swing/Down": "RSDown & !ZR",
            "Swing/Left": "RSLeft & !ZR",
            "Swing/Right": "RSRight & !ZR | R",         # R: both swing = spin attack
            "Nunchuk/Swing/Right": "R",
            "Swing/Forward": "R3",                      # stab
            # ...and aims items while ZR is held
            "IR/Up": "RSUp & ZR", "IR/Down": "RSDown & ZR",
            "IR/Left": "RSLeft & ZR", "IR/Right": "RSRight & ZR",
        },
        options={"Extension": "Nunchuk", "Extension/Attach MotionPlus": "True",
                 "IR/Relative Input": "False",   # let go: the remote faces the screen
                 "IR/Auto-Hide": "False"},
        cheat_sheet=[
            ("Left stick", "Move"),
            ("Right stick", "Swing the sword that way (hold up to charge a Skyward Strike)"),
            ("Right stick click", "Stab"),
            ("R", "Spin attack"),
            ("X", "Shield bash (shakes the Nunchuk)"),
            ("A or B", "Action, run (Wii A)"),
            ("Y", "Items: tap to use, hold for the item wheel (Wii B)"),
            ("Hold ZR + right stick", "Aim items (bow, beetle, slingshot...)"),
            ("ZL", "Target (Z)"),
            ("L", "Look around / Fi (C)"),
            ("Left stick click", "Wii 1"),
            ("D-pad", "Wii D-pad"),
            ("Plus / Minus / Home", "Same as the Wii Remote"),
        ],
        note="Needs Wii MotionPlus, which the profile attaches. With a gyro pad and "
             "motion on, swinging the controller works too. If the sword drifts, "
             "recalibrate when the game asks.",
        blurb="Right stick swings the sword; hold ZR to aim items",
    ),
    Game(
        key="kirby", players=4, title="Kirby's Return to Dream Land", id_prefixes=["SUK"],
        bindings={
            "Buttons/2": "A | B",                       # jump / float
            "Buttons/1": "X | Y",                       # inhale / attack
            "Buttons/A": "ZL",
            "Shake/X": "L | R | ZR", "Shake/Y": "L | R | ZR", "Shake/Z": "L | R | ZR",
            "Buttons/-": "-", "Buttons/+": "+", "Buttons/Home": "Home",
            **_stick("D-Pad", "LS+D"),
        },
        options={"Extension": "None", "Options/Sideways Wiimote": "True"},
        cheat_sheet=[
            ("Left stick or D-pad", "Move"),
            ("A or B", "Jump / float (Wii 2)"),
            ("X or Y", "Inhale / attack (Wii 1)"),
            ("L, R or ZR", "Shake (super abilities, break free)"),
            ("ZL", "Wii A"),
            ("Plus / Minus / Home", "Same as the Wii Remote"),
        ],
        motion_ok=False,
        note="Sideways Wii Remote game: shake stays on buttons even with motion on.",
        blurb="Sideways Wii Remote: jump on A / B, inhale on X / Y",
    ),
    Game(
        key="spm", title="Super Paper Mario", id_prefixes=["R8P"],
        bindings={
            "Buttons/2": "A | B",                       # jump
            "Buttons/1": "X | Y",                       # Pixl action
            "Buttons/A": "ZL | ZR",
            "Buttons/B": "R",
            "Shake/X": "L", "Shake/Y": "L", "Shake/Z": "L",
            "Buttons/-": "-", "Buttons/+": "+", "Buttons/Home": "Home",
            "IR/Recenter": "R3",
            **_stick("D-Pad", "LS+D"),
            **_stick("IR", "RS"),
        },
        options={"Extension": "None", "Options/Sideways Wiimote": "True",
                 "IR/Relative Input": "True",
                 "IR/Auto-Hide": "True"},     # pointer only shows while you use it
        cheat_sheet=[
            ("Left stick or D-pad", "Move"),
            ("A or B", "Jump (Wii 2)"),
            ("X or Y", "Pixl action (Wii 1)"),
            ("ZL or ZR", "Wii A"),
            ("R", "Wii B"),
            ("L", "Shake"),
            ("Right stick", "Pointer (Tippi); it hides when you leave it alone"),
            ("Right stick click", "Re-centre the pointer"),
            ("Plus / Minus / Home", "Same as the Wii Remote"),
        ],
        motion_ok=False,
        note="Sideways Wii Remote game: shake stays on buttons even with motion on.",
        blurb="Sideways Wii Remote, Tippi's pointer on the right stick",
    ),
    Game(
        key="skylanders", players=2, title="Skylanders (Spyro's Adventure to Trap Team)",
        id_prefixes=["SSP", "SKY", "SVX", "SK8"],
        bindings={
            "Buttons/A": "B",                           # jump (bottom button)
            "Buttons/B": "Y",                           # attack 1 (left)
            "Nunchuk/Buttons/C": "A | R",               # attack 2 (right)
            "Nunchuk/Buttons/Z": "X | L",               # attack 3 (top)
            "Buttons/-": "- | ZL | ZR",                 # minus (Wii 1 acted as a second pause button)
            "Buttons/2": "L3 | R3",                     # skip cutscenes
            "Buttons/+": "+", "Buttons/Home": "Home",
            **_stick("D-Pad", "D"),                     # menus
            **_stick("Nunchuk/Stick", "LS"),
        },
        options={"Extension": "Nunchuk"},
        cheat_sheet=[
            ("Left stick", "Move / aim"),
            ("B", "Jump (Wii A)"),
            ("Y", "Attack 1 (Wii B)"),
            ("A or R", "Attack 2 (C)"),
            ("X or L", "Attack 3 (Z)"),
            ("Minus, ZL or ZR", "Wii minus"),
            ("Click either stick", "Skip cutscenes (Wii 2)"),
            ("D-pad", "Menus"),
            ("Plus / Home", "Pause / Home"),
        ],
        
        # upright Wii Remote + Nunchuk: a gyro pad's real motion is the Wii Remote's
        note="Laid out like the Xbox and PlayStation versions. For figures, use "
             "Dolphin's Tools > Emulate Skylander Portal. Controls follow Swap "
             "Force's Wii layout; the series kept the same scheme.",
        blurb="Same layout as the console versions; one preset for all four games",
    ),
]
GAMES_BY_KEY = {g.key: g for g in GAMES}

# --------------------------------------------------------------------------
# Order-preserving INI handling (Dolphin's INIs hold Gecko codes and other
# lines configparser would mangle, so edit them line by line).
# --------------------------------------------------------------------------


class Ini:
    def __init__(self, text: str = ""):
        self.sections: list[tuple[str, list[str]]] = [("", [])]
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("[") and s.endswith("]"):
                self.sections.append((s[1:-1], []))
            else:
                self.sections[-1][1].append(line)

    @classmethod
    def load(cls, path: Path) -> "Ini":
        return cls(path.read_text(encoding="utf-8-sig", errors="replace")) if path.exists() else cls()

    def names(self) -> list[str]:
        return [n for n, _ in self.sections if n]

    def _lines(self, section: str, create: bool = False) -> list[str] | None:
        for n, lines in self.sections:
            if n == section:
                return lines
        if create:
            self.sections.append((section, []))
            return self.sections[-1][1]
        return None

    def items(self, section: str) -> dict[str, str]:
        out = {}
        for line in self._lines(section) or []:
            if "=" in line and not line.lstrip().startswith((";", "#", "$", "*", "+")):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
        return out

    def set(self, section: str, key: str, value: str) -> None:
        lines = self._lines(section, create=True)
        for i, line in enumerate(lines):
            if "=" in line and line.split("=", 1)[0].strip() == key:
                lines[i] = f"{key} = {value}"
                return
        # insert before trailing blank lines so sections stay tidy
        i = len(lines)
        while i > 0 and not lines[i - 1].strip():
            i -= 1
        lines.insert(i, f"{key} = {value}")

    def remove(self, section: str, key: str) -> bool:
        lines = self._lines(section)
        if not lines:
            return False
        for i, line in enumerate(lines):
            if "=" in line and line.split("=", 1)[0].strip() == key:
                del lines[i]
                return True
        return False

    def drop_empty(self, section: str) -> None:
        self.sections = [(n, l) for n, l in self.sections
                         if n != section or any(x.strip() for x in l)]

    def is_empty(self) -> bool:
        return not any(x.strip() for _, l in self.sections for x in l) and not self.names()

    def text(self) -> str:
        out: list[str] = []
        for n, lines in self.sections:
            if n:
                out.append(f"[{n}]")
            out.extend(lines)
        return "\n".join(out).rstrip("\n") + "\n"

# --------------------------------------------------------------------------
# Dolphin folders and layout sources
# --------------------------------------------------------------------------


def find_user_dir(explicit: str | None = None) -> Path | None:
    if explicit:
        return Path(explicit)
    candidates = []
    if os.environ.get("APPDATA"):
        candidates.append(Path(os.environ["APPDATA"]) / "Dolphin Emulator")
    home = Path.home()
    candidates += [home / "Documents" / "Dolphin Emulator",
                   home / "OneDrive" / "Documents" / "Dolphin Emulator",
                   home / ".local" / "share" / "dolphin-emu",
                   home / "Library" / "Application Support" / "Dolphin"]
    for c in candidates:
        if (c / "Config").is_dir():
            return c
    return None


@dataclass
class Layout:
    label: str
    device: str
    inputs: dict[str, str]          # logical -> Dolphin expression
    missing: list[str]
    guessed: set[str] = field(default_factory=set)   # filled from built-in defaults

    @property
    def backend(self) -> str:
        return self.device.split("/", 1)[0]

    @property
    def is_raw(self) -> bool:
        """True when the pad shows up as numbered buttons/axes (no SDL mapping)."""
        for v in self.inputs.values():
            s = v.strip("`")
            if "Axis " in s or "Hat " in s or (s.startswith("Button ") and s[7:].isdigit()):
                return True
        return False

    def copy(self) -> "Layout":
        return Layout(self.label, self.device, dict(self.inputs), list(self.missing),
                      set(self.guessed))


def _layout_from(label: str, values: dict[str, str]) -> Layout | None:
    device = values.get("Device", "")
    found = {k: values[v] for k, v in CLASSIC_KEYS.items() if values.get(v)}
    if len([k for k in found if k not in ("L3", "R3")]) < 6:
        return None  # not really a Classic Controller layout
    defaults = BACKEND_DEFAULTS.get(device.split("/", 1)[0], {})
    if any("Axis " in v or "Hat " in v for v in found.values()):
        defaults = {}  # raw joystick numbering: named fallbacks would not exist
    missing, guessed = [], set()
    for k in CLASSIC_KEYS:
        if k not in found:
            if k in defaults:
                found[k] = defaults[k]
                guessed.add(k)
            else:
                missing.append(k)
    return Layout(label, device, found, missing, guessed)


def on_device(layout: Layout, device: str, label: str | None = None) -> Layout:
    """The same Classic layout read from another controller (Dolphin device string)."""
    lay = layout.copy(); lay.device = device
    lay.label = label or f"{layout.label} on {device}"
    return lay


def unique_devices(players: dict[int, Layout], log=print) -> dict[int, Layout]:
    """Each player on their own controller: a player whose device is already taken by a
    lower player moves to the next free index of the same pad (SDL/0/X -> SDL/1/X)."""
    used, out = set(), {}
    for p in sorted(players):
        lay = players[p]; parts = lay.device.split("/", 2)
        if lay.device in used and len(parts) == 3 and parts[1].isdigit():
            i = int(parts[1])
            while f"{parts[0]}/{i}/{parts[2]}" in used:
                i += 1
            lay = on_device(lay, f"{parts[0]}/{i}/{parts[2]}")
            log(f"Player {p} shared player {min(q for q in out if out[q].device == players[p].device)}'s "
                f"controller: moved to {lay.device}")
        used.add(lay.device); out[p] = lay
    return out


def face_preset(backend: str, style: str) -> dict[str, str]:
    """Full standard layout for a named-button pad. style: 'nintendo' or 'xbox'.

    Nintendo: Classic A is the right face button (as printed on Switch pads).
    Xbox:     Classic A is the bottom face button.
    """
    base = dict(BACKEND_DEFAULTS[backend])
    if style == "xbox":
        base["A"], base["B"], base["X"], base["Y"] = base["B"], base["A"], base["Y"], base["X"]
    return base


def face_style(layout: Layout) -> str:
    """'nintendo', 'xbox' or 'custom' for the layout's A/B/X/Y."""
    if layout.backend not in BACKEND_DEFAULTS or layout.is_raw:
        return "custom"
    for style in ("nintendo", "xbox"):
        p = face_preset(layout.backend, style)
        if all(layout.inputs.get(k) == p[k] for k in "ABXY"):
            return style
    return "custom"


def layout_profile(layout: Layout) -> Ini:
    """The layout as a Dolphin Classic Controller profile."""
    ini = Ini()
    ini.set("Profile", "Device", layout.device)
    ini.set("Profile", "Extension", "Classic")
    for k, v in layout.inputs.items():
        if v:
            ini.set("Profile", CLASSIC_KEYS[k], v)
    return ini


def save_layout(user_dir: Path, name: str, layout: Layout) -> Path:
    path = user_dir / "Config" / "Profiles" / "Wiimote" / f"{name}.ini"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(layout_profile(layout).text(), encoding="utf-8")
    return path


def find_layouts(user_dir: Path) -> list[Layout]:
    layouts = []
    ini = Ini.load(user_dir / "Config" / "WiimoteNew.ini")
    for n in ini.names():
        if n.startswith("Wiimote"):
            lay = _layout_from(f"Wii Remote {n[7:]} ({ini.items(n).get('Device', '?')})", ini.items(n))
            if lay:
                layouts.append(lay)
    prof_dir = user_dir / "Config" / "Profiles" / "Wiimote"
    if prof_dir.is_dir():
        for p in sorted(prof_dir.glob("*.ini")):
            if p.stem.startswith(PROFILE_PREFIX):
                continue
            pi = Ini.load(p)
            lay = _layout_from(f"Profile '{p.stem}' ({pi.items('Profile').get('Device', '?')})",
                               pi.items("Profile"))
            if lay:
                layouts.append(lay)
    return layouts


def default_layout(device: str) -> Layout:
    backend = device.split("/", 1)[0]
    if backend not in BACKEND_DEFAULTS:
        raise SystemExit(f"No built-in layout for '{backend}' devices; map a Classic "
                         "Controller for it in Dolphin first.")
    return Layout(f"Built-in {backend} layout ({device})", device,
                  dict(BACKEND_DEFAULTS[backend]), [])

# --------------------------------------------------------------------------
# Building profiles
# --------------------------------------------------------------------------


def _wrap(expr: str) -> str:
    s = expr.strip()
    simple = (s.startswith("`") and s.endswith("`") and s.count("`") == 2) or \
             all(ch.isalnum() or ch in "_-+" for ch in s)
    return s if simple else f"({s})"


def compile_expr(expr: str, layout: Layout) -> str | None:
    """Turn 'LSUp & !ZR | DUp' into a Dolphin expression. None if unmappable.

    A leading '=' means a literal Dolphin input (motion sensors)."""
    if expr.startswith("="):
        return expr[1:]
    alts = []
    for alt in expr.split("|"):
        terms = []
        for term in alt.split("&"):
            term = term.strip()
            neg = term.startswith("!")
            name = term.lstrip("!").strip()
            phys = layout.inputs.get(name)
            if phys is None:
                if neg:
                    continue      # "not held" of a missing button is always true
                terms = None
                break
            terms.append(("!" if neg else "") + _wrap(phys))
        if terms:
            alts.append(" & ".join(terms))
    if not alts:
        return None
    seen = list(dict.fromkeys(alts))   # A and B may share a physical button
    if len(seen) > 1:  # don't rely on Dolphin's & / | precedence
        seen = [f"({a})" if " & " in a else a for a in seen]
    return " | ".join(seen)


def game_bindings(game: Game, motion: bool = False, gyro: bool = False) -> dict[str, str]:
    binds = dict(game.bindings)
    if motion:
        for k, v in game.motion_bindings.items():
            if v is None:
                binds.pop(k, None)
            else:
                binds[k] = v
        binds.update(IMU_BINDINGS)
        if gyro and game.gyro_aim:
            binds["IMUIR/Recenter"] = "R3"
    return binds


def game_sheet(game: Game, motion: bool = False, gyro: bool = False) -> list[tuple[str, str]]:
    sheet = list(game.motion_sheet or game.cheat_sheet) if motion else list(game.cheat_sheet)
    if motion and gyro and game.gyro_aim:
        out = []
        for btn, action in sheet:
            if btn == "Right stick" and "pointer" in action:
                out.append(("Point the pad", action.replace("Move the pointer", "Aim the pointer")))
                out.append(("Right stick", "Nudge the pointer"))
            elif btn == "Right stick click" and "pointer" in action:
                out.append((btn, "Re-centre the pointer (point at the screen first)"))
            else:
                out.append((btn, action))
        sheet = out
    return sheet


def build_profile(game: Game, layout: Layout, motion: bool = False,
                  gyro: bool = False) -> tuple[Ini, list[str]]:
    ini = Ini()
    sec = "Profile"
    ini.set(sec, "Device", layout.device)
    for k, v in game.options.items():
        ini.set(sec, k, v)
    if motion and gyro and game.gyro_aim:
        ini.set(sec, "IMUIR/Enabled", "True")
    skipped = []
    for key, expr in game_bindings(game, motion, gyro).items():
        out = compile_expr(expr, layout)
        if out is None:
            skipped.append(key)
        else:
            ini.set(sec, key, out)
    return ini, skipped


def profile_name(game: Game, player: int = 1) -> str:
    name = PROFILE_PREFIX + game.title.replace(".", "").replace(":", "")
    return f"{name} P{player}" if player > 1 else name


def profile_names(game: Game) -> list[str]:
    return [profile_name(game, p) for p in range(1, 5)]


def describe(game: Game, layout: Layout | None = None, motion: bool = False,
             gyro: bool = False) -> str:
    lines = [game.title]
    for btn, action in game_sheet(game, motion, gyro):
        lines.append(f"    {btn:<22} {action}")
    if game.note:
        lines.append(f"    Note: {game.note}")
    return "\n".join(lines)

# --------------------------------------------------------------------------
# Install / remove
# --------------------------------------------------------------------------


def _backup(path: Path) -> None:
    bak = path.with_name(path.name + ".classicmapper.bak")
    if path.exists() and not bak.exists():
        shutil.copy2(path, bak)


def _ensure_emulated(user_dir: Path, slot: int, dry_run: bool, log) -> None:
    """A per-game profile only applies to an emulated Wii Remote slot."""
    path = user_dir / "Config" / "WiimoteNew.ini"
    ini = Ini.load(path)
    sec = f"Wiimote{slot}"
    if ini.items(sec).get("Source") == "1":
        return
    log(f"    {'[dry run] ' if dry_run else ''}Set Wii Remote {slot} to 'Emulated' "
        "in Dolphin (needed for this player)")
    if not dry_run:
        _backup(path)
        ini.set(sec, "Source", "1")
        path.write_text(ini.text(), encoding="utf-8")


def install(user_dir: Path, layout: Layout, games: list[Game],
            dry_run: bool = False, log=print,
            player_layouts: dict[int, Layout] | None = None,
            extra_ids: dict[str, list[str]] | None = None,
            motion_for=None, gyro_aim: bool = False) -> None:
    """Write profiles and per-game auto-load.

    layout          player 1's layout (Wii Remote 1)
    player_layouts  {2: layout, 3: ..., 4: ...}: other players, each on their own
                    controller and Wii Remote; same controls as player 1
    extra_ids       {game key: [game IDs]} extra IDs to auto-load for
    motion_for      function(layout) -> bool: use the pad's gyro/accelerometer
    gyro_aim        with motion, aim the pointer by pointing the pad
    """
    motion_for = motion_for or (lambda lay: False)
    prof_dir = user_dir / "Config" / "Profiles" / "Wiimote"
    gs_dir = user_dir / "GameSettings"
    extra_ids = extra_ids or {}
    players = {1: layout}
    players.update({p: l for p, l in (player_layouts or {}).items() if l and 2 <= p <= 4})
    players = unique_devices(players, log)

    log("Players: " + ", ".join(f"{p}: {l.label}" for p, l in sorted(players.items())))
    if layout.missing:
        log("  Not mapped in player 1's layout: " + ", ".join(layout.missing))

    for game in games:
        log("")
        log(describe(game, motion=bool(motion_for(layout)) and game.motion_ok,
                     gyro=gyro_aim))
        seats = [(p, p, lay, profile_name(game, p))
                 for p, lay in sorted(players.items()) if p <= game.players]
        extra = [p for p in players if p > game.players]
        if extra:
            log(f"  ({game.players}-player game: players "
                f"{', '.join(map(str, sorted(extra)))} not set up)")
        ids = list(dict.fromkeys(game.id_prefixes + extra_ids.get(game.key, [])))
        if not dry_run:
            # Drop auto-loads for players no longer assigned (ours only)
            for prefix in ids:
                gpath = gs_dir / f"{prefix}.ini"
                if not gpath.exists():
                    continue
                gi = Ini.load(gpath)
                changed = False
                for slot in range(2, 5):
                    if slot in players and slot <= game.players:
                        continue
                    v = gi.items("Controls").get(f"WiimoteProfile{slot}", "")
                    if v.startswith(PROFILE_PREFIX):
                        changed |= gi.remove("Controls", f"WiimoteProfile{slot}")
                if changed:
                    gpath.write_text(gi.text(), encoding="utf-8")

        for player, wslot, lay, name in seats:
            motion = bool(motion_for(lay)) and game.motion_ok
            ini, skipped = build_profile(game, lay, motion, gyro_aim)
            path = prof_dir / f"{name}.ini"
            log(f"  Player {player}: {lay.label}")
            if motion:
                aim = " + gyro aiming" if gyro_aim and game.gyro_aim else ""
                log(f"    Motion controls: on (shake, tilt{aim})")
            else:
                log("    Motion controls: off (buttons and sticks)")
            if skipped:
                log("    Left unbound (layout lacks the button): " + ", ".join(skipped))
            if dry_run:
                log(f"    [dry run] would write {path}")
                log("    " + ini.text().rstrip().replace("\n", "\n    "))
            else:
                prof_dir.mkdir(parents=True, exist_ok=True)
                path.write_text(ini.text(), encoding="utf-8")
                log(f"    Wrote profile '{name}'")
            _ensure_emulated(user_dir, wslot, dry_run, log)
            key = f"WiimoteProfile{wslot}"
            for prefix in ids:
                gpath = gs_dir / f"{prefix}.ini"
                if dry_run:
                    log(f"    [dry run] would auto-load it via {gpath.name}")
                    continue
                gs_dir.mkdir(parents=True, exist_ok=True)
                gi = Ini.load(gpath)
                ours_only = gi.names() in ([], ["Controls"]) and all(
                    v.startswith(PROFILE_PREFIX) for v in gi.items("Controls").values())
                if not ours_only:
                    _backup(gpath)
                gi.set("Controls", key, name)
                gpath.write_text(gi.text(), encoding="utf-8")
                log(f"    Auto-loads for Wii Remote {wslot} via {gpath.name}")
            # A more specific INI with its own profile would win over ours: warn.
            if gs_dir.is_dir():
                for prefix in ids:
                    for other in sorted(gs_dir.glob(f"{prefix}*.ini")):
                        if other.stem in ids:
                            continue
                        v = Ini.load(other).items("Controls").get(key)
                        if v and v != name:
                            log(f"    Warning: {other.name} sets {key} = {v}, "
                                "which overrides this.")


def uninstall(user_dir: Path, games: list[Game], dry_run: bool = False, log=print,
              extra_ids: dict[str, list[str]] | None = None) -> None:
    prof_dir = user_dir / "Config" / "Profiles" / "Wiimote"
    gs_dir = user_dir / "GameSettings"
    extra_ids = extra_ids or {}
    for game in games:
        names = profile_names(game)
        for name in names:
            path = prof_dir / f"{name}.ini"
            if path.exists():
                log(f"{'[dry run] ' if dry_run else ''}Delete profile '{name}'")
                if not dry_run:
                    path.unlink()
        for prefix in dict.fromkeys(game.id_prefixes + extra_ids.get(game.key, [])):
            gpath = gs_dir / f"{prefix}.ini"
            if not gpath.exists():
                continue
            gi = Ini.load(gpath)
            changed = False
            for slot in range(1, 5):
                if gi.items("Controls").get(f"WiimoteProfile{slot}") in names:
                    changed |= gi.remove("Controls", f"WiimoteProfile{slot}")
            if changed:
                gi.drop_empty("Controls")
                log(f"{'[dry run] ' if dry_run else ''}Stop auto-loading in {gpath.name}")
                if not dry_run:
                    if gi.is_empty():
                        gpath.unlink()
                    else:
                        gpath.write_text(gi.text(), encoding="utf-8")

# --------------------------------------------------------------------------
# Window (see mapper_gui.py)
# --------------------------------------------------------------------------


def run_gui(user_dir: Path | None) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import mapper_gui
    mapper_gui.run(user_dir)

# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--user-dir", help="Dolphin user folder (found automatically)")
    ap.add_argument("--list", action="store_true", help="list Classic layouts found")
    ap.add_argument("--install", action="store_true", help="write profiles and auto-load")
    ap.add_argument("--remove", action="store_true", help="undo --install")
    ap.add_argument("--layout", type=int, default=1, help="layout number from --list (default 1)")
    ap.add_argument("--device", help="use the built-in layout for this Dolphin device, "
                    "e.g. 'SDL/0/Xbox Series X Controller'")
    ap.add_argument("--games", default="galaxy,galaxy2,nsmbw",
                    help="comma list: " + ", ".join(GAMES_BY_KEY))
    for n in (2, 3, 4):
        ap.add_argument(f"--p{n}", type=int, metavar="N",
                        help=f"layout number from --list for player {n} "
                             f"(multiplayer games; own controller, same controls)")
    ap.add_argument("--motion", choices=["auto", "on", "off"], default="auto",
                    help="use the pad's gyro/accelerometer: auto = when the pad has them")
    ap.add_argument("--dry-run", action="store_true", help="show, write nothing")
    args = ap.parse_args(argv)

    user_dir = find_user_dir(args.user_dir)
    if not (args.list or args.install or args.remove):
        run_gui(user_dir)
        return 0
    if not user_dir or not (user_dir / "Config").is_dir():
        print("Dolphin user folder not found; pass --user-dir.", file=sys.stderr)
        return 1
    try:
        games = [GAMES_BY_KEY[k.strip()] for k in args.games.split(",") if k.strip()]
    except KeyError as e:
        print(f"Unknown game {e}; choose from {', '.join(GAMES_BY_KEY)}", file=sys.stderr)
        return 1

    layouts = find_layouts(user_dir)
    if args.list:
        print(f"Dolphin folder: {user_dir}")
        for i, l in enumerate(layouts, 1):
            extra = f"  (missing: {', '.join(l.missing)})" if l.missing else ""
            print(f"  {i}. {l.label}{extra}")
        if not layouts:
            print("  No Classic Controller layouts found.")
        return 0
    if args.remove:
        uninstall(user_dir, games, args.dry_run)
        return 0
    if args.device:
        layout = default_layout(args.device)
    elif 1 <= args.layout <= len(layouts):
        layout = layouts[args.layout - 1]
    else:
        print("No such layout; run --list, or pass --device.", file=sys.stderr)
        return 1
    motion_for = {"on": lambda l: l.backend in ("SDL", "DSUClient") and not l.is_raw,
                  "off": lambda l: False, "auto": motion_capable_by_name}[args.motion]
    others = {}
    for n in (2, 3, 4):
        k = getattr(args, f"p{n}")
        if k is not None:
            if not 1 <= k <= len(layouts):
                print(f"No such layout for --p{n}; run --list.", file=sys.stderr)
                return 1
            others[n] = layouts[k - 1]
    install(user_dir, layout, games, args.dry_run, player_layouts=others,
            motion_for=motion_for)
    return 0


if __name__ == "__main__":
    sys.exit(main())
