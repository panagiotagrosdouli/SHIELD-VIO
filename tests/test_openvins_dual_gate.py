import pytest
from scripts import audit_openvins_dual_gate as m


def test_only_known_completeness_error_can_enter_partial_path(tmp_path,monkeypatch):
    (tmp_path/"instrumented").mkdir()
    (tmp_path/"instrumented/replay.log").write_text("test")
    def invalid(*args,**kwargs):
        raise ValueError("invalid MSCKF innovation or gate")
    monkeypatch.setattr(m,"parse",invalid)
    with pytest.raises(ValueError,match="invalid MSCKF"):
        m.dual_gate(tmp_path,tmp_path/"audit")


def test_partial_path_still_requires_exact_noninterference(tmp_path,monkeypatch):
    (tmp_path/"instrumented").mkdir()
    (tmp_path/"instrumented/replay.log").write_text("test")
    def partial(*args,**kwargs):
        raise ValueError("incomplete stereo tracking telemetry")
    def mismatch(*args,**kwargs):
        assert kwargs["allow_partial_camera"] is True
        raise ValueError("instrumentation changed state exports; review before integration")
    monkeypatch.setattr(m,"parse",partial)
    monkeypatch.setattr(m,"audit",mismatch)
    with pytest.raises(ValueError,match="changed state exports"):
        m.dual_gate(tmp_path,tmp_path/"audit")
