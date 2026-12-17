import pytest
from scripts.audit_openvins_telemetry import validate_development_identity
from scripts.build_openvins_telemetry_sidecar import build


def test_only_registered_sources_and_roles(tmp_path):
    validate_development_identity("MH_01_easy","train")
    validate_development_identity("room1","development_smoke_only")
    for seq,role in (("room1","train"),("room5","development_smoke_only"),("room1","test"),("MH_01_easy","test")):
        with pytest.raises(ValueError,match="unregistered"):
            validate_development_identity(seq,role)
        with pytest.raises(ValueError,match="unregistered"):
            build(tmp_path,tmp_path/"output",sequence=seq,split=role)
