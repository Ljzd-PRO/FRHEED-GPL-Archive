from types import SimpleNamespace

from modules import guifuncs


class FakeButton:
    def __init__(self):
        self.text = ""
        self.tooltip = ""
        self.moves = []
        self.raised = False
        self.fixed_size = None

    def setText(self, text):
        self.text = text

    def setToolTip(self, tooltip):
        self.tooltip = tooltip

    def adjustSize(self):
        return None

    def width(self):
        return 90

    def height(self):
        return 24

    def setFixedSize(self, width, height):
        self.fixed_size = (width, height)

    def move(self, x, y):
        self.moves.append((x, y))

    def raise_(self):
        self.raised = True


class FakeFrame:
    def height(self):
        return 240


class FakeLabel:
    def __init__(self):
        self.text = ""

    def setText(self, text):
        self.text = text


def _owner(**kwargs):
    data = {
        "recording": False,
        "raw_recording": False,
        "camera_stream_paused": False,
        "running": True,
        "camtype": "USB",
        "cam": object(),
        "plotting": False,
        "streamToggleButton": FakeButton(),
        "parentFrame": FakeFrame(),
        "camerastatus": FakeLabel(),
        "mainstatus": FakeLabel(),
    }
    data.update(kwargs)
    return SimpleNamespace(**data)


def test_pause_camera_stream_stops_pipeline_disconnects_and_updates_button(monkeypatch):
    owner = _owner()
    calls = []
    notices = []
    monkeypatch.setattr(guifuncs, "stopFramePipeline", lambda target: calls.append("stop"))
    monkeypatch.setattr(
        guifuncs,
        "_disconnectCameraForStreamPause",
        lambda target, camtype, cam: calls.append(("disconnect", camtype, cam is owner.cam)),
    )
    monkeypatch.setattr(
        guifuncs,
        "showOperationNotice",
        lambda _owner, title, content, **kwargs: notices.append(
            (title, content, kwargs["level"])
        ),
    )

    assert guifuncs.pauseCameraStream(owner)

    assert calls == ["stop", ("disconnect", "USB", True)]
    assert owner.cam is None
    assert owner.camtype is None
    assert owner.running is False
    assert owner.camera_stream_paused is True
    assert owner.paused_camtype == "USB"
    assert owner.streamToggleButton.text == "Resume"
    assert owner.camerastatus.text == "Camera stream paused"
    assert notices == [
        (
            "Camera stream paused",
            "The camera has been released for use by other applications.",
            "success",
        )
    ]


def test_pause_camera_stream_refuses_while_recording(monkeypatch):
    owner = _owner(recording=True)
    monkeypatch.setattr(
        guifuncs,
        "_disconnectCameraForStreamPause",
        lambda *args: (_ for _ in ()).throw(AssertionError("should not disconnect")),
    )

    assert not guifuncs.pauseCameraStream(owner)

    assert owner.camera_stream_paused is False
    assert owner.mainstatus.text == "Stop video recording before pausing the camera stream."


def test_resume_camera_stream_reconnects_paused_camera_type(monkeypatch):
    owner = _owner(
        camera_stream_paused=True,
        running=False,
        cam=None,
        paused_camtype="USB",
    )
    cam = object()
    calls = []
    notices = []
    monkeypatch.setattr(guifuncs, "_connectPausedCamera", lambda target, camtype: ("USB", cam))

    def fake_select(target, camtype, selected_cam):
        calls.append((camtype, selected_cam is cam))
        target.running = True

    monkeypatch.setattr(guifuncs, "_selectResumedCamera", fake_select)
    monkeypatch.setattr(
        guifuncs,
        "showOperationNotice",
        lambda _owner, title, content, **kwargs: notices.append(
            (title, content, kwargs["level"])
        ),
    )

    assert guifuncs.resumeCameraStream(owner)

    assert calls == [("USB", True)]
    assert owner.cam is cam
    assert owner.camtype == "USB"
    assert owner.camera_stream_paused is False
    assert owner.streamToggleButton.text == "Pause"
    assert owner.camerastatus.text == "Camera stream resumed"
    assert notices == [
        (
            "Camera stream resumed",
            "The camera stream is connected to FRHEED again.",
            "success",
        )
    ]
