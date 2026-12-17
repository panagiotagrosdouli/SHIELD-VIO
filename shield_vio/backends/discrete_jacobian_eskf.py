"""Opt-in experimental backend with discrete nominal-map Jacobian."""

from shield_vio.backends.eskf import ESKFBackend
from shield_vio.estimation.discrete_jacobian import DiscreteJacobianESKF


class DiscreteJacobianESKFBackend(ESKFBackend):
    def __init__(self, noise=None, gravity=None, initial_gyro_bias_std_rps=None):
        super().__init__(noise, gravity, initial_gyro_bias_std_rps)
        self._filter = DiscreteJacobianESKF(noise=noise, gravity=gravity)

    @property
    def name(self):
        return "eskf_discrete_jacobian"
