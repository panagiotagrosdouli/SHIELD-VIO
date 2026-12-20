"""Opt-in experimental startup-only ZUPT on the pinned OpenVINS checkout.

Apply AFTER the existing audited Jazzy patch, only in the moving pilot.
No effect unless SHIELD_ZUPT_BOOTSTRAP_ONLY=1 in the fresh process.
"""
import argparse
from pathlib import Path
import subprocess

REVISION='69488123ed9362dd44b6f28e7f4680abbff1442b'
CPP='ov_msckf/src/core/VioManager.cpp'
HEADER='ov_msckf/src/core/VioManager.h'
COND='if (is_initialized_vio && updaterZUPT != nullptr && (!params.zupt_only_at_beginning || !has_moved_since_zupt)) {'


def transform(cpp,header):
    marker='  bool has_moved_since_zupt = false;'
    if header.count(marker)!=1 or cpp.count(COND)!=3 or cpp.count('#include "VioManager.h"')!=1: raise ValueError('pinned source anchor mismatch')
    anchor=COND+'\n    // If the same state time, use the previous timestep decision\n    if (state->_timestamp != message.timestamp) {'
    if cpp.count(anchor)!=1: raise ValueError('pinned real-camera update anchor mismatch')
    bootstrap='''// Pilot-only: retain stationary initialization but end the ZUPT bootstrap
  // independently of disparity, before authorizing any simulated motion.
  const char *shield_bootstrap = std::getenv("SHIELD_ZUPT_BOOTSTRAP_ONLY");
  if (is_initialized_vio && !shield_zupt_bootstrap_closed && shield_bootstrap != nullptr &&
      std::string(shield_bootstrap) == "1" && startup_time >= 0.0 && message.timestamp - startup_time >= 1.0) {
    shield_zupt_bootstrap_closed = true;
    did_zupt_update = false;
    PRINT_INFO("[SHIELD-ZUPT] bootstrap closed at %.9f\\n", message.timestamp);
  }
  '''
    cpp=cpp.replace(anchor,bootstrap+anchor).replace(COND,COND.replace('updaterZUPT != nullptr','updaterZUPT != nullptr && !shield_zupt_bootstrap_closed')).replace('#include "VioManager.h"','#include "VioManager.h"\n#include <cstdlib>')
    header=header.replace(marker,marker+'\n  bool shield_zupt_bootstrap_closed = false;')
    return cpp,header


def patch(root):
    def git(*args): return subprocess.check_output(['git','-C',str(root),*args],text=True)
    if git('rev-parse','HEAD').strip()!=REVISION: raise ValueError('unexpected upstream revision')
    cpp,header=(root/CPP).read_text(),(root/HEADER).read_text()
    if header!=git('show',f'HEAD:{HEADER}'): raise ValueError('unexpected header modification')
    # The existing Jazzy migration must have applied its actual camera ZUPT timestamp fix.
    if 'timelastupdate = state->_timestamp;\n      propagator->clean_old_imu_measurements' not in cpp: raise ValueError('missing Jazzy runtime export patch')
    new_cpp,new_header=transform(cpp,header); (root/CPP).write_text(new_cpp); (root/HEADER).write_text(new_header)
    print(git('diff','HEAD','--',CPP,HEADER))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('repo',type=Path); patch(p.parse_args().repo)
