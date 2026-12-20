"""Diagnostic stopped-state evidence: independent stereo plus zero commands.

No truth, actuator authority, or recovery release is provided by this module.
A live adapter must additionally validate publisher ownership and wall freshness.
"""
import math
from scripts.evaluate_saved_map_relocalization import planar
from scripts.evaluate_saved_map_vio_handoff import error


def estimate_stop(stereo, commands, stop_ns, now_ns):
    """Check a causal two-second stereo window after the recorded zero command."""
    out={'confirmed':False,'motion_authorized':False,'truth_used':False}
    if not isinstance(stop_ns,int) or not isinstance(now_ns,int) or now_ns-stop_ns<2_000_000_000:
        return out | {'reason':'insufficient post-stop time'}
    try:
        # The historical recorder logs the final zero command, not the
        # subsequent ROS watchdog zeros. This is diagnostic publisher evidence.
        relevant=[r for r in commands if r.get('timestamp_ns') and stop_ns<=int(r['timestamp_ns'])<=now_ns]
        if not any(int(r['timestamp_ns'])==stop_ns and float(r['linear_x'])==0 and
                   r['reason'] in ('completed','interlock_stop') for r in relevant):
            return out | {'reason':'no recorded zero stop command'}
        if any(not math.isfinite(float(r['linear_x'])) or float(r['linear_x'])!=0 for r in relevant):
            return out | {'reason':'nonzero or invalid command after stop'}
        start=now_ns-2_000_000_000
        samples=[r for r in stereo if start<=int(r['timestamp_ns'])<=now_ns]
        ts=[int(r['timestamp_ns']) for r in samples]
        if (len(ts)<10 or ts[0]-start>200_000_000 or now_ns-ts[-1]>200_000_000 or
                any(not 0<b-a<=200_000_000 for a,b in zip(ts,ts[1:]))):
            return out | {'reason':'missing, stale or nonmonotonic stereo coverage'}
        if any(r['frame_id']!='odom' or r['child_frame_id']!='base_link' for r in samples):
            return out | {'reason':'wrong independent stereo frame'}
        poses=[planar(r) for r in samples]
        # All pairwise ranges avoid a misleading small endpoint displacement
        # when the robot moves away from its starting pose and returns.
        residuals=[error(a,b) for i,a in enumerate(poses) for b in poses[i+1:]]
        position=max(r[0] for r in residuals)
        yaw=max(r[1] for r in residuals)
        return out | {'confirmed':position<=.03 and yaw<=2.,'reason':None if position<=.03 and yaw<=2. else 'stereo motion exceeds stop limit',
                      'window_start_ns':start,'window_end_ns':now_ns,'samples':len(samples),
                      'max_position_range_m':position,'max_yaw_range_deg':yaw}
    except (ValueError,TypeError,KeyError,OverflowError) as exc:
        return out | {'reason':str(exc)}
