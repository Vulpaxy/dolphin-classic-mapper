# Dolphin Classic Mapper

Plays Wii games that have no Classic Controller support (Super Mario
Galaxy 1 & 2, New Super Mario Bros. Wii, Donkey Kong Country Returns,
Zelda: Twilight Princess, Zelda: Skyward Sword, Kirby's Return to Dream
Land, Super Paper Mario, Skylanders) on a regular controller in Dolphin, laid out like a Classic Controller.

These games need a Wii Remote + Nunchuk, so the tool takes the Classic
Controller layout you already mapped in Dolphin and builds a Wii Remote +
Nunchuk profile per game from it: spin is a button, the right stick moves the
pointer, tilt is on a stick. Dolphin then loads the right profile by itself
when the game boots.

## Download

Grab `DolphinClassicMapper.exe` from the
[latest release](https://github.com/Vulpaxy/dolphin-classic-mapper/releases/latest)
and run it. No Python needed; it keeps its settings in `settings.json` next to
the .exe. To run from source instead, use Python 3 (pygame optional, for the
live button check and motion detection). `build_exe.bat` builds the .exe.

## Use

1. In Dolphin, have a Classic Controller mapped to your pad (any Wii Remote
   slot or a saved Wii Remote profile). The tool reads it from there.
2. Double-click `Dolphin Classic Mapper.bat`, pick that layout, tick the
   games, press **Install**.
3. Start the game. Tweak a profile in Dolphin's controller window
   (Profiles: `Classic Mapper - ...`) if you like.

### Controller buttons tab

Shows which input on your pad each Classic Controller button comes from, with
where it physically is ("right button", "left trigger"). The line at the top
says whether your face buttons use **Nintendo positions** (A on the right, as
printed on Switch pads) or **Xbox positions** (A on the bottom). Press buttons
on your pad and the matching row lights up. Change a row from its list, or
press **Detect** and then the button. **Nintendo / Xbox positions** fill in a
whole standard layout. Edits are used when you Install, are remembered, and
can be saved as a Dolphin profile.

### Players

Pick a controller layout for each player. Players 2-4 get exactly the same
controls as player 1, each on their own controller and Wii Remote slot
(player 2 = Wii Remote 2, and so on), in the games that have co-op.
For players 2-4 you can pick "Player 1's controls on" any connected controller.
Two players never share a controller: if two pick the same pad, the later one
moves to the next pad of that kind.


| Game | Players |
|---|---|
| New Super Mario Bros. Wii, Kirby's Return to Dream Land | 4 |
| Super Mario Galaxy 1 & 2 (Co-Star), Donkey Kong Country Returns, Skylanders | 2 |
| Twilight Princess, Skyward Sword, Super Paper Mario | 1 |

Each player's controller uses its own layout from the Controller buttons tab,
and motion controls are decided per controller. A Wii Remote slot that is
switched off in Dolphin is set to Emulated when a player needs it.

### Motion controls

If your controller has a gyro and accelerometer (Switch Pro, Joy-Con,
DualShock 4, DualSense and similar), its real motion drives the Wii Remote's:
shake the pad to spin, tilt it for tilt sections. The pointer always stays
on the right stick (right stick click re-centres it). **Auto** checks whether your pad has the sensors.
**Never** keeps everything on buttons and sticks. Button spin always works
too.

**Remove** deletes the profiles and the auto-load settings again. Any game
settings file the tool changed that existed before gets a
`.classicmapper.bak` copy first.

Command line: `python dolphin_classic_mapper.py --list`, then
`--install --layout N [--games galaxy,galaxy2,nsmbw,dkcr,tp,ss,kirby,spm,skylanders] [--motion auto|on|off] [--p2 N] [--p3 N] [--p4 N] [--dry-run]`.

## Controls (Classic Controller button names)

**Galaxy 1 & 2**: left stick move, A/B jump, Y spin, ZL crouch, right stick
pointer, X/R shoot Star Bits / grab, right stick click recentres the pointer,
L recentres the camera, hold ZR + left stick to tilt (Star Ball, Manta Ray,
Fluzzard).

**NSMB Wii**: left stick or D-pad move, A/B jump, X/Y run/fireball/carry,
L/R/ZR spin (shake), right stick tilt.

**Donkey Kong Country Returns**: left stick or D-pad move, A/B jump, X/Y/ZL
grab, L/R/ZR shake (roll, pound, blow).

**Zelda: Twilight Princess (Wii)**: A action, B sword, X spin attack, Y/ZR use
item with right-stick aiming, ZL lock on, L look around, R Wii 1, left stick
click Wii 2.

**Zelda: Skyward Sword** (Wii MotionPlus, attached by the profile): right
stick swings the sword in the direction you push it (hold up to charge a
Skyward Strike), right stick click stabs, R spin attack, X shield bash, A/B
action, Y items (hold for the wheel), hold ZR + right stick to aim items, ZL
target, L look / Fi. With a gyro pad and motion on, swinging the pad works too.

**Kirby's Return to Dream Land** (sideways): A/B jump, X/Y inhale/attack,
L/R/ZR shake, ZL Wii A.

**Super Paper Mario** (sideways): A/B jump, X/Y Pixl action, ZL/ZR Wii A, R
Wii B, L shake, right stick Tippi's pointer (hides when unused).

**Skylanders** (Spyro's Adventure, Giants, Swap Force, Trap Team; one preset
for all four, every region): laid out like the Xbox / PlayStation versions.
Left stick move, B jump, Y attack 1, A/R attack 2, X/L attack 3, Minus,
ZL or ZR = Wii minus, click either stick = Wii 2 (skip cutscenes), D-pad menus. Real motion works on controllers with a gyro. For figures, turn on Dolphin's
Tools > Emulate Skylander Portal. The Wii controls come from Swap Force; the
other games are expected to match. SuperChargers Racing is not included.

Sideways games keep shake on buttons even with motion controls on.

To add another game, copy an entry in `GAMES` in the script (3-letter game
ID prefix covers every region).
