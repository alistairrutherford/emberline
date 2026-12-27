# Emberline

An original arcade shooter about guarding living lanterns in a dark, ring-shaped sea.
Written in Python with WebGPU (`wgpu`), running as a desktop app.

![The courier fires at a siphon draining a lantern, beside a violet rift. The scanner across the top glows orange where lanterns are in danger.](docs/screenshot.png)

**Version 1.0.** All eight planned milestones are done.

## How to play

- Siphons drain the ten lanterns, then carry each stolen ember to a violet rift in the seabed.
- Shoot a fleeing siphon to free its ember, and catch the ember before it burns out.
- Carry it to any dark lantern to light it again.
- Each lantern powers its stretch of the scanner. Lose one and you are blind there: that
  stretch goes black, with a dim ring where the unlit lantern stands.
- Touching any creature, thread or barb costs a life. You start with three and earn another
  every 15,000 points.
- Clear a wave for a bonus per lit lantern. The rifts also give back one lost ember, or three if
  every lantern is out.
- When every lantern is out there is a **blackout**: you see only by your engine, your beams and
  any ember, and siphons hunt you. Take an ember from the siphon carrying one to bring back light.

## Run

    uv run emberline

On Linux, including WSL on Windows, sound also needs the PortAudio library. Without it the game runs
silently and says `PortAudio library not found`. On Ubuntu or Debian:

    sudo apt install libportaudio2 libasound2-plugins

The Mac and Windows versions of the sound library include PortAudio.

On a Linux desktop that uses Wayland, the game runs in X11 mode when it can, because full screen and
the title bar are more reliable there. To use Wayland anyway, start it with
`PYGLFW_LIBRARY_VARIANT=wayland`.

| Input | Action |
|---|---|
| Left / Right, or A / D | Turn and thrust |
| Up / Down, or W / S | Climb and dive |
| Space or J (hold to repeat) | Fire |
| K or F | Flare: destroys everything on screen and lights the whole scanner briefly |
| L, E or Shift | Slipstream: dash a quarter of the ring |
| Gamepad left stick or d-pad | Fly |
| Gamepad A or right trigger | Fire |
| Gamepad B / X | Flare / slipstream |
| M | Mute |
| F11 | Full screen, or back to a window |
| P, or Start on a gamepad | Pause |
| Escape | Pause, or go back in a menu |

Every key and gamepad button above except M, F11 and Escape can be changed under Settings, Controls. With a PlayStation controller connected, that screen uses its button names: A is Cross, B is Circle, X is Square and Start is Options.

## Options

| Setting | What it does |
|---|---|
| Difficulty (title screen) | Gentle, Standard or Fierce, each with its own best runs |
| Glow | Amount of bloom |
| Game speed | Slows the whole game, down to 50% |
| Calm effects | Stops blinking, softens the flare and thins out sparks |
| Threat markers | One ring marks a danger, two rings an ember, so colour is not needed |
| Automatic fire | Fires without holding a button |
| Full screen | The same as F11, and remembered for next time. On a Mac, F11 may show the desktop instead, so use this |
| Hints | Tells you what to do next in the first two waves |
| Start from | Wave 1, or the last wave you reached. Only runs from wave 1 count as best runs |

Settings and best runs are saved in `~/Library/Application Support/Emberline` on a Mac,
`%APPDATA%\\Emberline` on Windows and `~/.local/share/emberline` on Linux. Set `EMBERLINE_HOME` to
use another folder.

Flight tuning lives in `Flight` in `emberline/sim/player.py`, and the camera's in
`emberline/sim/camera.py`. Scoring, waves and everything else is in `emberline/sim/rules.py`.

| Option | Effect |
|---|---|
| `--demo` | The computer plays |
| `--silent` | Run without sound |
| `--no-vsync` | Run as fast as possible |
| `--seconds N` | Close after N seconds and print frame timings |
| `--screenshot FILE` | Save one PNG without opening a window |

## Creatures

| Creature | From wave | What it does | Answer |
|---|---|---|---|
| Undertow | 2 | Comes if you linger, and drags you in | Outrun it |
| Needler | 3 | Stays ahead and shoots where you are going | Change speed or reverse |
| Shoal | 4 | Scatters from beams, regroups behind you | Turn on it as it gathers |
| Weaver | 5 | Strings threads around lanterns | Cut them, or kill it |
| Bellmaw | 6 | Swallows shots and spits them back | Fire as it breathes out |

<table>
  <tr>
    <td width="50%"><img src="docs/undertow.png" alt="Wave 3: the undertow, a huge blue whirlpool, reaches for the courier as it thrusts away. The screen warns: undertow, fly. Ahead are a loose ember, a lit lantern and a siphon."><br>Undertow</td>
    <td width="50%"><img src="docs/creatures.png" alt="Wave 7: a red needler closes in from the left while a pink weaver, on the right, trails a new thread from the web it has strung. The courier fires between them, above a lit lantern."><br>Needler (left) and weaver (right)</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/shoal.png" alt="Wave 4: a shoal of ten pale blue fish gathers behind and above the courier, which is firing towards a siphon draining a lantern. A violet rift glows below."><br>Shoal</td>
    <td width="50%"><img src="docs/bellmaw.png" alt="Wave 6: a bellmaw, a pink toothed ring, holds its mouth wide open and swallows the courier&#x27;s shot. A siphon drifts beside it, above a lit lantern."><br>Bellmaw</td>
  </tr>
</table>

You start with three flares and gain one with each extra life. Slipstreaming builds heat: using it
again too soon stalls the engine for two seconds.

## Sound

Every sound is synthesised at start-up; there are no recordings. Each lantern hums one note of a
chord, panned to where it is, so you can hear the ring thinning as lanterns go dark. A note
flutters while its lantern is being drained.

## Build the Mac app

    packaging/build.sh

This makes `dist/Emberline.app`, which needs neither Python nor a terminal. It is not signed with an
Apple developer certificate, so on another Mac the first launch must be allowed under System
Settings, Privacy & Security.

## Test

    uv run pytest
    uv run ruff check .

## Layout

- `emberline/sim/`: game state on a fixed 60 Hz step, with no GPU or window code
- `emberline/render/`: GPU device, instanced shapes, offscreen rendering
- `emberline/audio/`: synthesis, mixing and what plays when
- `emberline/input/`: keyboard and gamepad
- `emberline/shaders/`: WGSL
- `emberline/ui/`: menu logic and drawing
- `emberline/settings.py`: saved settings and best runs
- `packaging/`: icon and Mac app build
- `emberline/app.py`: window, main loop, recovery after a lost GPU device

## Licence

Emberline is released under the [MIT licence](LICENSE). The libraries it uses have their own.
