from dataclasses import replace
from shield_vio.navigation.recovery_verification import RecoveryEvidence,RecoveryStatus,RecoveryVerifier


def sample(epoch,t):
    return RecoveryEvidence(epoch,t,t,True,True,True,True,True)


def test_recovery_requires_fresh_joint_dwell_and_is_revocable():
    g=RecoveryVerifier(dwell_ns=20,max_age_ns=5,max_gap_ns=10)
    epoch=g.begin(0)
    assert g.observe(0,sample(epoch,0)) is RecoveryStatus.VERIFYING
    assert g.observe(10,sample(epoch,10)) is RecoveryStatus.VERIFYING
    assert g.observe(20,sample(epoch,20)) is RecoveryStatus.VERIFIED
    assert g.observe(21,replace(sample(epoch,21),independent_consistent=False)) is RecoveryStatus.HOLD
    assert g.observe(22,sample(epoch,22)) is RecoveryStatus.VERIFYING


def test_repeated_stale_future_or_prior_epoch_cannot_verify():
    g=RecoveryVerifier(dwell_ns=20,max_age_ns=5,max_gap_ns=10)
    epoch=g.begin(0)
    assert g.observe(0,sample(epoch,0)) is RecoveryStatus.VERIFYING
    assert g.observe(1,sample(epoch,0)) is RecoveryStatus.HOLD
    assert g.observe(8,sample(epoch,0)) is RecoveryStatus.HOLD
    assert g.observe(9,sample(epoch,10)) is RecoveryStatus.HOLD
    new=g.begin(10)
    assert g.observe(10,sample(epoch,10)) is RecoveryStatus.HOLD
    assert g.observe(10,sample(new,10)) is RecoveryStatus.VERIFYING


def test_missing_checks_and_clock_gap_restart_dwell():
    g=RecoveryVerifier(dwell_ns=20,max_age_ns=5,max_gap_ns=10)
    e=g.begin(0)
    assert g.observe(0,sample(e,0)) is RecoveryStatus.VERIFYING
    assert g.observe(30,sample(e,30)) is RecoveryStatus.VERIFYING
    assert g.observe(40,replace(sample(e,40),action_completed=False)) is RecoveryStatus.HOLD
    assert g.observe(41,sample(e,41)) is RecoveryStatus.VERIFYING
    assert g.observe(39,sample(e,39)) is RecoveryStatus.HOLD
    assert g.observe(50,sample(e,50)) is RecoveryStatus.HOLD
