# Saved-map fresh OpenVINS epoch handoff pilot

This new simulator-only experiment extends the successful stationary saved-map
relocalization pilot. It uses the same archived clean mapping artifact and
0.65 m displaced spawn. RTAB-Map and its independent stereo odometry continue
running while a real OpenVINS process is terminated and restarted. No Nav2,
actuator bridge, truth input, VIO adapter or new TF authority is present.

The recorder observes the actual corrected /ov_msckf/shield_fused_odom source
in distinct files before and after the process restart. The runner verifies
the old process group is gone before a separate launch. Both epochs must
provide at least 20 monotonic corrected samples over at least one second,
and the fresh epoch timestamps must follow the prior epoch.

A successful visual localization is required before the new VIO epoch.
The planar handoff transform is computed using the first synchronized
fresh OpenVINS and independently estimated RTAB-Map map poses only.
Subsequent distinct synchronized poses, excluded from fitting, must agree
within 0.15 m and 10 degrees with RTAB-Map, and within 0.5 m and 20 degrees
against independently recorded simulator truth using the original mapping
gauge. No trial truth is used in the handoff transform. These thresholds
are provisional engineering gates, not calibrated safety guarantees.

This deliberately stationary pilot does not publish the handoff transform,
authorize motion, demonstrate recovery from an injected fault, or validate
continuous local odometry. Next gate: a moving post-restart trial with
independent support; only then consider a fail-closed in-mission handoff
and Nav2 replanning. The frozen research protocol is unchanged.
