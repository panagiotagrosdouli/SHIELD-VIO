# MH01 corpus extension gate (candidate)

Depends on PR #176 clean timing acceptance. This draft intentionally has no replay workflow or automatic dispatch. The existing six-sequence plan and prior artifacts remain unchanged.

After the clean workflow completes successfully, record its immutable run/head/artifact IDs and GitHub-reported ZIP SHA-256, download the exact artifact, then run:

```bash
repo=panagiotagrosdouli/SHIELD-VIO
gh api "repos/$repo/actions/runs/49150041847" > run.json
gh api "repos/$repo/actions/runs/49150041847/artifacts?per_page=100" > artifacts.json
# After reviewing the exact artifact ID and digest:
python -m scripts.gate_mh01_extension --zip clean-timing.zip --sha256 <verified-digest> \
  --run-json run.json --artifacts-json artifacts.json --artifact-id <verified-id> \
  --output extension-plan.json
```

The CLI requires successful completion of the pinned clean workflow 49150041847 (attempt 1, exact repository, branch, head and path), and a unique non-expired artifact with matching ID, digest and workflow linkage. Any rerun or changed head requires a new reviewed pin. API metadata must be obtained directly from authenticated GitHub; local JSON is not independently authenticated by the script. The verifier checks the ZIP digest, selectively extracts seven required files, recomputes the original clean timing audit using checksum-checked V3 canonical data, and demands exact agreement with all 40 archived checks. It resolves the eight original shared conditions without tuning. Output explicitly does not authorize replay or fitting. A separate provenance/approval gate is required for launching degraded replays.

Expected addition: one clean and eight distinct degraded identities on the existing train sequence; 63 total, partition sizes 27/18/18. These counts are design targets, not evidence. Verify repeated clean equivalence, pre-intervention causal invariance, exact identities and source receipts before strict seven-sequence materialization.
