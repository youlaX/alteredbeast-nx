# The port

ps22switch with the changes for *Altered Beast* (SLES-53024). Nothing from the game is here. To play, use the
[web installer](https://youlax.github.io/alteredbeast-nx/): it does all of this in the browser.

| Folder | What |
|---|---|
| `recomp` | The translators: `eerecomp` for the main processor, `vurecomp` for the vector units |
| `runtime` | Everything of the PlayStation 2 the translated program needs. The deko3d renderer is in `runtime/src/gs/gpu` |
| `host` | The program around it: window, sound, controllers, settings |
| `scripts` | Building and testing. `scripts/switch_clang` makes the Switch program with clang |

To build on a PC you need devkitPro (devkitA64, libnx, deko3d, SDL2 for the Switch), clang 23 and Python. Then, with your own disc:

1. `python scripts/switch_port.py <your .iso> --name ABEAST` makes the PC tools, takes the program off the disc and records its vector unit
   programs. [docs/ps22switch.md](docs/ps22switch.md) has the details.
2. `python scripts/abeast_entries.py games/ABEAST/disc/SLES_530.24 games/ABEAST/entries.txt` finds the functions that are reached through
   pointers only. Translate again afterwards.
3. `python scripts/native_functions.py generated/ABEAST` puts three hand-written loops in.
4. `bash scripts/switch_clang/abeast_update.sh` compiles with clang and a recorded profile, and makes the `.nro`.
