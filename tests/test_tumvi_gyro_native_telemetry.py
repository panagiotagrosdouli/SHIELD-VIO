import pytest
from scripts.audit_tumvi_gyro_native_telemetry import FAULT_KEYS,validate_delivery


def test_payload_identity_checks_every_bound_field():
    a={k:True for k in FAULT_KEYS}
    a["maximum_delta_error_rad_s"]=0.
    validate_delivery(a,a)
    for k in FAULT_KEYS:
        b={**a,k:False}
        with pytest.raises(ValueError,match="identity"):
            validate_delivery(a,b)
    with pytest.raises(ValueError,match="delta"):
        validate_delivery(a,{**a,"maximum_delta_error_rad_s":1e-3})
