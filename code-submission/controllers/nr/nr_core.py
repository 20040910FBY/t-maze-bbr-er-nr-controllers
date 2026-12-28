"""Pure spiking core for the NR controller.

The network is a small LIF circuit with 11 sensor input neurons, a
recurrent pool (marker memory M, wall W, junction J, turn gate T,
left/right turn TL/TR, forward F, avoid A), and two decoded wheel
commands.  Direction is held in the M membrane/trace; there is no
hand-written direction flag.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from cw2common import constants as C
from cw2common.lif import LifNetwork, LifParams
from cw2common.perception import clip_wheel

N = 19
GROUND = (0, 1, 2)
PROX = tuple(range(3, 11))
M = 11
W = 12
J = 13
T = 14
TL = 15
TR = 16
F = 17
A = 18

DEFAULTS: dict[str, float] = {
    "substeps": 32.0,
    "tau_m": 0.02,
    "tau_m_mem": 0.50,
    "tau_m_turn": 0.50,
    "tau_m_dist": 10.0,
    "tau_syn": 0.20,
    "tau_syn_mem": 0.50,
    "tau_syn_dist": 1.00,
    "v_th": 1.0,
    "v_reset": 0.0,
    "refractory": 0.002,
    "g_ground": 4.0,
    "g_prox": 3.0,
    "k_forward": 1.5,
    "k_turn": 2.0,
    "k_wall": 1.0,
    "k_avoid": 1.5,
    "w_a_side": 0.1,
    "v_bias": 0.0,
}


@dataclass(frozen=True)
class NrStep:
    v_left: float
    v_right: float
    v: list[float]
    trace: list[float]
    spikes: list[int]


class NrCore:
    """Hand-designed LIF circuit; no learning is performed here."""

    def __init__(self, params: dict[str, float] | None = None) -> None:
        self.params = {**DEFAULTS, **(params or {})}
        self.network = self._build()

    def _build(self) -> LifNetwork:
        p = self.params
        n = N
        w = [[0.0] * n for _ in range(n)]
        bias = [0.0] * n
        tau = [p["tau_m"]] * n
        tau_syn = [p["tau_syn"]] * n

        # Recurrent inputs use tanh(trace): a bounded synaptic transfer,
        # so weights stay O(1) and the circuit does not saturate.
        for g in GROUND:
            w[M][g] = 0.6
        w[M][M] = 3.0
        bias[M] = -0.5
        tau[M] = p["tau_m_mem"]
        tau_syn[M] = p["tau_syn_mem"]

        # Side walls -> W (wall-follow signal).
        for k in range(3, 9):
            w[W][k] = 0.5
        bias[W] = -0.5

        # J is the junction/distance integrator: slow ramp of forward
        # activity; T inhibits it after the turn.
        w[J][F] = 1.3
        w[J][T] = -0.5
        bias[J] = 0.0
        tau[J] = p["tau_m_dist"]
        tau_syn[J] = p["tau_syn_dist"]

        # Turn gate T: started by J, sustained briefly; walls end it.
        w[T][J] = 2.0
        w[T][M] = 0.8
        for k in range(3, 9):
            w[T][k] = -0.05
        w[T][T] = 0.0
        bias[T] = -0.5
        tau[T] = p["tau_m_turn"]

        # Direction is a bias on the T-gated turn; M alone does not fire
        # either turn neuron.
        w[TL][T] = 1.5
        w[TL][M] = -1.5
        bias[TL] = 0.5
        w[TR][T] = 1.5
        w[TR][M] = 1.5
        bias[TR] = -1.0

        bias[F] = 1.2
        w[F][A] = -2.0

        w[A][9] = 1.0
        w[A][10] = 1.0
        for k in range(3, 9):
            w[A][k] = p["w_a_side"]
        bias[A] = -0.5

        lif_params = LifParams(
            dt=0.001,
            tau_m=p["tau_m"],
            v_th=p["v_th"],
            v_reset=p["v_reset"],
            refractory=p["refractory"],
            tau_syn=p["tau_syn"],
        )
        return LifNetwork(n, w, bias, lif_params, tau_m=tau, tau_syn=tau_syn)

    def reset(self) -> None:
        self.network.reset()

    def encode(self, ground_black: tuple[float, ...], prox: list[float]) -> list[float]:
        external = [0.0] * N
        for index, value in enumerate(ground_black[:3]):
            external[GROUND[index]] = self.params["g_ground"] * float(value)
        for index, value in enumerate(prox[:8]):
            external[PROX[index]] = self.params["g_prox"] * float(value)
        return external

    def decode(self, trace: list[float]) -> tuple[float, float]:
        p = self.params
        base = max(
            0.0,
            p["k_forward"] * math.tanh(trace[F])
            - p["k_avoid"] * math.tanh(trace[A])
            + p["v_bias"],
        )
        turn = p["k_turn"] * math.tanh(trace[TR] - trace[TL])
        left_wall = max(trace[6], trace[7], trace[8])
        right_wall = max(trace[3], trace[4], trace[5])
        steer = p["k_wall"] * math.tanh(left_wall - right_wall)
        return (
            clip_wheel(base + turn + steer),
            clip_wheel(base - turn - steer),
        )

    def step(
        self,
        ground_black: tuple[float, ...],
        prox: list[float],
    ) -> NrStep:
        external = self.encode(ground_black, prox)
        counts = self.network.run(external, int(self.params["substeps"]))
        v_left, v_right = self.decode(self.network.trace)
        return NrStep(
            v_left=v_left,
            v_right=v_right,
            v=list(self.network.v),
            trace=list(self.network.trace),
            spikes=list(counts),
        )
