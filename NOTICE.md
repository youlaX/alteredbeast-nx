# Notices

This repository as a whole is licensed under the GNU General Public License, version 3 (`LICENSE`). Its parts:

| Part | Origin | Licence |
|---|---|---|
| `source` | [ps22switch](https://github.com/DevCrashDay/ps22switch), [ps2-native-recomp](https://github.com/exoteric33/ps2-native-recomp) and [ps2-web-recomp](https://github.com/snuri00/ps2-web-recomp), changed by youla for this game in December 2026 | MIT, Copyright (c) 2026 Samir Nuri, Copyright (c) 2026 exoteric33 (`source/LICENSE`), but for the parts below |
| `source/runtime/src/gs/gpu/mako.wgsl` | [MAKO](https://github.com/eugeniosegala/MAKO), Copyright (C) 2025-2026 Eugenio Segala and contributors | GPL 3.0 or later |
| `docs` (the page), `web` | Made for this port. It comes from [sports-collection-nx](https://github.com/youlaX/sports-collection-nx), and the disc reader from [renut_nx_ultimate_installer](https://github.com/ChanseyIsTheBest/renut_nx_ultimate_installer) and [nfsmw-nx-installer](https://github.com/StevensND/nfsmw-nx-installer) | GPL 3.0 |
| `docs/icon.jpg` | Drawn for this project (`source/art`) | GPL 3.0 |

## Inside the web installer

`docs/engine` holds these parts in compiled form, so that the page can build the game. [web/README.md](web/README.md) says how they
were compiled.

| Part | Version | Licence |
|---|---|---|
| The runtime, renderer and translators | `source` in this repository | as above |
| [LLVM](https://github.com/llvm/llvm-project/releases/tag/llvmorg-19.1.7): clang and lld as WebAssembly, and clang's headers | 19.1.7 | Apache 2.0 with LLVM exception |
| [Emscripten](https://github.com/emscripten-core/emscripten) runtime in those and in the translators | | MIT |
| [devkitPro](https://github.com/devkitPro): devkitA64's libraries (GCC 16.1, newlib), libnx, deko3d | | GPL 3.0 with the GCC Runtime Library Exception, newlib's own, ISC, zlib |
| [SDL](https://libsdl.org) 2 | devkitPro's Switch port | zlib |
| [Mesa](https://mesa3d.org) (NVK), with expat, zlib and zstd | | MIT, MIT, zlib, BSD |

`docs/lib/nro.js` follows [switch-tools](https://github.com/switchbrew/switch-tools) (ISC).

The film decoder's code tables follow [Play!](https://github.com/jpd002/Play-) by Jean-Philip Desjardins (BSD 2-Clause).

No SEGA code, data, artwork or music is included. The kit has lists of numbers about the game's program: where its functions start, where
its vector unit programs lie, and how often each function ran in a recorded play.
