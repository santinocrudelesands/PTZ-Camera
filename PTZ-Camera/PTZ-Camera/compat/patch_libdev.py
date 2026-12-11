#!/usr/bin/env python3
"""Make the vendor libdev.so load on older glibc / libstdc++ (e.g. Ubuntu 20.04).

OBSBOT ships libdev.so built on glibc 2.34 + GCC 12, so on Ubuntu 20.04
(glibc 2.31, libstdc++ GLIBCXX_3.4.28) the loader refuses it:

    version `GLIBC_2.34' not found / version `GLIBCXX_3.4.30' not found

Almost every symbol behind those versions exists on 20.04 under an older
version tag (glibc 2.34 merely re-versioned the pthread_* functions when it
merged libpthread into libc).  This script edits a copy of the library:

  * every undefined symbol that requires a version newer than the target gets
    its version requirement cleared, so it binds to whatever version the
    system provides;
  * those newer version requirements are marked VER_FLG_WEAK, so ld.so no
    longer aborts when libc.so.6 / libstdc++.so.6 lack them.

The few symbols that do not exist at all on the target (stat,
__libc_single_threaded, std::__throw_bad_array_new_length and
std::exception_ptr::_M_addref/_M_release) are supplied by libdev_compat.so
(libdev_compat.cpp), which the program must link next to libdev.

Pure standard library, works with any Python >= 3.6.  Patching is idempotent.

usage: patch_libdev.py IN.so OUT.so [--glibc 2.31] [--glibcxx 3.4.28] [--cxxabi 1.3.12]
"""
import argparse
import shutil
import struct
import sys

SHT_DYNSYM = 11
SHT_GNU_VERNEED = 0x6FFFFFFE
SHT_GNU_VERSYM = 0x6FFFFFFF
VER_FLG_WEAK = 0x2
VER_NDX_GLOBAL = 1

# Symbols the compat shim provides (everything else must exist on the target
# under an older version, which is the case for Ubuntu 20.04).
SHIM_SYMBOLS = {
    "stat",
    "__libc_single_threaded",
    "_ZSt28__throw_bad_array_new_lengthv",
    "_ZNSt15__exception_ptr13exception_ptr9_M_addrefEv",
    "_ZNSt15__exception_ptr13exception_ptr10_M_releaseEv",
}


def vtuple(s):
    return tuple(int(x) for x in s.split("."))


def cstr(buf, off):
    end = buf.index(b"\0", off)
    return buf[off:end].decode()


def patch(data, limits):
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        sys.exit("error: only 64-bit little-endian ELF files are supported")
    (e_shoff,) = struct.unpack_from("<Q", data, 0x28)
    e_shentsize, e_shnum = struct.unpack_from("<HH", data, 0x3A)

    shdrs = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        _, typ, _, _, s_off, s_size, link, info, _, entsize = struct.unpack_from("<IIQQQQIIQQ", data, off)
        shdrs.append(dict(type=typ, offset=s_off, size=s_size, link=link, info=info, entsize=entsize))

    def find(t):
        found = [s for s in shdrs if s["type"] == t]
        if not found:
            sys.exit("error: section type 0x%x not found (stripped section headers?)" % t)
        return found[0]

    dynsym, versym, verneed = find(SHT_DYNSYM), find(SHT_GNU_VERSYM), find(SHT_GNU_VERNEED)
    dynstr = shdrs[dynsym["link"]]["offset"]
    vstr = shdrs[verneed["link"]]["offset"]

    # Walk Verneed/Vernaux: weaken too-new versions, remember their indexes.
    too_new = {}  # version index -> "LIB:VERSION"
    off = verneed["offset"]
    for _ in range(verneed["info"]):
        _, vn_cnt, vn_file, vn_aux, vn_next = struct.unpack_from("<HHIII", data, off)
        lib = cstr(data, vstr + vn_file)
        aux = off + vn_aux
        for _ in range(vn_cnt):
            _, flags, other, name_off, next_aux = struct.unpack_from("<IHHII", data, aux)
            name = cstr(data, vstr + name_off)
            prefix, _, ver = name.partition("_")
            if prefix in limits and ver[:1].isdigit() and vtuple(ver) > limits[prefix]:
                too_new[other] = "%s:%s" % (lib, name)
                struct.pack_into("<H", data, aux + 4, flags | VER_FLG_WEAK)
            aux += next_aux
            if not next_aux:
                break
        off += vn_next
        if not vn_next:
            break

    # Clear the version on undefined symbols that need one of those versions.
    cleared = []
    count = dynsym["size"] // dynsym["entsize"]
    for i in range(count):
        st_name, _, _, st_shndx = struct.unpack_from("<IBBH", data, dynsym["offset"] + i * dynsym["entsize"])
        vs_off = versym["offset"] + 2 * i
        (vs,) = struct.unpack_from("<H", data, vs_off)
        if st_shndx == 0 and (vs & 0x7FFF) in too_new:
            cleared.append((cstr(data, dynstr + st_name), too_new[vs & 0x7FFF]))
            struct.pack_into("<H", data, vs_off, VER_NDX_GLOBAL)
    return sorted(set(too_new.values())), cleared


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--glibc", default="2.31", help="newest GLIBC_ version on the target (default: 2.31, Ubuntu 20.04)")
    ap.add_argument("--glibcxx", default="3.4.28", help="newest GLIBCXX_ version on the target (default: 3.4.28)")
    ap.add_argument("--cxxabi", default="1.3.12", help="newest CXXABI_ version on the target (default: 1.3.12)")
    ap.add_argument("-q", "--quiet", action="store_true")
    a = ap.parse_args()

    limits = {"GLIBC": vtuple(a.glibc), "GLIBCXX": vtuple(a.glibcxx), "CXXABI": vtuple(a.cxxabi)}
    with open(a.input, "rb") as f:
        data = bytearray(f.read())
    versions, cleared = patch(data, limits)

    tmp = a.output + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    shutil.copymode(a.input, tmp)
    shutil.move(tmp, a.output)

    if not a.quiet:
        print("patch_libdev: %s -> %s" % (a.input, a.output))
        if versions:
            print("  weakened version requirements: " + ", ".join(versions))
        for name, ver in cleared:
            src = "libdev_compat" if name in SHIM_SYMBOLS else "system (older version)"
            print("  %-55s %-28s -> %s" % (name, ver, src))
        if not versions and not cleared:
            print("  nothing to patch (already patched, or already compatible)")


if __name__ == "__main__":
    main()
