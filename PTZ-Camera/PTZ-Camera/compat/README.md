# Ubuntu 20.04 (glibc < 2.34) support for libdev

The vendor `libdev.so` 2.1.0.10 was built on glibc 2.34 / GCC 12. On Ubuntu 20.04
(glibc 2.31, libstdc++ `GLIBCXX_3.4.28`) it fails to load with
`version 'GLIBC_2.34' not found` / `version 'GLIBCXX_3.4.30' not found`.

Nothing has to be upgraded on the system. Two files fix it:

- `patch_libdev.py` edits a **copy** of `libdev.so.1.0.0` (the vendor file is never touched).
  For every symbol that requires a newer version than 20.04 has, it clears the version
  so the symbol binds to the system's older one. For example, glibc 2.34 only
  re-versioned `pthread_create` and friends when it merged libpthread into libc. It also
  marks those version requirements weak so `ld.so` stops rejecting the library.
  Pure stdlib, any `python3`, idempotent.
- `libdev_compat.cpp` builds `libdev_compat.so`, which provides the 5 symbols that do not exist
  on 20.04 at all: `stat`, `__libc_single_threaded`, `std::__throw_bad_array_new_length`,
  `std::exception_ptr::_M_addref` / `_M_release`. Link it right before `libdev`, with `--no-as-needed`.

Both build paths detect glibc < 2.34 automatically:

    # Python bindings (Python 3.12 env, see ../environment.yml)
    conda env create -f ../environment.yml && conda activate ptz-camera
    ../pyobsbot/build.sh                     # OBSBOT_COMPAT=1 / 0 to force

    # C++ sample (CMake 3.16, GCC 9 on 20.04 are fine)
    cmake -S ../libdev_2.1.0.10/OBSBOT_Sample -B build -DCMAKE_BUILD_TYPE=Release   # -DOBSBOT_GLIBC_COMPAT=ON|OFF|AUTO
    cmake --build build
    ../libdev_2.1.0.10/OBSBOT_Sample/cmake-build-release/linux/x86_64/OBSBOT_Sample

Your own program needs the same link line:

    python3 patch_libdev.py <sdk>/linux/x86_64-release/libdev.so.1.0.0 out/libdev.so.1.0.0
    ln -sf libdev.so.1.0.0 out/libdev.so.1 && ln -sf libdev.so.1 out/libdev.so
    g++ -shared -fPIC -O2 libdev_compat.cpp -o out/libdev_compat.so -Wl,--no-as-needed -lpthread
    g++ app.cpp -I<sdk>/include -Lout -Wl,--no-as-needed -ldev_compat -Wl,--as-needed -ldev -Wl,-rpath,'$ORIGIN'

The same applies to arm64 (e.g. Jetson on 20.04): use `linux/arm64-release`.
