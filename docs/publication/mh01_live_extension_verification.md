# Live MH01 extension verification

The #176 clean workflow and #177 offline verifier were integrated as infrastructure before live experiment acceptance, following the owner's merge request. The clean experiment remains unaccepted until the exact successful run and its artifact pass independent verification.

This read-only workflow on main checks run 49150041847, attempt 1, exact head and path, artifact identity and digest, then recomputes all 40 timing checks. Only metadata and canonical evidence from the training sequence are read. Artifact content is never executed. Trigger: successful completion of the pinned clean workflow, or manual dispatch on main if the completion occurred before integration. No replay or fitting dispatch. No test access. A successful gate is a timing-feasibility receipt, not corpus extension or scientific performance evidence.
