// libdev_compat: the symbols libdev.so (built on glibc 2.34 / GCC 12) uses that
// do not exist on Ubuntu 20.04 (glibc 2.31, libstdc++ from GCC 9/10).
//
// Use together with a libdev.so processed by patch_libdev.py, and link it into
// whatever links libdev (with --no-as-needed) so it is in libdev's lookup scope:
//
//   g++ -shared -fPIC -O2 libdev_compat.cpp -o libdev_compat.so -Wl,--no-as-needed -lpthread
//   g++ app.cpp -L. -Wl,--no-as-needed -ldev_compat -Wl,--as-needed -ldev -Wl,-rpath,'$ORIGIN'
//
// On a newer system the real glibc / libstdc++ definitions take precedence, so
// the shim is harmless there. Do not include <sys/stat.h> here: glibc 2.31 declares
// stat() as an inline wrapper, which would clash with the definition below.

#include <cstring>
#include <exception>
#include <new>
#include <sys/syscall.h>
#include <unistd.h>

#define COMPAT_EXPORT __attribute__((visibility("default")))

struct stat;

extern "C" {

// glibc 2.32: libstdc++ (GCC 11+) inline code reads this to skip atomic refcounts.
// 0 means "maybe multi-threaded", which is always safe.
COMPAT_EXPORT char __libc_single_threaded = 0;

// glibc 2.33 exports stat() as a real function; 2.31 only has __xstat().
// The kernel's struct stat matches glibc's on x86_64 and aarch64.
COMPAT_EXPORT int stat(const char *path, struct stat *buf)
{
	return static_cast<int>(syscall(SYS_newfstatat, -100 /* AT_FDCWD */, path, buf, 0));
}

} // extern "C"

namespace std {

#if !defined(_GLIBCXX_RELEASE) || _GLIBCXX_RELEASE < 11
// GLIBCXX_3.4.29 (GCC 11).
[[noreturn]] COMPAT_EXPORT void __throw_bad_array_new_length();
void __throw_bad_array_new_length()
{
	throw bad_array_new_length();
}
#endif

#if !defined(_GLIBCXX_RELEASE) || _GLIBCXX_RELEASE < 12
// CXXABI_1.3.13 (GCC 12) exports these; older libstdc++ keeps them hidden.
// Express them through the exported copy constructor and destructor.
namespace __exception_ptr {

void exception_ptr::_M_addref() noexcept
{
	alignas(exception_ptr) unsigned char raw[sizeof(exception_ptr)];
	::new (static_cast<void *>(raw)) exception_ptr(*this); // +1 reference, deliberately never destroyed
}

void exception_ptr::_M_release() noexcept
{
	alignas(exception_ptr) unsigned char raw[sizeof(exception_ptr)];
	std::memcpy(raw, static_cast<void *>(this), sizeof(raw));
	reinterpret_cast<exception_ptr *>(raw)->~exception_ptr(); // -1 reference
}

} // namespace __exception_ptr
#endif

} // namespace std
