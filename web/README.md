# What is behind the web installer

The page in `docs` does in a browser what the port's scripts do on a PC:

1. `lib/disc.js` reads the player's disc image. `lib/build.js` checks the game's program against a SHA-256.
2. `engine/eerecomp` and `engine/vurecomp` are the port's two translators (`source/recomp`), compiled to WebAssembly. `lib/translate.js`
   runs them: the program becomes 246 C++ files, its vector unit programs another ten. Those programs were recorded while the game ran on
   a PC; here they are put together from the player's own disc, by a list of places in the game's program.
3. `engine/clang` and `engine/lld` are the compiler and linker, also WebAssembly. Each file is compiled in its own worker, with a recorded
   profile. `lib/worker.js` also changes how thread variables are found, which is different on the Switch.
4. `lib/nro.js` makes the NRO. The finished folder is written straight to where the player wants it, or into one `.zip`.

Code that is not from the game is compiled beforehand and comes with the page as `engine/alteredbeast.kit`. Nothing made from the game may
be in it. `make_kit.py` leaves such files out by name, then searches the result for pieces of the program, and stops if it finds one.

## A new version

In a folder that has built the game (`source/README.md`), with LLVM 19.1.7 for this PC next to it:

```
python web/copy_source.py <port>                                       # source/
python web/profile19.py <port> <LLVM 19 bin> <clang 23 bin> <out.profdata>   # the recorded profile for clang 19
python web/make_kit.py <port> <LLVM 19 bin> <out.profdata> docs/engine --objects <the game's objects made with clang 19>
```

Clang 19 and 23 count the same things in a function but give it a different check number, so `profile19.py` writes clang 19's numbers into
the profile. Then test the page. `compare.py` holds its program against the one `make_kit.py` linked on the PC:

```
python web/test/serve.py 8123 docs <empty folder>
node web/test/page.mjs <Edge or Chrome> http://127.0.0.1:8123/ <disc image> <profile folder>
python web/test/compare.py <that folder> <port>/build/web/ps2run.elf <disc image>
```

### The tools

clang and lld 19.1.7 are the ones of [mkdeception-nx](https://github.com/youlaX/mkdeception-nx/blob/main/web/README.md), which says how they
were compiled. The translators are compiled with Emscripten:

```
em++ recomp/vurecomp.cpp recomp/vurecomp_gen.cpp FLAGS -o vurecomp.js
em++ recomp/{main,r5900,elf,analysis,codegen,eerecomp_gen,snr2}.cpp FLAGS -o eerecomp.js

FLAGS: -std=c++20 -O2 -fexceptions -Iruntime/include -sALLOW_MEMORY_GROWTH=1 -sMAXIMUM_MEMORY=2GB -sSTACK_SIZE=8MB -sMODULARIZE=1
  -sEXPORT_ES6=1 -sENVIRONMENT=web,worker,node -sEXIT_RUNTIME=0 -sINVOKE_RUN=0 -sEXPORTED_RUNTIME_METHODS=FS,callMain -sFORCE_FILESYSTEM=1
```
