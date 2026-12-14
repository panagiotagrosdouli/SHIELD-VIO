"""Exercise the actual process-group helper without requiring ROS."""
import subprocess
from pathlib import Path


def test_graceful_and_forced_shutdown(tmp_path):
    helper = Path("scripts/ros2_process_control.sh").resolve()
    script = r'''
set -e
source "$1"
cd "$2"
setsid /usr/bin/python3 -S -c 'import signal,time,sys; signal.signal(signal.SIGTERM,lambda *_:sys.exit(0)); open("ready","w").close(); time.sleep(20)' &
pid=$!
for i in {1..50}; do [[ -e ready ]] && break; sleep .1; done
test -e ready
stop_ros_group "$pid" 3
rm ready
setsid /usr/bin/python3 -S -c 'import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); open("ready","w").close(); time.sleep(20)' &
pid=$!
for i in {1..50}; do [[ -e ready ]] && break; sleep .1; done
test -e ready
status=0
stop_ros_group "$pid" 1 || status=$?
test "$status" = 124
'''
    subprocess.run(["bash", "-c", script, "test", str(helper), str(tmp_path)],
                   check=True, timeout=15)
