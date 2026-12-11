"""Minimal OBSBOT Tiny 2 Lite demo: discover, print info, nudge gimbal and zoom."""
import time
import obsbot
from obsbot import Device

devs = obsbot.Devices.get()
devs.set_dev_changed_callback(lambda sn, up: print(f"[hotplug] {sn} {'connected' if up else 'removed'}"))
devs.set_enable_mdns_scan(False)
# SDK discovers devices asynchronously (~3.5 s for a Tiny 2 Lite over UVC)
deadline = time.monotonic() + 10
while not (cams := devs.dev_list()) and time.monotonic() < deadline:
    time.sleep(0.25)
if not cams:
    raise SystemExit("No OBSBOT device found")

cam = cams[0]
print(f"{cam.name} sn={cam.sn} fw={cam.version} type={cam.product_type} mode={cam.mode}")

cam.set_status_callback(lambda s: print("[status]", s["zoom_ratio"], s["ai_mode"]))
cam.set_run_status(Device.DevStatus.Run)

print("gimbal:", cam.get_gimbal_state())
cam.set_gimbal_angle(pitch=0.0, yaw=30.0)
time.sleep(1.5)
cam.set_gimbal_speed(pitch=0, pan=40)
time.sleep(1.0)
cam.set_gimbal_speed(0, 0)
print("gimbal:", cam.get_gimbal_state())

cam.set_zoom(1.5)
time.sleep(1)
print("zoom:", cam.get_zoom())
cam.set_zoom(1.0)
cam.set_gimbal_angle(0.0, 0.0)
