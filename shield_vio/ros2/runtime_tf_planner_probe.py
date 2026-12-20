"""Simulator-only live epoch TF and Nav2 planner probe. No velocity output.

Uses the independently localized map and real corrected OpenVINS output;
private TF children avoid disturbing the existing RTAB-Map tree.
"""
import argparse
import csv
import json
import math
import os
import time
from pathlib import Path
from scripts.evaluate_moving_vio_handoff import gate, stamp
from scripts.evaluate_saved_map_relocalization import nearest, planar, rows
from shield_vio.ros2.recovery_contract import EpochTransfer, compose, distance


def select_goal(grid, origin):
    """Find a nearby mapped free disk; no simulator pose or scene coordinates."""
    info=grid.info; p=info.origin.position; q=info.origin.orientation
    yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
    c,s=math.cos(yaw),math.sin(yaw); r=info.resolution
    if not math.isfinite(r) or r<=0 or info.width*info.height!=len(grid.data): return None
    radius=math.ceil(.28/r)
    for d in (.55,.7,.85):
        for a in (0.,math.pi/4,-math.pi/4,math.pi/2,-math.pi/2,math.pi,3*math.pi/4,-3*math.pi/4):
            x=origin[0]+d*math.cos(origin[2]+a); y=origin[1]+d*math.sin(origin[2]+a)
            ix=math.floor((c*(x-p.x)+s*(y-p.y))/r); iy=math.floor((-s*(x-p.x)+c*(y-p.y))/r)
            if ix-radius<0 or iy-radius<0 or ix+radius>=info.width or iy+radius>=info.height: continue
            if all(grid.data[j*info.width+i]==0 for i in range(ix-radius,ix+radius+1) for j in range(iy-radius,iy+radius+1) if (i-ix)**2+(j-iy)**2<=radius**2):
                return (x,y,origin[2]+a)
    return None


def path_metrics(path,start,target):
    """Verify actual planner output against its implicit TF start and fixed goal."""
    if path.header.frame_id!='map' or len(path.poses)<2:
        raise ValueError('empty or wrong-frame path')
    points=[]
    for item in path.poses:
        p=item.pose.position
        if item.header.frame_id not in ('','map') or not all(math.isfinite(v) for v in (p.x,p.y,p.z)):
            raise ValueError('invalid path pose')
        points.append((p.x,p.y))
    start_error=math.dist(points[0],start[:2]); end_error=math.dist(points[-1],target[:2])
    length=sum(math.dist(a,b) for a,b in zip(points,points[1:]))
    if start_error>.25 or end_error>.25 or length<.1:
        raise ValueError('path start, endpoint or length failed')
    return {'poses':len(points),'start_error_m':start_error,'endpoint_error_m':end_error,'path_length_m':length},points


def post_motion_gate(receipt,commands,graph,events,maps,prior,fresh,now):
    """Require the completed bounded drive and its original frozen alignment."""
    if receipt.get('status')!='completed' or not receipt.get('simulation_only'):
        return None
    start,stop=receipt['start_ns'],receipt['stop_ns']
    if not 4.9e9<=stop-start<=5.5e9 or now<=stop:
        return None
    if not commands or not any(r['reason']=='completed' and float(r['linear_x'])==0 and stamp(r)==stop for r in commands):
        return None
    if any(float(r['linear_x'])!=0 and stamp(r)>=stop for r in commands):
        return None
    prefix=lambda seq:[r for r in seq if stamp(r)<start]
    pre=gate(graph,prefix(events),prefix(maps),prior,prefix(fresh))
    current=gate(graph,events,maps,prior,fresh)
    if pre is None or current is None or current['last_pair_ns']<=stop:
        return None
    if any(g['anchor_ns']!=receipt['anchor_ns'] or g['map_from_vio']!=receipt['map_from_vio'] for g in (pre,current)):
        return None
    return current


def main():
    import rclpy
    from rclpy.action import ActionClient
    from rclpy.parameter import Parameter
    from rclpy.qos import qos_profile_sensor_data, QoSProfile, DurabilityPolicy
    from geometry_msgs.msg import TransformStamped, PoseStamped
    from nav_msgs.msg import Odometry, OccupancyGrid
    from nav2_msgs.action import ComputePathToPose
    from action_msgs.msg import GoalStatus
    from lifecycle_msgs.srv import ChangeState, GetState
    from lifecycle_msgs.msg import Transition, State
    from tf2_ros import TransformBroadcaster, Buffer, TransformListener, TransformException
    from rclpy.time import Time
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--graph',type=Path,required=True); p.add_argument('--trial',type=Path,required=True)
    p.add_argument('--after-motion',action='store_true')
    p.add_argument('--controller-probe',action='store_true')
    a=p.parse_args(); t=a.trial
    if a.controller_probe and a.after_motion: raise SystemExit('controller probe requires no actuator bridge')
    if os.environ.get('ROS_DOMAIN_ID')!=('90' if a.after_motion else '91') or os.environ.get('SHIELD_TF_PROBE')!='1': raise SystemExit('isolated simulator only')
    if a.after_motion and os.environ.get('SHIELD_SIM_HANDOFF')!='1': raise SystemExit('isolated moving simulator only')
    motion=json.loads((t/'motion_receipt.json').read_text()) if a.after_motion else None
    commands=rows(t/'motion_commands.csv') if a.after_motion else []
    graph=rows(a.graph); prior=rows(t/'prior_vio.csv')
    rclpy.init(); node=rclpy.create_node('shield_recovery_tf_probe',parameter_overrides=[Parameter('use_sim_time',value=True)])
    broadcaster=TransformBroadcaster(node); buffer=Buffer()
    _listener=TransformListener(buffer,node)  # Keep the TF listener alive for the lifetime of the node.
    private_odom=node.create_publisher(Odometry,'/shield_probe/odom',10) if a.controller_probe else None
    grid=None; transfer=None; last=-1; latest=None; count=0; invalid=False; last_wall=0.; base='shield_probe_base'; odom='shield_probe_odom'
    report={'passed':False,'motion_authorized':False,'truth_used':False,'plans':[],'private_frames':[odom,base],'after_motion':a.after_motion}
    def grid_cb(m):
        nonlocal grid
        if m.header.frame_id=='map': grid=m
    def pose_tf(parent,child,pose,header_stamp):
        msg=TransformStamped(); msg.header.frame_id=parent; msg.child_frame_id=child; msg.header.stamp=header_stamp
        msg.transform.translation.x,msg.transform.translation.y=map(float,pose[:2]); msg.transform.rotation.z=math.sin(pose[2]/2); msg.transform.rotation.w=math.cos(pose[2]/2)
        return msg
    def raw(m):
        nonlocal last,latest,count,invalid,last_wall
        if transfer is None or m.header.frame_id!='global' or m.child_frame_id!='imu': return
        ts=m.header.stamp.sec*10**9+m.header.stamp.nanosec
        if ts<=last or ts<transfer.anchor_stamp: return
        q,x=m.pose.pose.orientation,m.pose.pose.position
        vals=[x.x,x.y,x.z,q.x,q.y,q.z,q.w,*m.pose.covariance]
        if not all(math.isfinite(v) for v in vals) or abs(math.sqrt(sum(v*v for v in vals[3:7]))-1)>.001 or any(m.pose.covariance[i*7]<0 for i in range(6)):
            invalid=True; return
        p=planar(dict(x=x.x,y=x.y,qx=q.x,qy=q.y,qz=q.z,qw=q.w))
        if last>=0 and ts-last>500_000_000: invalid=True; return
        pose=transfer.odom_pose(ts,p); latest=compose(transfer.map_from_odom,pose)
        broadcaster.sendTransform([pose_tf('map',odom,transfer.map_from_odom,m.header.stamp),pose_tf(odom,base,pose,m.header.stamp)])
        if private_odom is not None:
            tw=m.twist.twist
            if not all(math.isfinite(v) for vector in (tw.linear,tw.angular) for v in (vector.x,vector.y,vector.z)):
                invalid=True; return
            msg=Odometry(); msg.header.stamp=m.header.stamp; msg.header.frame_id=odom; msg.child_frame_id=base
            msg.pose.pose.position.x,msg.pose.pose.position.y=pose[:2]
            msg.pose.pose.orientation.z=math.sin(pose[2]/2); msg.pose.pose.orientation.w=math.cos(pose[2]/2)
            msg.twist=m.twist
            msg.pose.covariance=[1000. if i%7==0 else 0. for i in range(36)]
            private_odom.publish(msg)
        last=ts; count+=1; last_wall=time.monotonic()
    node.create_subscription(OccupancyGrid,'/map',grid_cb,QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))
    node.create_subscription(Odometry,'/ov_msckf/shield_fused_odom',raw,qos_profile_sensor_data)
    planner=ActionClient(node,ComputePathToPose,'/compute_path_to_pose')
    change=node.create_client(ChangeState,'/planner_server/change_state'); state=node.create_client(GetState,'/planner_server/get_state')
    def spin_until(pred,seconds):
        deadline=time.monotonic()+seconds
        while rclpy.ok() and time.monotonic()<deadline:
            if invalid: raise RuntimeError('invalid live VIO stream')
            if pred(): return True
            rclpy.spin_once(node,timeout_sec=.05)
        return False
    def prepare():
        nonlocal transfer
        try:
            now=node.get_clock().now().nanoseconds
            fresh=[r for r in rows(t/'fresh_vio.csv') if stamp(r)<now]; maps=[r for r in rows(t/'poses.csv') if stamp(r)<now]; events=[r for r in rows(t/'events.csv') if stamp(r)<now]
            g=post_motion_gate(motion,commands,graph,events,maps,prior,fresh,now) if a.after_motion else gate(graph,events,maps,prior,fresh)
            if g is None or now-g['last_pair_ns']>2e9 or now-stamp(fresh[-1])>5e8: return False
            pre=[r for r in maps if r['frame_id']=='map' and 0<=stamp(prior[-1])-stamp(r)<=1_500_000_000]
            mp=next((r for r in maps if stamp(r)==g['anchor_ns'] and r['frame_id']=='map'),None); anchor=nearest(fresh,g['anchor_ns'])
            if not pre or mp is None or anchor is None: return False
            d,angle=distance(planar(pre[-1]),planar(mp))
            if d>.1 or angle>math.radians(5): return False
            transfer=EpochTransfer.from_estimates(stamp(prior[-1]),planar(prior[-1]),stamp(anchor),planar(anchor),g['map_from_vio'])
            if a.after_motion: report.update(motion_stop_ns=motion['stop_ns'],frozen_map_from_vio=g['map_from_vio'])
            report.update(anchor_ns=transfer.anchor_stamp,prior_last_ns=transfer.previous_stamp,odom_from_fresh=transfer.odom_from_fresh,map_from_odom=transfer.map_from_odom,independent_seam_m=d,independent_seam_yaw_deg=math.degrees(angle))
            return True
        except (OSError,ValueError,TypeError,KeyError): return False
    def estimated_consistent():
        try:
            maps=rows(t/'poses.csv'); fresh=rows(t/'fresh_vio.csv')
            now=node.get_clock().now().nanoseconds
            candidates=[m for m in maps if m['frame_id']=='map' and 0<=now-stamp(m)<=2_000_000_000 and stamp(m)>=transfer.anchor_stamp]
            if not candidates: return False
            m=candidates[-1]; v=nearest(fresh,stamp(m))
            if v is None or stamp(v)<transfer.anchor_stamp: return False
            d,a=distance(planar(m),compose(transfer.map_from_odom,transfer.odom_pose(stamp(v),planar(v))))
            return d<=.15 and a<=math.radians(10)
        except (OSError,ValueError,TypeError,KeyError): return False
    def tf_ready():
        if latest is None or grid is None or count<20 or time.monotonic()-last_wall>.5 or not 0<=node.get_clock().now().nanoseconds-last<=500_000_000: return False
        try:
            tf=buffer.lookup_transform('map',base,Time()); x=tf.transform.translation; q=tf.transform.rotation
            d,a=distance(latest,(x.x,x.y,math.atan2(2*q.w*q.z,1-2*q.z*q.z)))
            return d<.03 and a<math.radians(2) and estimated_consistent()
        except TransformException: return False
    try:
        if not spin_until(prepare,50): raise RuntimeError('no causal transfer ready')
        if not spin_until(tf_ready,15): raise RuntimeError('private TF chain or occupancy grid unavailable')
        if not spin_until(lambda: change.service_is_ready() and state.service_is_ready(),10): raise RuntimeError('planner lifecycle unavailable')
        for transition in (Transition.TRANSITION_CONFIGURE,Transition.TRANSITION_ACTIVATE):
            req=ChangeState.Request(); req.transition.id=transition; fut=change.call_async(req)
            if not spin_until(fut.done,20) or not fut.result().success: raise RuntimeError('planner lifecycle transition failed')
        f=state.call_async(GetState.Request())
        if not spin_until(f.done,5) or f.result().current_state.id!=State.PRIMARY_STATE_ACTIVE: raise RuntimeError('planner not active')
        if not spin_until(lambda: planner.server_is_ready() and tf_ready(),10): raise RuntimeError('planner action or fresh TF unavailable')
        target=select_goal(grid,latest)
        if target is None: raise RuntimeError('no nearby mapped free goal')
        report['goal_map']=target
        for plan_index in range(2):
            if not tf_ready(): raise RuntimeError('TF stale before planning')
            start_pose=tuple(latest); request_ns=node.get_clock().now().nanoseconds
            goal=ComputePathToPose.Goal(); goal.use_start=False; goal.goal=PoseStamped(); goal.goal.header.frame_id='map'; goal.goal.header.stamp=node.get_clock().now().to_msg()
            goal.goal.pose.position.x,goal.goal.pose.position.y=target[:2]; goal.goal.pose.orientation.z=math.sin(target[2]/2); goal.goal.pose.orientation.w=math.cos(target[2]/2)
            f=planner.send_goal_async(goal)
            if not spin_until(f.done,10) or not f.result().accepted: raise RuntimeError('planner rejected goal')
            handle=f.result(); f=handle.get_result_async()
            if not spin_until(f.done,20): handle.cancel_goal_async(); raise RuntimeError('planning deadline')
            result=f.result(); path=result.result.path
            if result.status!=GoalStatus.STATUS_SUCCEEDED: raise RuntimeError('no successful actual path')
            metrics,points=path_metrics(path,start_pose,target)
            if not tf_ready(): raise RuntimeError('TF check failed after plan')
            with (t/f'nav2_path_{plan_index+1}.csv').open('x',newline='') as stream:
                writer=csv.writer(stream); writer.writerow(['x_m','y_m']); writer.writerows(points)
            report['plans'].append(metrics|{'start_map':start_pose,'goal_id':bytes(handle.goal_id.uuid).hex(),'request_ns':request_ns,'result_ns':node.get_clock().now().nanoseconds})
        report['passed']=len({p['goal_id'] for p in report['plans']})==2
        if a.controller_probe:
            plans_passed=report['passed']; report['passed']=False
            from shield_vio.ros2.controller_probe import probe_controller
            controller_report=probe_controller(node,path,spin_until,tf_ready)
            (t/'controller_probe_report.json').write_text(json.dumps(controller_report,indent=2)+'\n')
            report['controller_probe_passed']=controller_report['passed']
            report['passed']=plans_passed and controller_report['passed']
    except (RuntimeError,ValueError,TypeError,AttributeError) as exc: report['reason']=str(exc)
    finally:
        report['live_tf_samples']=count; (t/'tf_planner_report.json').write_text(json.dumps(report,indent=2)+'\n'); print(json.dumps(report,indent=2),flush=True); node.destroy_node(); rclpy.try_shutdown()
    raise SystemExit(0 if report['passed'] else 1)


if __name__=='__main__': main()
