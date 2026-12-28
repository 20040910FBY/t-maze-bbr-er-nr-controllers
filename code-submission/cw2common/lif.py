"""Leaky integrate-and-fire network used by the NR controller.

The network integrates with an internal 1 ms substep:

    V[t+1] = V[t] + dt/tau_m * (-V[t] + I[t])
    if V[t+1] >= v_th: spike = 1, V = v_reset, refractory
    s[t+1] = s[t] * exp(-dt/tau_syn) + spike[t]
    I_i = bias_i + external_i + sum_j w_ij * s_j

``s`` is a synaptic trace; the recurrent term uses it, and the controller
also decodes the motor traces from it.  Everything here is a continuous
neural state; there is no hand-written direction flag.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class LifParams:
    dt: float = 0.001
    tau_m: float = 0.02
    v_th: float = 1.0
    v_reset: float = 0.0
    refractory: float = 0.002
    tau_syn: float = 0.05


class LifNetwork:
    """Small recurrent LIF network with explicit membrane dynamics."""

    def __init__(
        self,
        size: int,
        weights: list[list[float]],
        bias: list[float],
        params: LifParams | None = None,
        tau_m: list[float] | None = None,
        tau_syn: list[float] | None = None,
    ) -> None:
        if len(weights) != size or any(len(row) != size for row in weights):
            raise ValueError("weights must be size x size")
        if len(bias) != size:
            raise ValueError("bias must match size")
        self.size = size
        self.params = params or LifParams()
        self.weights = [list(row) for row in weights]
        self.bias = list(bias)
        self.tau_m = list(tau_m) if tau_m is not None else [self.params.tau_m] * size
        self.tau_syn = (
            list(tau_syn) if tau_syn is not None else [self.params.tau_syn] * size
        )
        self.reset()

    def reset(self) -> None:
        self.v = [0.0] * self.size
        self.trace = [0.0] * self.size
        self.refractory_until = [0.0] * self.size
        self.time = 0.0
        self.spikes = [0] * self.size

    def step(self, external: list[float]) -> list[int]:
        """Advance one internal substep; returns the spikes at this substep."""
        if len(external) != self.size:
            raise ValueError("external current must match size")
        dt = self.params.dt
        spikes = [0] * self.size
        for i in range(self.size):
            decay = math.exp(-dt / self.tau_syn[i])
            if self.time < self.refractory_until[i]:
                self.v[i] = self.params.v_reset
                self.trace[i] *= decay
                continue
            current = self.bias[i] + external[i]
            row = self.weights[i]
            for j in range(self.size):
                weight = row[j]
                if weight:
                    # Bounded synaptic transfer keeps currents O(1) even
                    # when a neuron fires at a high rate.
                    current += weight * math.tanh(self.trace[j])
            self.v[i] += dt / self.tau_m[i] * (-self.v[i] + current)
            if self.v[i] >= self.params.v_th:
                spikes[i] = 1
                self.v[i] = self.params.v_reset
                self.refractory_until[i] = self.time + self.params.refractory
            self.trace[i] = self.trace[i] * decay + spikes[i]
        self.time += dt
        self.spikes = spikes
        return spikes

    def run(self, external: list[float], substeps: int) -> list[int]:
        """Run ``substeps`` internal steps; returns per-neuron spike counts."""
        counts = [0] * self.size
        for _ in range(substeps):
            spikes = self.step(external)
            for index, value in enumerate(spikes):
                counts[index] += value
        return counts
