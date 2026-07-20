from modules import hikrobot_compat
from ctypes import Structure, c_float, c_ubyte, c_uint
from threading import Lock


class FakeFloatValue(Structure):
    _fields_ = [
        ("fCurValue", c_float),
        ("fMax", c_float),
        ("fMin", c_float),
        ("nReserved", c_uint * 4),
    ]


class FakeHikModule:
    MVCC_FLOATVALUE = FakeFloatValue
    MV_E_PARAMETER = 0x80000004
    MV_TRIGGER_MODE_OFF = 0


class FakeHikCamera:
    def __init__(self):
        self._hik = FakeHikModule
        self.float_nodes = {
            "ExposureTime": {"value": 1000.0, "min": 20.0, "max": 200000.0},
            "Gain": {"value": 2.5, "min": 0.0, "max": 24.0},
            "Gamma": {"value": 0.7, "min": 0.0, "max": 4.0},
            "BlackLevel": {"value": 1.0, "min": 0.0, "max": 10.0},
        }
        self.set_calls = []
        self.enum_calls = []
        self.bool_calls = []

    def MV_CC_GetFloatValue(self, node_name, st_value):
        if node_name not in self.float_nodes:
            return FakeHikModule.MV_E_PARAMETER
        node = self.float_nodes[node_name]
        st_value.fCurValue = node["value"]
        st_value.fMin = node["min"]
        st_value.fMax = node["max"]
        return 0

    def MV_CC_SetFloatValue(self, node_name, value):
        if node_name not in self.float_nodes:
            return FakeHikModule.MV_E_PARAMETER
        self.float_nodes[node_name]["value"] = float(value)
        self.set_calls.append((node_name, float(value)))
        return 0

    def MV_CC_SetEnumValueByString(self, node_name, value):
        self.enum_calls.append((node_name, value))
        return 0

    def MV_CC_SetBoolValue(self, node_name, value):
        self.bool_calls.append((node_name, value))
        return 0


class FakeFrameInfo:
    nHeight = 2
    nWidth = 2
    nFrameLen = 4
    enPixelType = 0x1080001
    nFrameNum = 77
    nDevTimeStampHigh = 1
    nDevTimeStampLow = 2
    nHostTimeStamp = 123456789
    nSecondCount = 3
    nCycleCount = 4
    nCycleOffset = 5
    fGain = 1.5
    fExposureTime = 5000.0
    nAverageBrightness = 88
    nOffsetX = 6
    nOffsetY = 7
    nChunkWidth = 2
    nChunkHeight = 2
    nLostPacket = 0
    nFrameCounter = 78
    nTriggerIndex = 0


class FakeOpenIntValue(Structure):
    _fields_ = [
        ("nCurValue", c_uint),
        ("nMax", c_uint),
        ("nMin", c_uint),
        ("nInc", c_uint),
        ("nReserved", c_uint * 4),
    ]


class FakeOpenFrameInfo(Structure):
    _fields_ = [("nReserved", c_uint * 8)]


class FakeOpenHikModule:
    MV_ACCESS_Exclusive = 1
    MV_TRIGGER_MODE_OFF = 0
    MV_E_ACCESS_DENIED = 0x80000203
    MVCC_INTVALUE = FakeOpenIntValue
    MV_FRAME_OUT_INFO_EX = FakeOpenFrameInfo


class FakeOpenHikCamera:
    instances = []
    open_result = 0

    def __init__(self, ip, host_ip=None):
        self.ip = ip
        self.host_ip = host_ip
        self.events = ["create synthetic handle"]
        self.setting_items = None
        self.is_open = False
        self.instances.append(self)

    def MV_CC_DestroyHandle(self):
        self.events.append("destroy handle")
        return 0

    def MV_CC_CreateHandle(self, raw_info):
        self.events.append(("create enumerated handle", raw_info))
        return None

    def MV_CC_OpenDevice(self, access_mode, switchover_key):
        self.events.append(("open", access_mode, switchover_key))
        return self.open_result

    def MV_CC_SetIntValue(self, node_name, value):
        self.events.append(("set int", node_name, value))
        return 0

    def setting(self):
        self.events.append("setting")

    def MV_CC_SetEnumValue(self, node_name, value):
        self.events.append(("set enum", node_name, value))
        return 0

    def MV_CC_SetBoolValue(self, node_name, value):
        self.events.append(("set bool", node_name, value))
        return 0

    def MV_CC_GetIntValue(self, node_name, value):
        self.events.append(("get int", node_name))
        value.nCurValue = 4
        return 0

    def MV_CC_StartGrabbing(self):
        self.events.append("start grabbing")
        return 0

    def MV_CC_StopGrabbing(self):
        self.events.append("stop grabbing")
        return 0

    def MV_CC_CloseDevice(self):
        self.events.append("close device")
        return 0


class FakePoeCamera:
    def __init__(self):
        self.lock = Lock()
        self.TIMEOUT_MS = 2000
        self.nPayloadSize = 4
        self.data_buf = (c_ubyte * self.nPayloadSize)()
        self.stFrameInfo = FakeFrameInfo()
        self.command_calls = []
        self.enum_calls = []
        self.bool_calls = []
        self.frame_calls = 0
        self.clear_calls = 0

    def MV_CC_SetCommandValue(self, node_name):
        self.command_calls.append(node_name)
        return 0

    def MV_CC_SetEnumValue(self, node_name, value):
        self.enum_calls.append((node_name, value))
        return 0

    def MV_CC_SetBoolValue(self, node_name, value):
        self.bool_calls.append((node_name, value))
        return 0

    def MV_CC_GetOneFrameTimeout(self, data_buf, payload_size, frame_info, timeout):
        self.frame_calls += 1
        for index in range(payload_size):
            self.data_buf[index] = index + 1
        return 0

    def MV_CC_ClearImageBuffer(self):
        self.clear_calls += 1
        return 0


def test_format_hikrobot_device_label_full():
    device = hikrobot_compat.HikRobotDevice(
        serial="ABC123",
        ip="192.168.1.10",
        model="MV-CS200",
        user_name="cam-a",
        host_ip="192.168.1.2",
    )
    assert hikrobot_compat.format_hikrobot_device_label(device) == "MV-CS200 [ABC123] @ 192.168.1.10"


def test_format_hikrobot_device_label_fallback_to_ip():
    device = hikrobot_compat.HikRobotDevice(
        serial="",
        ip="192.168.1.11",
        model="",
        user_name="",
        host_ip="",
    )
    assert hikrobot_compat.format_hikrobot_device_label(device) == "192.168.1.11"


def test_format_hikrobot_usb_device_label():
    device = hikrobot_compat.HikRobotDevice(
        serial="USB123",
        ip="",
        model="MV-USB",
        user_name="",
        host_ip="",
        transport=hikrobot_compat.HIKROBOT_TRANSPORT_USB,
    )

    assert hikrobot_compat.format_hikrobot_device_label(device) == "MV-USB [USB123] (USB)"


def test_format_hikrobot_usb_device_label_fallback():
    device = hikrobot_compat.HikRobotDevice(
        serial="",
        ip="",
        model="",
        user_name="",
        host_ip="",
        transport=hikrobot_compat.HIKROBOT_TRANSPORT_USB,
    )

    assert hikrobot_compat.format_hikrobot_device_label(device) == "Unknown HikRobot USB camera"


def test_pick_remembered_hikrobot_device_prefers_serial():
    devices = [
        hikrobot_compat.HikRobotDevice(
            serial="S1",
            ip="192.168.1.10",
            model="A",
            user_name="",
            host_ip="",
        ),
        hikrobot_compat.HikRobotDevice(
            serial="S2",
            ip="192.168.1.11",
            model="B",
            user_name="",
            host_ip="",
        ),
    ]

    device = hikrobot_compat.pick_remembered_hikrobot_device(
        devices,
        serial="S2",
        ip="192.168.1.10",
    )
    assert device == devices[1]


def test_pick_remembered_hikrobot_device_falls_back_to_ip():
    devices = [
        hikrobot_compat.HikRobotDevice(
            serial="S1",
            ip="192.168.1.10",
            model="A",
            user_name="",
            host_ip="",
        ),
    ]

    device = hikrobot_compat.pick_remembered_hikrobot_device(
        devices,
        serial="missing",
        ip="192.168.1.10",
    )
    assert device == devices[0]


def test_make_manual_hikrobot_device_uses_ip_and_host_ip():
    device = hikrobot_compat.make_manual_hikrobot_device(
        " 10.16.50.63 ",
        "10.16.116.157",
    )

    assert device.ip == "10.16.50.63"
    assert device.host_ip == "10.16.116.157"
    assert device.transport == hikrobot_compat.HIKROBOT_TRANSPORT_POE
    assert device.serial == ""
    assert device.raw_info is None
    assert hikrobot_compat.format_hikrobot_device_label(device) == "10.16.50.63"


def test_is_valid_ipv4_address_rejects_invalid_values():
    assert hikrobot_compat.is_valid_ipv4_address("10.16.50.63")
    assert not hikrobot_compat.is_valid_ipv4_address("")
    assert not hikrobot_compat.is_valid_ipv4_address("10.16.50.999")
    assert not hikrobot_compat.is_valid_ipv4_address("not-an-ip")


def test_group_hikrobot_devices_by_host_ip_sorts_groups_and_devices():
    devices = [
        hikrobot_compat.HikRobotDevice(
            serial="S2",
            ip="10.16.50.64",
            model="B",
            user_name="",
            host_ip="10.16.116.157",
        ),
        hikrobot_compat.HikRobotDevice(
            serial="S1",
            ip="10.16.50.63",
            model="A",
            user_name="",
            host_ip="10.16.116.157",
        ),
        hikrobot_compat.HikRobotDevice(
            serial="S3",
            ip="192.168.1.11",
            model="C",
            user_name="",
            host_ip="192.168.1.2",
        ),
    ]

    grouped = hikrobot_compat.group_hikrobot_devices_by_host_ip(devices)

    assert list(grouped) == ["10.16.116.157", "192.168.1.2"]
    assert [device.ip for device in grouped["10.16.116.157"]] == [
        "10.16.50.63",
        "10.16.50.64",
    ]


def test_hikrobot_config_prefix_and_keys():
    assert hikrobot_compat.hikrobot_config_prefix("HikRobot") == "hikrobot_poe"
    assert hikrobot_compat.hikrobot_config_prefix("HikRobotPoE") == "hikrobot_poe"
    assert hikrobot_compat.hikrobot_config_prefix("HikRobotUSB") == "hikrobot_usb"
    assert (
        hikrobot_compat.hikrobot_config_key("HikRobotPoE", "exposure")
        == "hikrobot_poe_exposure"
    )
    assert (
        hikrobot_compat.hikrobot_config_key("HikRobotUSB", "blacklevel")
        == "hikrobot_usb_blacklevel"
    )


def test_get_hikrobot_float_setting_reads_value_and_range():
    cam = FakeHikCamera()

    setting = hikrobot_compat.get_hikrobot_float_setting(cam, "ExposureTime")

    assert setting.available
    assert setting.value == 1000.0
    assert setting.minimum == 20.0
    assert setting.maximum == 200000.0


def test_set_hikrobot_float_setting_writes_and_clamps_to_range():
    cam = FakeHikCamera()

    ok = hikrobot_compat.set_hikrobot_float_setting(cam, "Gain", 99.0)

    assert ok
    assert cam.float_nodes["Gain"]["value"] == 24.0
    assert cam.set_calls[-1] == ("Gain", 24.0)


def test_read_hikrobot_camera_settings_marks_missing_nodes_unavailable():
    cam = FakeHikCamera()
    del cam.float_nodes["Gamma"]

    settings = hikrobot_compat.read_hikrobot_camera_settings(cam)

    assert settings["exposure"].available
    assert settings["gain"].available
    assert not settings["gamma"].available
    assert settings["blacklevel"].available


def test_apply_hikrobot_camera_settings_skips_empty_values_and_reports_results():
    cam = FakeHikCamera()
    del cam.float_nodes["Gamma"]

    empty_results = hikrobot_compat.apply_hikrobot_camera_settings(cam, {})
    results = hikrobot_compat.apply_hikrobot_camera_settings(
        cam,
        {
            "exposure": 2500.0,
            "gamma": 1.2,
        },
    )

    assert empty_results == {}
    assert results == {"exposure": True, "gamma": False}
    assert cam.float_nodes["ExposureTime"]["value"] == 2500.0


def test_set_hikrobot_float_setting_prepares_writable_nodes():
    cam = FakeHikCamera()

    assert hikrobot_compat.set_hikrobot_float_setting(cam, "Gain", 1.0)
    assert hikrobot_compat.set_hikrobot_float_setting(cam, "Gamma", 0.9)

    assert ("GainAuto", "Off") in cam.enum_calls
    assert ("GammaEnable", True) in cam.bool_calls


def test_configure_hikrobot_continuous_grabbing_disables_trigger_mode():
    cam = FakePoeCamera()

    hikrobot_compat._configure_hikrobot_continuous_grabbing(
        FakeHikModule,
        cam,
        "PoE",
    )

    assert cam.enum_calls == [("TriggerMode", FakeHikModule.MV_TRIGGER_MODE_OFF)]
    assert cam.bool_calls == [("AcquisitionFrameRateEnable", False)]


def test_continuous_hikrobot_poe_get_frame_does_not_send_software_trigger():
    cam = FakePoeCamera()

    hikrobot_compat._attach_continuous_hikrobot_poe_frame_getters(cam, FakeHikModule)
    frame = cam.robust_get_frame()

    assert frame.tolist() == [[1, 2], [3, 4]]
    assert cam.frame_calls == 1
    assert cam.command_calls == []


def test_open_hikrobot_poe_uses_enumerated_device_info_and_destroys_handle(monkeypatch):
    raw_info = object()
    device = hikrobot_compat.HikRobotDevice(
        serial="POE123",
        ip="10.16.50.63",
        model="MV-CS023-10GM",
        user_name="",
        host_ip="10.16.116.157",
        raw_info=raw_info,
    )
    FakeOpenHikCamera.instances.clear()
    FakeOpenHikCamera.open_result = 0
    monkeypatch.setattr(
        hikrobot_compat,
        "_import_hik_camera",
        lambda: FakeOpenHikCamera,
    )
    original_import_module = hikrobot_compat.importlib.import_module
    monkeypatch.setattr(
        hikrobot_compat.importlib,
        "import_module",
        lambda name: (
            FakeOpenHikModule
            if name == "MvCameraControl_class"
            else original_import_module(name)
        ),
    )

    cam = hikrobot_compat.open_hikrobot_poe_camera(device)

    assert cam.events[:4] == [
        "create synthetic handle",
        "destroy handle",
        ("create enumerated handle", raw_info),
        ("open", FakeOpenHikModule.MV_ACCESS_Exclusive, 0),
    ]
    assert ("set int", "GevHeartbeatTimeout", 3000) in cam.events
    assert cam.frheed_device == device
    assert cam._frheed_handle_created

    hikrobot_compat.close_hikrobot_poe_camera(cam)

    assert cam.events[-3:] == ["stop grabbing", "close device", "destroy handle"]
    assert not cam._frheed_handle_created
    assert not cam.is_open


def test_open_hikrobot_poe_failure_destroys_enumerated_handle(monkeypatch):
    device = hikrobot_compat.HikRobotDevice(
        serial="POE123",
        ip="10.16.50.63",
        model="MV-CS023-10GM",
        user_name="",
        host_ip="10.16.116.157",
        raw_info=object(),
    )
    FakeOpenHikCamera.instances.clear()
    FakeOpenHikCamera.open_result = FakeOpenHikModule.MV_E_ACCESS_DENIED
    monkeypatch.setattr(
        hikrobot_compat,
        "_import_hik_camera",
        lambda: FakeOpenHikCamera,
    )
    monkeypatch.setattr(
        hikrobot_compat.importlib,
        "import_module",
        lambda name: FakeOpenHikModule,
    )

    try:
        hikrobot_compat.open_hikrobot_poe_camera(device)
    except hikrobot_compat.HikRobotSdkError as exc:
        assert "Close MVS" in str(exc)
    else:
        raise AssertionError("Expected HikRobotSdkError")

    cam = FakeOpenHikCamera.instances[-1]
    assert cam.events[-1] == "destroy handle"


def test_hikrobot_frame_info_is_exposed_as_camera_frame_metadata():
    payload_size = 4
    data = (c_ubyte * payload_size)(1, 2, 3, 4)
    device = hikrobot_compat.HikRobotDevice(
        serial="USB123",
        ip="",
        model="MV-CS",
        user_name="",
        host_ip="",
        transport=hikrobot_compat.HIKROBOT_TRANSPORT_USB,
    )

    packet = hikrobot_compat._camera_frame_from_hikrobot_buffer(
        data,
        FakeFrameInfo(),
        payload_size,
        device,
        "HikRobotUSB",
    )

    assert packet.frame.tolist() == [[1, 2], [3, 4]]
    assert packet.camera_frame_id == 77
    assert packet.camera_timestamp_raw == (1 << 32) | 2
    assert packet.camera_type == "HikRobotUSB"
    assert packet.camera_serial == "USB123"
    assert packet.pixel_format == "0x1080001"
    assert packet.metadata["camera_model"] == "MV-CS"
    assert packet.metadata["transport"] == hikrobot_compat.HIKROBOT_TRANSPORT_USB
    assert packet.metadata["exposure_us"] == 5000.0
    assert packet.metadata["gain"] == 1.5
    assert packet.metadata["average_brightness"] == 88
    assert packet.metadata["lost_packet"] == 0
    assert packet.metadata["hikrobot_host_timestamp_raw"] == 123456789
