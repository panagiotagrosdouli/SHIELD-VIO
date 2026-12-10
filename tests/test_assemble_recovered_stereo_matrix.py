import hashlib
import json

import pytest

from scripts.assemble_recovered_stereo_matrix import assemble, SEQUENCES, RECOVERED, CAM1, SUBSET, PAIRING


def test_recovery_requires_exact_receipt_and_keeps_source_identity(tmp_path):
    original, recovered, output = (tmp_path / s for s in ("original", "recovered", "output"))
    for seq in (*SEQUENCES, RECOVERED):
        base = recovered if seq == RECOVERED else original / f"openvins-stereo-{seq}"
        for condition in ("clean", "noise"):
            path = base / condition / "canonical_v3" / "manifest.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({"sequence": seq}))
    receipt = recovered / "development_acquisition_receipt.json"
    data = {"sequence": RECOVERED, "split": "calibration", "confirmatory": False,
            "source": {"subset_sha256": SUBSET}, "conversion_summary": {"cam1_subset_sha256": CAM1}}
    receipt.write_text(json.dumps(data))
    bag = {"camera_pairs": 1710, "stereo_pairing": PAIRING,
           "source_receipt_sha256": hashlib.sha256(receipt.read_bytes()).hexdigest()}
    (recovered / "clean_bag_receipt.json").write_text(json.dumps(bag))
    receipt.write_text(json.dumps(dict(data, conversion_summary={"cam1_subset_sha256": "wrong"})))
    with pytest.raises(ValueError):
        assemble(original, recovered, output)
    assert not output.exists()
    receipt.write_text(json.dumps(data))
    report = assemble(original, recovered, output)
    assert report["source_by_sequence"][RECOVERED] == 48508011321
    assert len(list(output.iterdir())) == 6
    assert report["training_authorized"] is False
    assert receipt.exists()
