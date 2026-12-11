#!/usr/bin/env bash
# Build the _obsbot extension in-place into ./obsbot (Linux).
#
# On glibc < 2.34 (e.g. Ubuntu 20.04) the vendor libdev.so cannot load as shipped;
# the bundled copy is patched (../compat/patch_libdev.py) and libdev_compat.so is
# built next to it. Force with OBSBOT_COMPAT=1 / disable with OBSBOT_COMPAT=0.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SDK="${SDK:-$HERE/../libdev_2.1.0.10}"
COMPAT_DIR="$HERE/../compat"
PYBIND11="${PYBIND11:-$HERE/../../pybind11}"
PY="${PYTHON:-python3}"
CXX="${CXX:-g++}"

case "$(uname -m)" in
  x86_64|amd64) ARCH=x86_64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) echo "unsupported arch $(uname -m)"; exit 1 ;;
esac
LIBDIR="$SDK/linux/$ARCH-release"
EXT="$($PY -c 'import sysconfig;print(sysconfig.get_config_var("EXT_SUFFIX"))')"
PYINC="$($PY -c 'import sysconfig;print(sysconfig.get_paths()["include"])')"

if [ -z "${OBSBOT_COMPAT:-}" ]; then
  GLIBC_VER="$(getconf GNU_LIBC_VERSION | awk '{print $2}')"
  if [ "$(printf '%s\n2.34\n' "$GLIBC_VER" | sort -V | head -1)" != "2.34" ]; then
    OBSBOT_COMPAT=1
  else
    OBSBOT_COMPAT=0
  fi
  echo "glibc $GLIBC_VER -> OBSBOT_COMPAT=$OBSBOT_COMPAT"
fi

# The SDK ships libdev.so / libdev.so.1 as flattened text "symlinks"; recreate real ones.
rm -f "$HERE/obsbot/libdev_compat.so"
if [ "$OBSBOT_COMPAT" = 1 ]; then
  $PY "$COMPAT_DIR/patch_libdev.py" "$LIBDIR/libdev.so.1.0.0" "$HERE/obsbot/libdev.so.1.0.0"
  $CXX -O2 -std=c++11 -shared -fPIC -Wall "$COMPAT_DIR/libdev_compat.cpp" \
      -o "$HERE/obsbot/libdev_compat.so" -Wl,--no-as-needed -lpthread
  COMPAT_LINK=(-Wl,--no-as-needed -ldev_compat -Wl,--as-needed)
else
  cp "$LIBDIR/libdev.so.1.0.0" "$HERE/obsbot/"
  COMPAT_LINK=()
fi
ln -sf libdev.so.1.0.0 "$HERE/obsbot/libdev.so.1"
ln -sf libdev.so.1 "$HERE/obsbot/libdev.so"
$CXX -O2 -std=c++17 -shared -fPIC -fvisibility=hidden -Wall \
    -I"$PYBIND11/include" -I"$PYINC" -I"$SDK/include" \
    "$HERE/src/obsbot_py.cpp" -o "$HERE/obsbot/_obsbot$EXT" \
    -L"$HERE/obsbot" "${COMPAT_LINK[@]}" -ldev -Wl,-rpath,'$ORIGIN'
echo "built $HERE/obsbot/_obsbot$EXT"
