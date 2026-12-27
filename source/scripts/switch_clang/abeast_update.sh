#!/bin/bash
# abeast_update.sh (from the repository's folder, in devkitPro's shell, CLANG = a clang++ for Windows): builds build/switch-deko/ps2run.nro of
# Altered Beast. The game's units and the busiest engine files are compiled with clang and take the place of GCC's objects, the rest is GCC's.
# build/clangsw.sh and build/clangsw_tls.sh are the copies from this folder with the compiler's path set.
# As update.sh does for Here Comes the Pain. The profile, for the engine and the game's units, is recorded on a PC with this game (its
# opening and three scenes; the names of its functions put as the Switch's compiler writes them by profile_names.py).
export DEVKITPRO=/opt/devkitpro; W=$(cygpath -m "$PWD"); export W; B=build/switch-deko/CMakeFiles; mkdir -p build/tmp build/clang-units build/clang-rt
export TMP="$W/build/tmp" TEMP="$W/build/tmp" TMPDIR="$W/build/tmp" PROF="$W/build/profile/abeast.profdata"
[ -f "$PROF" ] || { echo "no profile: record one first ($PROF)"; exit 1; }
# an object is good while it is newer than its source, every header and the profile
NEW=$(ls -t "$PROF" $(find runtime/include runtime/src generated/ABEAST -name '*.h' -o -name '*.hpp' -o -name '*.inc') scripts/switch_clang/clangsw*.sh | head -1); export NEW
fresh() { [ $1 -nt $2 ] && [ $1 -nt "$NEW" ]; }; export -f fresh
command -v python > /dev/null || { echo "no python in the path (it finds the units that need no sticky bits)"; exit 1; }
python -I scripts/vu0_sticky.py generated/ABEAST | tr -d '\r' > build/tmp/nosticky.txt
echo "units without the sticky bits: $(grep -c '\.cpp$' build/tmp/nosticky.txt)"
one() { n=$(basename "${1%.cpp}"); o=build/clang-units/$n.o; f=; grep -qx "$1" build/tmp/nosticky.txt && f=-DPS2_VU4_NO_STICKY; fresh $o $1 && exit 0; s=clangsw.sh
  case $n in vu0_*|vu1_*) s=clangsw_tls.sh;; esac  # the vector unit programs read thread_local variables (the first build closed here)
  bash build/$s $o $1 -w "-I$W/generated/ABEAST" $f "-fprofile-instr-use=$PROF" > $o.log 2>&1 || { rm -f $o; echo "failed: $1"; exit 255; }; }
engine() { n=$(echo "${1#runtime/src/}" | tr / _); o=build/clang-rt/${n%.cpp}.o; fresh $o $1 && exit 0; s=clangsw.sh
  case ${n%.cpp} in dmac|hw|iop_kernel|iop_spu2|ipu_ipu|part|vif|system|gs_*) s=clangsw_tls.sh;; esac  # they read thread_local variables
  bash build/$s $o $1 -w -g "-I$W/runtime/src/gs/gpu/vk/include" "-I$W/runtime/src/gs/gpu/deko" "-fprofile-instr-use=$PROF" > $o.log 2>&1 || { rm -f $o; echo "failed: $1"; exit 255; }; }
export -f one engine
ls -S generated/ABEAST/*.cpp | xargs -P 8 -I{} bash -c 'one "{}"' || exit 1
for f in cop dispatch dmac hw kernel memory part vif vu_micro iop/{cdvd,cdvdfsv,cpu,hw,io,kernel,libs,mcfs,romdir,sif,sio2,spu2} ipu/{idct,ipu} system gs/{gif,gs,queue} gs/gpu/gpu; do echo runtime/src/$f.cpp; done | xargs -P 8 -I{} bash -c 'engine "{}"' || exit 1
place() { cmp -s $1 $2 || cp $1 $2; touch $2; }
for f in generated/ABEAST/*.cpp; do n=$(basename $f .cpp); mkdir -p $B/ps2game.dir/generated/ABEAST; place build/clang-units/$n.o $B/ps2game.dir/generated/ABEAST/$n.o; done
engine_target() { case $1 in iop_*) echo $B/ps2runtime.dir/runtime/src/iop/${1#iop_}.o;; ipu_*) echo $B/ps2runtime.dir/runtime/src/ipu/${1#ipu_}.o;; gs_gpu_*) echo $B/ps2runtime.dir/runtime/src/gs/gpu/${1#gs_gpu_}.o;; gs_*) echo $B/ps2runtime.dir/runtime/src/gs/${1#gs_}.o;; *) echo $B/ps2runtime.dir/runtime/src/$1.o;; esac; }
for o in build/clang-rt/*.o; do place $o $(engine_target $(basename $o .o)); done
make -C build/switch-deko -j6 ps2run_nro > build/switch_make.log 2>&1; r=$?; grep -E "error|Error|undefined" build/switch_make.log | head -20; [ $r = 0 ] || exit 1
bad=0  # a source newer than its object makes make use GCC again: every clang object must still be there
for f in generated/ABEAST/*.cpp; do n=$(basename $f .cpp); cmp -s build/clang-units/$n.o $B/ps2game.dir/generated/ABEAST/$n.o || { bad=1; echo "not clang's: $n"; }; done
for o in build/clang-rt/*.o; do cmp -s $o $(engine_target $(basename $o .o)) || { bad=1; echo "not clang's: $o"; }; done
# libnx keeps the thread's block elsewhere than clang thinks: one such read left in the program closes it on the console, never on the PC
# (_R...: the Rust library inside NVK, which the deko3d build never runs; the WWE program has the same twelve)
n=$(/opt/devkitpro/devkitA64/bin/aarch64-none-elf-objdump.exe -d --no-show-raw-insn build/switch-deko/ps2run.elf |
  awk '/^[0-9a-f]+ </{fn=$2} /tpidr_el0/ && fn !~ /^<_R/{++n; print fn > "/dev/stderr"} END{print n+0}'); echo "wrong thread_local reads in the program: $n"
[ "$n" = 0 ] || bad=1
[ $bad = 0 ] && ls -la build/switch-deko/ps2run.nro
