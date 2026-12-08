#!/usr/bin/env bash
# Leaves the original NOS3 build as is and makes three modified copies with the same compile options in live_ot/runtime/nos3/.
#   standalone                     CryptoLib standalone (UDP). Linked against the original libcryptolib.so
#   lib/libgeneric_radio_sim.so    generic radio simulator plugin (UDP)
#   lib/libnos_time_driver.so      NOS3 time driver without drift
# Why: NOS3 1.7.4 builds CryptoLib↔radio-sim over TCP (STANDALONE_TCP=1, TCP_GROUND=1). The satellite link is open only during a pass,
# and in TCP mode CryptoLib exits if it cannot connect at start. Only these two values are set to 0.
# The time driver sends a tick after 10 ms and resets its reference time to now (_then = _now). So the few µs past 10 ms
# add up on every tick and the NOS3 clock runs slower than the wall clock (measured 2026-11-16: 0.78 s in 36 min, 42 position difference 6 km). The reference time
# is changed to scheduled time + interval. When more than 1 s behind (after a pause, etc.), it does not catch up but resets to now
# Compiled inside the NOS3 image (ivvitc/nos3-64) (under a minute).
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/../scripts/env.sh"
NOS3_DIR="${NOS3_DIR:-$HOME/nos3}"
OUT="$LIVE_RUNTIME/nos3"   # nos3.sh looks here
DBOX="$(sed -n 's/^ *DBOX="\(.*\)"/\1/p' "$NOS3_DIR/scripts/env.sh" | head -1)"
mkdir -p "$OUT/lib" "$OUT/obj"

cmake_flag() {  # One value from CMake flags.make: cmake_flag file name
    sed -n "s/^$2 = //p" "$1"
}
RADIO_CMAKE="$NOS3_DIR/sims/build/generic_radio/CMakeFiles/generic_radio_sim.dir"   # radio simulator plugin
TIME_CMAKE="$NOS3_DIR/sims/build/nos_time_driver/CMakeFiles/nos_time_driver.dir"     # time driver plugin
CRYPTO_CMAKE="$NOS3_DIR/gsw/build/support/CMakeFiles/standalone.dir"               # CryptoLib standalone

# Same compile command as the original with only the TCP flags set to 0. The link command changes only the output path
RADIO_CXX="c++ $(cmake_flag "$RADIO_CMAKE/flags.make" CXX_DEFINES | sed 's/-DTCP_GROUND=1/-DTCP_GROUND=0/') $(cmake_flag "$RADIO_CMAKE/flags.make" CXX_INCLUDES) $(cmake_flag "$RADIO_CMAKE/flags.make" CXX_FLAGS)"
RADIO_LINK="$(sed "s# -o libgeneric_radio_sim.so # -o $OUT/lib/libgeneric_radio_sim.so #; s#CMakeFiles/generic_radio_sim.dir/src/\([a-z0-9_]*\)\.cpp\.o#$OUT/obj/\1.o#g" "$RADIO_CMAKE/link.txt")"
CRYPTO_CC="cc $(cmake_flag "$CRYPTO_CMAKE/flags.make" C_DEFINES | sed 's/-DSTANDALONE_TCP=1/-DSTANDALONE_TCP=0/') $(cmake_flag "$CRYPTO_CMAKE/flags.make" C_INCLUDES) $(cmake_flag "$CRYPTO_CMAKE/flags.make" C_FLAGS)"
if ! grep -q "TCP_GROUND=0" <<<"$RADIO_CXX" || ! grep -q "STANDALONE_TCP=0" <<<"$CRYPTO_CC"; then
    echo "Could not find the TCP flags in the compile options" >&2
    exit 1
fi
TIME_CXX="c++ $(cmake_flag "$TIME_CMAKE/flags.make" CXX_DEFINES) $(cmake_flag "$TIME_CMAKE/flags.make" CXX_INCLUDES) $(cmake_flag "$TIME_CMAKE/flags.make" CXX_FLAGS)"
TIME_LINK="$(sed "s# -o libnos_time_driver.so # -o $OUT/lib/libnos_time_driver.so #; s#CMakeFiles/nos_time_driver.dir/src/time_driver.cpp.o#$OUT/obj/time_driver.o#" "$TIME_CMAKE/link.txt")"

# Fix the tick reference time in the copy of the time driver source (stops if the original line is not found)
mkdir -p "$OUT/src"
python3 - "$NOS3_DIR/sims/nos_time_driver/src/time_driver.cpp" "$OUT/src/time_driver.cpp" <<'PY'
import re, sys
src = open(sys.argv[1], encoding="utf-8").read()
fixed, n = re.subn(r"(int64_t ticks_per_second = 1000000/_real_microseconds_per_tick;\s*\n(\s*))_then = _now;",
                   lambda m: m.group(1) + "/* dtwin: the next tick is the scheduled time of this tick + interval (drift does not build up) */\n"
                   + m.group(2) + "_then.tv_usec += _real_microseconds_per_tick;\n"
                   + m.group(2) + "while (_then.tv_usec >= 1000000) { _then.tv_usec -= 1000000; _then.tv_sec++; }\n"
                   + m.group(2) + "if (time_diff() > 1000000.0) _then = _now;   /* resync when more than 1 s behind */", src)
if n != 1:
    sys.exit("Could not find the line to fix (_then = _now) in the time driver source")
open(sys.argv[2], "w", encoding="utf-8").write(fixed)
PY

cat > "$OUT/build.sh" <<SH
set -eu
cd $NOS3_DIR/sims/build/generic_radio
for s in generic_radio_hardware_model generic_radio_42_data_provider generic_radio_data_provider generic_radio_data_point; do
  $RADIO_CXX -c $NOS3_DIR/components/generic_radio/sim/src/\$s.cpp -o $OUT/obj/\$s.o
done
$RADIO_LINK
cd $NOS3_DIR/sims/build/nos_time_driver
$TIME_CXX -c $OUT/src/time_driver.cpp -o $OUT/obj/time_driver.o
$TIME_LINK
cd $NOS3_DIR/gsw/build/support
$CRYPTO_CC -c $NOS3_DIR/components/cryptolib/support/standalone/standalone.c -o $OUT/obj/standalone.o
cc -g $OUT/obj/standalone.o -o $OUT/standalone -Wl,-rpath,$NOS3_DIR/gsw/build/src $NOS3_DIR/gsw/build/src/libcryptolib.so -lpthread -lgcrypt
SH
docker run --rm -u "$(id -u):$(id -g)" -v "$NOS3_DIR:$NOS3_DIR:ro" -v "$OUT:$OUT" "$DBOX" bash "$OUT/build.sh"
ls -la "$OUT/standalone" "$OUT/lib/libgeneric_radio_sim.so" "$OUT/lib/libnos_time_driver.so"
