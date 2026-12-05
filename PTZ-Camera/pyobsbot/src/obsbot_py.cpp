// Proof-of-concept pybind11 bindings for the OBSBOT libdev SDK (2.1.0.10).
// Curated subset aimed at the Tiny 2 / Tiny 2 Lite.

#include <pybind11/pybind11.h>
#include <pybind11/functional.h>
#include <pybind11/stl.h>

#include <cstring>
#include <memory>
#include <mutex>
#include <string>

#include <dev/devs.hpp>

namespace py = pybind11;
using release_gil = py::call_guard<py::gil_scoped_release>;

namespace {

// Raise on SDK error codes for getters that return a value.
void check(int32_t ret, const char *what)
{
	if (ret != RM_RET_OK)
		throw std::runtime_error(std::string(what) + " failed (ret=" + std::to_string(ret) + ")");
}

// Python callbacks are stored here so we can drop them before interpreter
// shutdown; SDK worker threads may otherwise call into a dead interpreter.
std::mutex g_cb_mutex;
py::object g_dev_changed_cb;

py::dict tiny_status_to_dict(const Device::CameraStatus *s)
{
	const auto &t = s->tiny;
	py::dict d;
	d["ai_target"] = t.ai_target;
	d["zoom_ratio"] = t.zoom_ratio;
	d["hdr"] = t.hdr;
	d["face_ae"] = t.face_ae;
	d["dev_status"] = t.dev_status;
	d["auto_sleep_time"] = t.auto_sleep_time;
	d["vertical"] = t.vertical;
	d["face_auto_focus"] = t.face_auto_focus;
	d["auto_focus"] = t.auto_focus;
	d["manual_focus_value"] = t.manual_focus_value;
	d["fov"] = t.fov;
	d["image_flip_hor"] = t.image_flip_hor;
	d["ai_mode"] = t.ai_mode;
	d["ai_sub_mode"] = t.ai_sub_mode;
	d["hdr_support"] = t.hdr_support;
	d["fps"] = t.fps;
	return d;
}

} // namespace

PYBIND11_MODULE(_obsbot, m)
{
	m.doc() = "Low-level pybind11 bindings for OBSBOT libdev";
	m.attr("RET_OK") = RM_RET_OK;
	m.attr("RET_ERR") = RM_RET_ERR;
	m.def("lib_version", &get_dll_ver);

	py::enum_<ObsbotProductType>(m, "ProductType")
		.value("Tiny", ObsbotProdTiny)
		.value("Tiny4k", ObsbotProdTiny4k)
		.value("Tiny2", ObsbotProdTiny2)
		.value("Tiny2Lite", ObsbotProdTiny2Lite)
		.value("TailAir", ObsbotProdTailAir)
		.value("Meet", ObsbotProdMeet)
		.value("Meet4k", ObsbotProdMeet4k)
		.value("Me", ObsbotProdMe)
		.value("HDMIBox", ObsbotProdHDMIBox)
		.value("NDIBox", ObsbotProdNDIBox)
		.value("Meet2", ObsbotProdMeet2)
		.value("Tail2", ObsbotProdTail2)
		.value("TinySE", ObsbotProdTinySE)
		.value("MeetSE", ObsbotProdMeetSE)
		.value("Tail2S", ObsbotProdTail2S)
		.value("Tiny3", ObsbotProdTiny3)
		.value("Tiny3Lite", ObsbotProdTiny3Lite)
		.value("Unknown", ObsbotProdButt);

	py::class_<Device, std::shared_ptr<Device>> dev(m, "Device");

	py::enum_<Device::DevMode>(dev, "DevMode")
		.value("Uvc", Device::DevModeUvc)
		.value("Net", Device::DevModeNet)
		.value("Mtp", Device::DevModeMtp)
		.value("Ble", Device::DevModeBle)
		.value("Serial", Device::DevModeSerial);

	py::enum_<Device::DevStatus>(dev, "DevStatus")
		.value("Err", Device::DevStatusErr)
		.value("Run", Device::DevStatusRun)
		.value("Sleep", Device::DevStatusSleep)
		.value("Privacy", Device::DevStatusPrivacy);

	py::enum_<Device::FovType>(dev, "FovType")
		.value("Wide86", Device::FovType86)
		.value("Medium78", Device::FovType78)
		.value("Narrow65", Device::FovType65);

	py::enum_<Device::AiWorkModeType>(dev, "AiWorkMode")
		.value("None_", Device::AiWorkModeNone)
		.value("Group", Device::AiWorkModeGroup)
		.value("Human", Device::AiWorkModeHuman)
		.value("Hand", Device::AiWorkModeHand)
		.value("WhiteBoard", Device::AiWorkModeWhiteBoard)
		.value("Desk", Device::AiWorkModeDesk);

	py::enum_<Device::AiVerticalTrackType>(dev, "AiVerticalTrack")
		.value("Standard", Device::AiVTrackStandard)
		.value("Headroom", Device::AiVTrackHeadroom)
		.value("Motion", Device::AiVTrackMotion);

	py::enum_<Device::ZoomRelativeType>(dev, "ZoomRelative")
		.value("Out", Device::ZoomRelativeTypeOut)
		.value("Stop", Device::ZoomRelativeTypeStop)
		.value("In", Device::ZoomRelativeTypeIn);

	py::class_<Device::AiGimbalStateInfo>(dev, "GimbalState")
		.def_readonly("roll_euler", &Device::AiGimbalStateInfo::roll_euler)
		.def_readonly("pitch_euler", &Device::AiGimbalStateInfo::pitch_euler)
		.def_readonly("yaw_euler", &Device::AiGimbalStateInfo::yaw_euler)
		.def_readonly("roll_motor", &Device::AiGimbalStateInfo::roll_motor)
		.def_readonly("pitch_motor", &Device::AiGimbalStateInfo::pitch_motor)
		.def_readonly("yaw_motor", &Device::AiGimbalStateInfo::yaw_motor)
		.def_readonly("roll_v", &Device::AiGimbalStateInfo::roll_v)
		.def_readonly("pitch_v", &Device::AiGimbalStateInfo::pitch_v)
		.def_readonly("yaw_v", &Device::AiGimbalStateInfo::yaw_v)
		.def("__repr__", [](const Device::AiGimbalStateInfo &g) {
			return "GimbalState(yaw=" + std::to_string(g.yaw_motor) + ", pitch=" + std::to_string(g.pitch_motor) +
			       ", roll=" + std::to_string(g.roll_motor) + ")";
		});

	py::class_<Device::PresetPosInfo>(dev, "PresetPosInfo")
		.def(py::init([]() {
			auto *p = new Device::PresetPosInfo();
			std::memset(p, 0, sizeof(*p));
			return p;
		}))
		.def_readwrite("id", &Device::PresetPosInfo::id)
		.def_readwrite("roll", &Device::PresetPosInfo::roll)
		.def_readwrite("pitch", &Device::PresetPosInfo::pitch)
		.def_readwrite("yaw", &Device::PresetPosInfo::yaw)
		.def_readwrite("zoom", &Device::PresetPosInfo::zoom)
		.def_property(
			"name", [](const Device::PresetPosInfo &p) { return std::string(p.name, p.name_len); },
			[](Device::PresetPosInfo &p, const std::string &s) {
				size_t n = std::min(s.size(), sizeof(p.name));
				std::memcpy(p.name, s.data(), n);
				p.name_len = static_cast<int32_t>(n);
			});

	dev
		// --- identity ---
		.def_property_readonly("sn", &Device::devSn)
		.def_property_readonly("name", [](Device &d) { return d.devName(); })
		.def_property_readonly("version", &Device::devVersion)
		.def_property_readonly("product_type", &Device::productType)
		.def_property_readonly("mode", &Device::devMode)
		.def_property_readonly("is_inited", &Device::isInited)

		// --- power ---
		.def("set_run_status", &Device::cameraSetDevRunStatusR, py::arg("status"), release_gil())

		// --- gimbal ---
		.def("set_gimbal_angle", &Device::aiSetGimbalMotorAngleR, py::arg("pitch"), py::arg("yaw"),
		     py::arg("roll") = -1000.f, release_gil(), "Move gimbal to absolute motor angles (degrees).")
		.def("set_gimbal_speed", &Device::aiSetGimbalSpeedCtrlR, py::arg("pitch"), py::arg("pan"),
		     py::arg("roll") = 0.0, release_gil(), "Move gimbal at a speed; call with zeros to stop.")
		.def(
			"get_gimbal_state",
			[](Device &d) {
				Device::AiGimbalStateInfo s{};
				int32_t ret;
				{
					py::gil_scoped_release nogil;
					ret = d.aiGetGimbalStateR(&s); // Block by default
				}
				check(ret, "aiGetGimbalStateR");
				return s;
			})
		.def("reset_gimbal_to_boot_pos", [](Device &d) { return d.aiTrgGimbalBootPosR(); }, release_gil())
		.def("set_gimbal_boot_pos", [](Device &d, const Device::PresetPosInfo &p) {
			return d.aiSetGimbalBootPosR(p);
		}, release_gil())

		// --- presets ---
		.def("add_preset", [](Device &d, Device::PresetPosInfo p) { return d.aiAddGimbalPresetR(&p); },
		     release_gil())
		.def("goto_preset", &Device::aiTrgGimbalPresetR, py::arg("pos_id"), release_gil())
		.def("delete_preset", &Device::aiDelGimbalPresetR, py::arg("pos_id"), release_gil())

		// --- zoom ---
		.def("set_zoom", &Device::cameraSetZoomAbsoluteR, py::arg("zoom"), py::arg("speed") = -1, release_gil(),
		     "Absolute zoom, 1.0 ~ 2.0 (Tiny2 up to 4.0).")
		.def(
			"get_zoom",
			[](Device &d) {
				float z = 0;
				int32_t ret;
				{
					py::gil_scoped_release nogil;
					ret = d.cameraGetZoomAbsoluteR(z);
				}
				check(ret, "cameraGetZoomAbsoluteR");
				return z;
			})
		.def("zoom_relative", &Device::cameraSetZoomRelativeR, py::arg("direction"), release_gil())

		// --- AI / imaging ---
		.def("set_ai_mode", &Device::cameraSetAiModeU, py::arg("mode"), py::arg("sub_mode") = 0, release_gil())
		.def("set_ai_enabled", &Device::aiSetEnabledR, py::arg("enabled"), release_gil())
		.def("set_tracking_mode", &Device::aiSetTrackingModeR, py::arg("mode"), release_gil())
		.def("set_target_select", &Device::aiSetTargetSelectR, py::arg("flag"), release_gil())
		.def("set_fov", &Device::cameraSetFovU, py::arg("fov"), release_gil())
		.def("set_face_focus", &Device::cameraSetFaceFocusR, py::arg("enable"), release_gil())
		.def("set_face_ae", &Device::cameraSetFaceAER, py::arg("face_ae"), release_gil())
		.def("set_mirror_flip", &Device::cameraSetMirrorFlipR, py::arg("mirror_flip"), release_gil())

		// --- status callback: SDK thread -> Python ---
		.def(
			"set_status_callback",
			[](std::shared_ptr<Device> d, py::object cb) {
				if (cb.is_none()) {
					d->enableDevStatusCallback(false);
					d->setDevStatusCallbackFunc(nullptr, nullptr);
					return;
				}
				// Keep the Python callable alive inside a shared_ptr whose deleter takes the GIL.
				auto holder = std::shared_ptr<py::object>(new py::object(cb), [](py::object *o) {
					py::gil_scoped_acquire gil;
					delete o;
				});
				d->setDevStatusCallbackFunc(
					[holder](void *, const void *data) {
						if (!data || !Py_IsInitialized())
							return;
						py::gil_scoped_acquire gil;
						try {
							(*holder)(tiny_status_to_dict(static_cast<const Device::CameraStatus *>(data)));
						} catch (py::error_already_set &e) {
							e.discard_as_unraisable("obsbot status callback");
						}
					},
					nullptr);
				d->enableDevStatusCallback(true);
			},
			py::arg("callback"), "Register f(status: dict) called from an SDK thread; pass None to clear.");

	py::class_<Devices, std::unique_ptr<Devices, py::nodelete>>(m, "Devices")
		.def_static("get", &Devices::get, py::return_value_policy::reference)
		.def("close", &Devices::close, release_gil())
		.def("set_enable_mdns_scan", &Devices::setEnableMdnsScan)
		.def("dev_num", &Devices::getDevNum)
		.def("dev_list", [](Devices &ds) {
			auto l = ds.getDevList();
			return std::vector<std::shared_ptr<Device>>(l.begin(), l.end());
		})
		.def("get_by_sn", &Devices::getDevBySn, py::arg("sn"))
		.def(
			"set_dev_changed_callback",
			[](Devices &ds, py::object cb) {
				{
					std::lock_guard<std::mutex> lk(g_cb_mutex);
					g_dev_changed_cb = cb;
				}
				ds.setDevChangedCallback(
					[](std::string sn, bool connected, void *) {
						if (!Py_IsInitialized())
							return;
						py::gil_scoped_acquire gil;
						py::object f;
						{
							std::lock_guard<std::mutex> lk(g_cb_mutex);
							f = g_dev_changed_cb;
						}
						if (!f || f.is_none())
							return;
						try {
							f(sn, connected);
						} catch (py::error_already_set &e) {
							e.discard_as_unraisable("obsbot dev-changed callback");
						}
					},
					nullptr);
			},
			py::arg("callback"), "Register f(sn: str, connected: bool), called from an SDK thread.");

	// Drop Python callbacks and stop SDK threads before the interpreter finalizes.
	py::module_::import("atexit").attr("register")(py::cpp_function([]() {
		{
			std::lock_guard<std::mutex> lk(g_cb_mutex);
			g_dev_changed_cb = py::none();
		}
		for (auto &d : Devices::get().getDevList()) {
			d->enableDevStatusCallback(false);
			d->setDevStatusCallbackFunc(nullptr, nullptr);
		}
		py::gil_scoped_release nogil;
		Devices::get().close();
	}));
}
