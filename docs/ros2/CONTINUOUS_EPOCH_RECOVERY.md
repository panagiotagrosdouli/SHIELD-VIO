# Continuous planar epoch recovery contract (experimental)

The moving handoff experiment is followed by a read-only replay on its actual
Gazebo evidence, only if the moving workflow succeeds. It preserves the last
old odom estimate as the fresh anchor, provided an independent map estimate
supports a held restart (maximum 0.10 m and 5 degrees across the seam; pre-map
sample at most 1.5 seconds old). The new odom gauge is fixed by
`T_odom_fresh = T_odom_base_old * inverse(T_fresh_base_anchor)`;
`T_map_odom = T_map_fresh * inverse(T_odom_fresh)`. Subsequent estimates are
transformed without refitting. The replay verifies composition, reports the
seam jump and the actual time gap, and checks moving-map disagreement and
post-transfer sample gaps. A zero seam jump is by construction, not evidence
of physical accuracy or gap-free TF. No ground truth is consumed by the replay.

The pure recovery contract is for an already-running mission. Its required
ordered confirmations are: cancel active Nav2 goal; establish stopped state;
prove old estimator gone and fresh process started; establish localization;
commit exclusive continuous odom transfer; confirm replan for the same mission
goal. Stale tokens or out-of-order acknowledgements cannot release motion;
negative confirmation, clock regression or timeout latch the protocol failed.
The contract does not produce confirmations itself and must not be used as a
standalone motion authority. It is not connected to the existing supervisor.

For integration, the independent localizer must own private frames, existing
Nav2 odom/base output must have precisely one broadcaster, and the map-to-odom
correction must have precisely one authority. The ROS adapter must validate
stopped state, process identity, freshness, cancellation terminal status,
TF ownership, costmap readiness and accepted replan before any release. The
frozen benchmark and current mission policy remain unchanged. No runtime TF
broadcast or Nav2 replan is claimed by this offline stage.
