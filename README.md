# alteredbeast-nx

*Altered Beast* (PlayStation 2, Europe, 2005) as native Nintendo Switch homebrew, by **youla**.

The game's own program is translated ahead of time to C++ and compiled for the Switch. It is not an emulator. The picture is drawn
through deko3d, the Switch's own graphics library.

**[Open the web installer](https://youlax.github.io/alteredbeast-nx/)**

> [!IMPORTANT]
> This repository has no game code, game data or finished program. The installer makes them in your browser, from your own disc.
> Do not share the program it makes: it contains translated game code.

## Install

Everything happens in the installer's page. There is nothing to install, and your files are not uploaded. You need:

- Chrome or Edge on a computer with at least 8 GB of memory.
- your own image of the **European disc (`SLES-53024`)**, as an `.iso` file. The Japanese disc is a different program and does not work.
- a Switch that runs homebrew (Atmosphère), with 2.3 GB free on its SD card.

1. Open the [web installer](https://youlax.github.io/alteredbeast-nx/) and pick your disc image.
2. Press *Build my game* and pick a folder, or the SD card itself. Keep the tab open until it is done.
3. Copy the finished `switch` folder to the root of the SD card, if you did not pick the card.
4. On the Switch, hold **R** while starting any installed game to open the homebrew menu, then open Altered Beast. The Album does not
   give the game enough memory.

## How it plays

- The game makes 30 pictures a second at 60 Hz, as on the PlayStation 2. It asks for 50 or 60 Hz at the first start: pick **60 Hz**.
- The console's processor and memory keep their normal clocks. The graphics chip is set to 460.8 MHz, Nintendo's own top speed in
  handheld mode.
- The picture is stretched over the whole screen and sharpened with the MAKO filter.
- Saves are in a memory card file, `switch/ABEAST/ABEAST.ps2`.

| Switch | PlayStation 2 |
|---|---|
| B, A, Y, X | Cross, circle, square, triangle: the same places on the controller |
| L, R, ZL, ZR | L1, R1, L2, R2 |
| − and + | SELECT and START |
| Sticks and arrows | The same |

### Settings

`launch.txt` next to the game has one setting a line, each with a short explanation. Some of them:

| Line | What it does |
|---|---|
| `--widescreen` | Stretches the picture. Remove the line for the original shape |
| `PS2_MAKO=80` | How strong the sharpening is, in percent. `0` turns it off |
| `PS2_SHOW_FPS=0` | `1` shows a speed counter |

## What is tested

- The port's own build was played on a real Switch: menus, films and the first part of the game.
- The program the installer makes has the same code from the disc and the same engine, but goes through another version of the compiler
  (19 instead of 23), the one that runs in a browser. **That version has not been played on a Switch yet.**
- Not tested yet: the game from start to end. Heavy scenes with much fire can still slow down.

If something goes wrong, `ps2run.log` next to the game says more. Please add it when you
[report a problem](https://github.com/youlaX/alteredbeast-nx/issues), and never add game files.

## How it is made

| Folder | What |
|---|---|
| [docs](docs) | The web installer |
| [web](web/README.md) | How the installer works, and how to remake its parts |
| [source](source/README.md) | The port: translators, runtime, renderer |

## Credits

- **[ps22switch](https://github.com/DevCrashDay/ps22switch)** by DevCrashDay: the base of this port.
- **[ps2-native-recomp](https://github.com/exoteric33/ps2-native-recomp)** by exoteric33 and contributors, and
  **[ps2-web-recomp](https://github.com/snuri00/ps2-web-recomp)** by Samir Nuri, which ps22switch is built on.
- **[hctp-nx](https://github.com/youlaX/hctp-nx)**: the renderer comes from there.
- **[renut_nx_ultimate_installer](https://github.com/ChanseyIsTheBest/renut_nx_ultimate_installer)** by ChanseyIsTheBest and
  **[nfsmw-nx-installer](https://github.com/StevensND/nfsmw-nx-installer)** by StevensND, and
  **[sports-collection-nx](https://github.com/youlaX/sports-collection-nx)**, started by [Alex](https://github.com/Alexgg1014): the
  installer.
- **[MAKO](https://github.com/eugeniosegala/MAKO)** by Eugenio Segala and contributors: the sharpening filter.
- **[Play!](https://github.com/jpd002/Play-)** by Jean-Philip Desjardins: the film decoder's code tables.
- **[deko3d](https://github.com/devkitPro/deko3d)** and [uam](https://github.com/devkitPro/uam) by fincs,
  [devkitPro](https://devkitpro.org) and [libnx](https://github.com/switchbrew/libnx), [SDL](https://libsdl.org),
  [Mesa](https://mesa3d.org), [LLVM](https://llvm.org).

All parts and their licences are in [NOTICE.md](NOTICE.md).

## Legal

*Altered Beast* is a trademark of SEGA. This project has no affiliation with SEGA, Sony or Nintendo. You must provide your own legally
obtained copy of the game. Homebrew needs custom firmware, which is against Nintendo's terms and can get a console banned: your call.

The repository is under the [GNU General Public License, version 3](LICENSE). Most of `source` is under the
[MIT License](source/LICENSE).
