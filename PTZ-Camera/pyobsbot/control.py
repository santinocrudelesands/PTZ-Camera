"""Keyboard control for an OBSBOT camera via the libdev SDK.

Run from this folder:   python3 control.py          (add --no-feed to skip the video window)
Opens the camera feed in ffplay, or raises it if it is already open.
SDK log output goes to sdk.log instead of the screen.

Keys
  arrows        pan / tilt by the current step
  [ / ]         smaller / larger step (1, 2, 5, 10, 20 degrees)
  + / -         zoom in / out by 0.1
  0             home: pan 0, tilt 0, zoom 1.0
  t             toggle AI tracking (single person) on/off
  s             re-read gimbal state from the camera
  v             bring the video feed to the front (reopen it if closed)
  q             quit
"""
import curses
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# The SDK prints to stderr from its own threads, which would scribble over the curses UI.
_log = open(os.path.join(HERE, "sdk.log"), "a")
os.dup2(_log.fileno(), 2)

import obsbot  # noqa: E402
from obsbot import Device  # noqa: E402
from feed import Feed  # noqa: E402

PAN_LIMIT = 130.0   # degrees, from the camera's UVC pan range (±468000 arc-sec)
TILT_LIMIT = 90.0   # degrees, from the UVC tilt range (±324000 arc-sec)
ZOOM_MIN, ZOOM_MAX = 1.0, 4.0
STEPS = [1, 2, 5, 10, 20]


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def find_camera(timeout=10.0):
    devs = obsbot.Devices.get()
    devs.set_enable_mdns_scan(False)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        cams = devs.dev_list()
        if cams:
            return cams[0]
        time.sleep(0.25)
    return None


def ui(scr, cam, feed):
    curses.curs_set(0)
    state = cam.get_gimbal_state()
    yaw, pitch = state.yaw_motor, state.pitch_motor
    zoom = cam.get_zoom()
    step_i = 2
    tracking = False
    msg = feed.status if feed else "ready"

    while True:
        scr.erase()
        scr.addstr(0, 0, f"{cam.name}  ({cam.product_type.name}, fw {cam.version})")
        scr.addstr(2, 0, f"target   pan(yaw) {yaw:7.1f}   tilt(pitch) {pitch:7.1f}   zoom {zoom:4.2f}")
        scr.addstr(3, 0, f"step     {STEPS[step_i]} deg      AI tracking: {'ON' if tracking else 'off'}")
        scr.addstr(5, 0, "arrows move   [ ] step   + - zoom   0 home   t track   s read   v feed   q quit")
        scr.addstr(7, 0, msg[: curses.COLS - 1])
        scr.refresh()

        k = scr.getch()
        step = STEPS[step_i]
        move = zoom_change = False

        if k in (ord("q"), 27):
            break
        elif k == curses.KEY_LEFT:
            yaw, move = clamp(yaw + step, -PAN_LIMIT, PAN_LIMIT), True
        elif k == curses.KEY_RIGHT:
            yaw, move = clamp(yaw - step, -PAN_LIMIT, PAN_LIMIT), True
        # SDK pitch is negative-up, so up arrow decreases pitch.
        elif k == curses.KEY_UP:
            pitch, move = clamp(pitch - step, -TILT_LIMIT, TILT_LIMIT), True
        elif k == curses.KEY_DOWN:
            pitch, move = clamp(pitch + step, -TILT_LIMIT, TILT_LIMIT), True
        elif k == ord("["):
            step_i = max(0, step_i - 1)
        elif k == ord("]"):
            step_i = min(len(STEPS) - 1, step_i + 1)
        elif k in (ord("+"), ord("=")):
            zoom, zoom_change = clamp(round(zoom + 0.1, 2), ZOOM_MIN, ZOOM_MAX), True
        elif k in (ord("-"), ord("_")):
            zoom, zoom_change = clamp(round(zoom - 0.1, 2), ZOOM_MIN, ZOOM_MAX), True
        elif k == ord("0"):
            yaw, pitch, zoom, move, zoom_change = 0.0, 0.0, 1.0, True, True
        elif k == ord("t"):
            tracking = not tracking
            mode = Device.AiWorkMode.Human if tracking else Device.AiWorkMode.None_
            msg = f"set_ai_mode({mode.name}) -> {cam.set_ai_mode(mode)}"
        elif k == ord("v") and feed:
            feed.status = ""
            feed.show()
            feed.settle()
            msg = feed.status
        elif k == ord("s"):
            s = cam.get_gimbal_state()
            yaw, pitch, zoom = s.yaw_motor, s.pitch_motor, cam.get_zoom()
            msg = f"read: {s}  zoom={zoom}"

        if move:
            msg = f"set_gimbal_angle(pitch={pitch:.1f}, yaw={yaw:.1f}) -> {cam.set_gimbal_angle(pitch, yaw)}"
        if zoom_change:
            msg += f"   set_zoom({zoom:.2f}) -> {cam.set_zoom(zoom)}"


def main():
    feed = None
    if "--no-feed" not in sys.argv[1:]:
        feed = Feed("/dev/video0")
        feed.show()  # starts now so the window opens while the SDK searches
    print("Looking for camera...", file=sys.stdout, flush=True)
    cam = find_camera()
    if cam is None:
        print("No OBSBOT camera found (is it plugged in? see sdk.log)")
        sys.exit(1)
    cam.set_run_status(Device.DevStatus.Run)  # wake it if asleep
    if feed:
        feed.settle()  # feed on top, keyboard focus back to this terminal
    try:
        curses.wrapper(ui, cam, feed)
    finally:
        if feed:
            feed.close()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc(file=sys.stdout)  # stderr is redirected to sdk.log
        sys.exit(1)
