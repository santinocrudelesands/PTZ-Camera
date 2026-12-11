"""Open (or raise) an ffplay window showing the camera feed.

Only one ffplay per video device: if one is already running on the device,
its window is brought to the front instead of starting another.
Window handling talks to X11 directly through libX11 (no wmctrl/xdotool).
"""
import ctypes
import ctypes.util
import os
import subprocess
import time

WINDOW_TITLE = "OBSBOT feed"


# --------------------------------------------------------------------------- processes

def find_ffplay(device):
    """Return pids of running ffplay processes reading `device`."""
    pids = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as f:
                argv = f.read().split(b"\0")
        except OSError:
            continue
        if argv and os.path.basename(argv[0]) == b"ffplay" and device.encode() in argv:
            pids.append(int(entry))
    return pids


def launch_ffplay(device, size="1920x1080", fps=30):
    """Start ffplay detached, so it stays open after this script exits."""
    cmd = [
        "ffplay", "-hide_banner", "-loglevel", "error",
        "-fflags", "nobuffer", "-flags", "low_delay",
        "-window_title", WINDOW_TITLE, "-alwaysontop",
        "-f", "v4l2", "-input_format", "mjpeg", "-video_size", size, "-framerate", str(fps),
        device,
    ]
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    return p.pid


# --------------------------------------------------------------------------- X11 via ctypes

class _XClientMessageEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("window", ctypes.c_ulong),
        ("message_type", ctypes.c_ulong),
        ("format", ctypes.c_int),
        ("data", ctypes.c_long * 5),
    ]


class _XEvent(ctypes.Union):
    _fields_ = [("xclient", _XClientMessageEvent), ("pad", ctypes.c_long * 24)]


_ClientMessage = 33
_XA_CARDINAL, _XA_WINDOW = 6, 33
_EVENT_MASK = (1 << 19) | (1 << 20)  # SubstructureNotify | SubstructureRedirect
_SOURCE_PAGER = 2                    # EWMH: request comes from a pager/tool, WMs honour it


class X11:
    def __init__(self):
        name = ctypes.util.find_library("X11")
        if not name or not os.environ.get("DISPLAY"):
            raise OSError("no X11 display")
        x = self.x = ctypes.CDLL(name)
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XDefaultRootWindow.restype = ctypes.c_ulong
        x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x.XInternAtom.restype = ctypes.c_ulong
        x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x.XGetWindowProperty.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long, ctypes.c_long, ctypes.c_int,
            ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_void_p)]
        x.XFree.argtypes = [ctypes.c_void_p]
        x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long,
                                 ctypes.POINTER(_XEvent)]
        x.XFlush.argtypes = [ctypes.c_void_p]
        x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        self.dpy = x.XOpenDisplay(None)
        if not self.dpy:
            raise OSError("cannot open X display")
        self.root = x.XDefaultRootWindow(self.dpy)

    def close(self):
        if self.dpy:
            self.x.XCloseDisplay(self.dpy)
            self.dpy = None

    def atom(self, name):
        return self.x.XInternAtom(self.dpy, name.encode(), 0)

    def _prop_longs(self, win, prop, typ):
        a_type, a_fmt = ctypes.c_ulong(), ctypes.c_int()
        n, after, data = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
        status = self.x.XGetWindowProperty(self.dpy, win, self.atom(prop), 0, 4096, 0, typ,
                                           ctypes.byref(a_type), ctypes.byref(a_fmt), ctypes.byref(n),
                                           ctypes.byref(after), ctypes.byref(data))
        if status != 0 or not data.value:
            return []
        try:
            if a_fmt.value != 32:
                return []
            return list(ctypes.cast(data, ctypes.POINTER(ctypes.c_ulong))[: n.value])
        finally:
            self.x.XFree(data)

    def active_window(self):
        w = self._prop_longs(self.root, "_NET_ACTIVE_WINDOW", _XA_WINDOW)
        return w[0] if w and w[0] else None

    def windows_for_pids(self, pids):
        pids = set(pids)
        found = []
        for w in self._prop_longs(self.root, "_NET_CLIENT_LIST", _XA_WINDOW):
            p = self._prop_longs(w, "_NET_WM_PID", _XA_CARDINAL)
            if p and p[0] in pids:
                found.append(w)
        return found

    def _send(self, win, msg, *data):
        ev = _XEvent()
        ev.xclient.type = _ClientMessage
        ev.xclient.send_event = 1
        ev.xclient.window = win
        ev.xclient.message_type = self.atom(msg)
        ev.xclient.format = 32
        for i, v in enumerate(data):
            ev.xclient.data[i] = v
        self.x.XSendEvent(self.dpy, self.root, 0, _EVENT_MASK, ctypes.byref(ev))
        self.x.XFlush(self.dpy)

    def activate(self, win):
        self._send(win, "_NET_ACTIVE_WINDOW", _SOURCE_PAGER, 0, 0)

    def keep_above(self, win):
        self._send(win, "_NET_WM_STATE", 1, self.atom("_NET_WM_STATE_ABOVE"), 0, _SOURCE_PAGER)


# --------------------------------------------------------------------------- public API

class Feed:
    """Usage: f = Feed(); f.show(); ...slow setup...; f.settle()"""

    def __init__(self, device="/dev/video0"):
        self.device = device
        self.pids = []
        self.status = ""
        try:
            self.x = X11()
            self.terminal = self.x.active_window()  # the terminal we were started from
        except OSError as e:
            self.x, self.terminal = None, None
            self.status = f"(window raising unavailable: {e}) "

    def show(self):
        """Raise an existing ffplay on the device, or launch one. Returns immediately."""
        self.pids = find_ffplay(self.device)
        if self.pids:
            self.status += f"feed already open (pid {self.pids[0]}), raising it"
        else:
            self.pids = [launch_ffplay(self.device)]
            self.status += f"launched feed (pid {self.pids[0]})"

    def settle(self, timeout=5.0):
        """Wait for the feed window, put it on top, then give keyboard focus back to the terminal."""
        if not self.x or not self.pids:
            return
        deadline = time.monotonic() + timeout
        wins = []
        while time.monotonic() < deadline:
            wins = self.x.windows_for_pids(self.pids)
            if wins:
                break
            time.sleep(0.1)
        if not wins:
            self.status += "; feed window not found"
            return
        for w in wins:
            self.x.keep_above(w)
            self.x.activate(w)
        time.sleep(0.2)
        if self.terminal and self.terminal not in wins:
            self.x.activate(self.terminal)  # keys must reach control.py, not ffplay (q would close it)

    def close(self):
        if self.x:
            self.x.close()
