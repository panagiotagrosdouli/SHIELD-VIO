"""Exercise real FollowPath with a private command topic, never drive Gazebo."""
import math
import time
from shield_vio.ros2.mission_nav2 import _cancel_goal_evidence


def valid_command(values):
    return (len(values)==6 and all(math.isfinite(x) for x in values) and
            abs(values[0])<=.3 and abs(values[5])<=.8 and
            all(abs(values[i])<=1e-6 for i in (1,2,3,4)))


def probe_controller(node,path,spin_until,tf_ready):
    from rclpy.action import ActionClient
    from action_msgs.msg import GoalStatus
    from nav2_msgs.action import FollowPath
    from geometry_msgs.msg import Twist
    from lifecycle_msgs.srv import ChangeState, GetState
    from lifecycle_msgs.msg import Transition, State
    client=ActionClient(node,FollowPath,'/follow_path')
    change=node.create_client(ChangeState,'/controller_server/change_state')
    state=node.create_client(GetState,'/controller_server/get_state')
    commands=[]
    report={'passed':False,'motion_authorized':False,'command_topic':'/shield_probe/cmd_vel','truth_used':False}
    def receive(m):
        values=[getattr(v,k) for v in (m.linear,m.angular) for k in ('x','y','z')]
        commands.append({'wall_s':time.monotonic(),'values':values})
    sub=node.create_subscription(Twist,'/shield_probe/cmd_vel',receive,10)
    handle=None; result=None
    def isolated():
        subs=node.get_subscriptions_info_by_topic('/shield_probe/cmd_vel')
        pubs=node.get_publishers_info_by_topic('/shield_probe/cmd_vel')
        return (len(subs)==1 and subs[0].node_name==node.get_name() and
                subs[0].node_namespace==node.get_namespace() and len(pubs)==1 and
                pubs[0].node_name=='controller_server' and
                node.count_publishers('/shield_lab/gz_cmd_vel')==0 and
                node.count_subscribers('/shield_lab/gz_cmd_vel')==0)
    def cancel():
        return _cancel_goal_evidence(handle,result,
            lambda pred,deadline:spin_until(pred,max(0.,deadline-time.monotonic())),time.monotonic()+10,
            canceled_status=GoalStatus.STATUS_CANCELED,
            terminal_statuses=(GoalStatus.STATUS_CANCELED,GoalStatus.STATUS_SUCCEEDED,GoalStatus.STATUS_ABORTED))
    try:
        if not spin_until(lambda:change.service_is_ready() and state.service_is_ready(),10):
            raise RuntimeError('controller lifecycle unavailable')
        for transition in (Transition.TRANSITION_CONFIGURE,Transition.TRANSITION_ACTIVATE):
            req=ChangeState.Request(); req.transition.id=transition; f=change.call_async(req)
            if not spin_until(f.done,20) or not f.result().success: raise RuntimeError('controller lifecycle transition failed')
        f=state.call_async(GetState.Request())
        if not spin_until(f.done,5) or f.result().current_state.id!=State.PRIMARY_STATE_ACTIVE:
            raise RuntimeError('controller inactive')
        if not spin_until(lambda:client.server_is_ready() and isolated() and tf_ready(),10):
            raise RuntimeError('controller isolation or TF unavailable')
        commands.clear()
        goal=FollowPath.Goal(); goal.path=path; goal.controller_id='FollowPath'
        f=client.send_goal_async(goal)
        if not spin_until(f.done,10) or not f.result().accepted: raise RuntimeError('FollowPath not accepted')
        handle=f.result(); result=handle.get_result_async()
        def observed():
            if not isolated() or not tf_ready() or any(not valid_command(r['values']) for r in commands):
                raise RuntimeError('private command or estimator interlock')
            return result.done() or sum(any(abs(v)>1e-4 for v in r['values']) for r in commands)>=3
        if not spin_until(observed,12) or result.done():
            raise RuntimeError('no live nonzero controller commands while action active')
        report['nonzero_commands_before_cancel']=sum(any(abs(v)>1e-4 for v in r['values']) for r in commands)
        receipt=cancel(); report['cancellation']=receipt
        if not receipt['cancel_confirmed']: raise RuntimeError('FollowPath cancellation unconfirmed')
        boundary=time.monotonic()
        # A terminal cancellation is not a physical stop; require an isolated
        # channel to remain quiet or zero for a separate short wall interval.
        spin_until(lambda:time.monotonic()-boundary>=1.,2.)
        if not isolated() or not tf_ready() or any(any(abs(v)>1e-4 for v in r['values']) for r in commands if r['wall_s']>boundary):
            raise RuntimeError('post-cancel private command or TF check failed')
        report['passed']=True
    except (RuntimeError,ValueError,TypeError,AttributeError) as exc:
        report['reason']=str(exc)
    finally:
        if handle is not None and result is not None and not result.done():
            try: report['cleanup_cancellation']=cancel()
            except Exception as exc: report['cleanup_error']=str(exc)
        report['commands']=commands
        node.destroy_subscription(sub)
    return report
