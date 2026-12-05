#!/usr/bin/env bash
# Build the _obsbot extension in-place into ./obsbot (Linux).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SDK="${SDK:-$HERE/../libdev_2.1.0.10}"
PYBIND11="${PYBIND11:-$HERE/../../pybind11}"
PY="${PYTHON:-python3}"

case "$(uname -m)" in
  x86_64|amd64) ARCH=x86_64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) echo "unsupported arch $(uname -m)"; exit 1 ;;
esac
LIBDIR="$SDK/linux/$ARCH-release"
EXT="$($PY -c 'import sysconfig;print(sysconfig.get_config_var("EXT_SUFFIX"))')"
PYINC="$($PY -c 'import sysconfig;print(sysconfig.get_paths()["include"])')"

# The SDK ships libdev.so / libdev.so.1 as flattened text "symlinks"; recreate real ones.
cp "$LIBDIR/libdev.so.1.0.0" "$HERE/obsbot/"
ln -sf libdev.so.1.0.0 "$HERE/obsbot/libdev.so.1"
ln -sf libdev.so.1 "$HERE/obsbot/libdev.so"
g++ -O2 -std=c++17 -shared -fPIC -fvisibility=hidden -Wall \
    -I"$PYBIND11/include" -I"$PYINC" -I"$SDK/include" \
    "$HERE/src/obsbot_py.cpp" -o "$HERE/obsbot/_obsbot$EXT" \
    -L"$HERE/obsbot" -ldev -Wl,-rpath,'$ORIGIN'
echo "built $HERE/obsbot/_obsbot$EXT"
