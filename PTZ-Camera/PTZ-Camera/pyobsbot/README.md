# pyobsbot — pybind11 bindings for OBSBOT libdev 2.1.0.10 (PoC)

Hand-written pybind11 wrapper around the Tiny 2 / Tiny 2 Lite parts of the SDK.

    conda env create -f ../environment.yml && conda activate ptz-camera   # Python 3.12
    ./build.sh                       # needs g++; uses ../../pybind11 (needs Python >= 3.9) and ../libdev_2.1.0.10
    PYTHONPATH=. python3 example.py  # needs a camera plugged in
    python3 control.py               # keyboard control; opens/raises the ffplay feed (--no-feed to skip)

`feed.py` finds an ffplay already reading the device, or launches one. It raises the window through libX11 (ctypes), so no wmctrl or xdotool is needed.

Layout: `src/obsbot_py.cpp` (bindings) → `obsbot/_obsbot*.so` + bundled `libdev.so.1` (rpath `$ORIGIN`).

Ubuntu 20.04: the vendor libdev needs glibc 2.34. On older glibc `build.sh` bundles a patched libdev and
`libdev_compat.so` instead (see `../compat/README.md`). Rebuild on the target machine; set `OBSBOT_COMPAT=1|0` to force it on or off.

Conventions
- Setters return the SDK's int code (0 = OK, -1 = error).
- Getters with out-params return the value and raise `RuntimeError` on failure.
- Every device call releases the GIL. SDK callbacks run on SDK threads and take the GIL themselves.
- An `atexit` hook clears the callbacks and calls `Devices.close()` so shutdown doesn't crash.

Notes
- The SDK's `linux/*/libdev.so` and `libdev.so.1` are flattened text files, not symlinks. `build.sh` recreates them.
- Only about 30 of the roughly 600 `Device` methods are bound. Add more in `src/obsbot_py.cpp` as needed.
