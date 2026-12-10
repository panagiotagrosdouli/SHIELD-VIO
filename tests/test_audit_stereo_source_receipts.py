import json

import pytest

from scripts.audit_stereo_source_receipts import audit_one, sha


def test_historical_receipts_match_frozen_registry_and_reject_tampering(tmp_path):
    def write(name, data):
        path = tmp_path / name
        path.write_text(json.dumps(data))
        return path

    left, right, revision = "a" * 64, "b" * 64, "c" * 40
    url = "https://example.invalid/archive.zip"
    entry = {"split": "train", "fallback": {"url": url,
             "expected_subset_sha256": left, "expected_cam1_subset_sha256": right}}
    conversion = {"source_subset_sha256": left, "cam1_subset_sha256": right,
                  "cam1_checksum_status": "observed_unfrozen"}
    source = {"kind": "huggingface_aggregate_zip_range", "url": url,
              "subset_sha256": left, "expected_subset_sha256": left}
    manifest = {"sequence": "MH_02_easy", "confirmatory_identity": False,
                "source": source, "conversion": conversion, "openvins": {"revision": revision}}
    m = write("portable_acquisition_manifest.json", manifest)
    receipt = {"sequence": "MH_02_easy", "split": "train", "dataset": "euroc",
               "confirmatory": False, "confirmatory_identity": False,
               "checksum_status": "predeclared_verified", "source": source,
               "conversion_summary": conversion, "openvins": {"revision": revision},
               "conversion_manifest_sha256": sha(m)}
    r = write("development_acquisition_receipt.json", receipt)
    bag = {"source_receipt_sha256": sha(r), "confirmatory": False, "ground_truth_in_bag": False}
    write("clean_bag_receipt.json", bag)
    result = audit_one(tmp_path, "MH_02_easy", entry, revision)
    assert result["receipt_links_verified"]
    assert result["historical_cam1_checksum_status"] == "observed_unfrozen"
    entry["fallback"]["expected_cam1_subset_sha256"] = "d" * 64
    with pytest.raises(ValueError, match="identity"):
        audit_one(tmp_path, "MH_02_easy", entry, revision)
    entry["fallback"]["expected_cam1_subset_sha256"] = right
    m.write_text(json.dumps(manifest) + " ")
    with pytest.raises(ValueError, match="linkage"):
        audit_one(tmp_path, "MH_02_easy", entry, revision)
