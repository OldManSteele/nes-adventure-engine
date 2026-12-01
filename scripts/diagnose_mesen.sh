#!/bin/sh
# Diagnostic for headless Mesen on a CI runner. Prints what the emulator does with a trivial script.
# Safe to run anywhere; it does not fail the job.
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
"$PY" -m nesbuild setup-tools
"$PY" -m nesbuild build-spike --out build/diag
EXE=$("$PY" -c "from nesbuild.tools import mesen_executable; print(mesen_executable())")
echo "executable: $EXE"
file "$EXE" 2>/dev/null | head -1
echo "--- missing shared libraries:"
ldd "$EXE" 2>&1 | grep -i "not found" || echo "(none reported)"
cat > build/diag/t.lua <<'LUA'
print("DIAG script started")
local n = 0
emu.addEventCallback(function() n = n + 1; if n == 5 then print("DIAG 5 frames"); emu.stop(0) end end, emu.eventType.endFrame)
LUA
run() {
  label=$1; shift
  echo "=== $label"
  env "$@" timeout 30 "$EXE" --testRunner --enableStdout --timeout=15 --doNotSaveSettings build/diag/spike.nes build/diag/t.lua 2>&1 | tail -12
  echo "exit status: $?"
}
run "default" A=1
run "dummy audio and video, invariant globalization" SDL_AUDIODRIVER=dummy SDL_VIDEODRIVER=dummy DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1
exit 0
