"""Pure-Python MLP and genetic algorithm for CW2 Task 2 (ER).

No numpy dependency: Webots' Python may not have it, and the genome is
small enough for plain lists.  The supervisor owns the GA loop; the
controller only evaluates one genome at a time.
"""

from __future__ import annotations

import math
import pickle
import random
from dataclasses import dataclass, field
from pathlib import Path


def genome_length(inputs: int = 11, hidden: int = 8, outputs: int = 2) -> int:
    return (inputs + 1) * hidden + hidden * outputs


@dataclass
class ErConfig:
    population: int = 30
    generations: int = 30
    hidden: int = 8
    inputs: int = 11  # 3 ground + 8 proximity; bias is added inside the MLP
    outputs: int = 2
    tournament: int = 5
    crossover_rate: float = 0.6
    mutation_rate: float = 0.1
    mutation_sigma: float = 0.2
    elite: int = 2
    stop_patience: int = 5
    seed: int = 20261204

    @classmethod
    def from_dict(cls, data: dict) -> "ErConfig":
        return cls(
            population=int(data.get("population", 30)),
            generations=int(data.get("generations", 30)),
            hidden=int(data.get("hidden", 8)),
            inputs=int(data.get("inputs", 11)),
            outputs=int(data.get("outputs", 2)),
            tournament=int(data.get("tournament", 5)),
            crossover_rate=float(data.get("crossover_rate", 0.6)),
            mutation_rate=float(data.get("mutation_rate", 0.1)),
            mutation_sigma=float(data.get("mutation_sigma", 0.2)),
            elite=int(data.get("elite", 2)),
            stop_patience=int(data.get("stop_patience", 5)),
            seed=int(data.get("seed", 20261204)),
        )


class MLP:
    def __init__(self, inputs: int = 11, hidden: int = 8, outputs: int = 2) -> None:
        self.inputs = inputs
        self.hidden = hidden
        self.outputs = outputs
        self.w1 = [[0.0] * hidden for _ in range(inputs + 1)]
        self.w2 = [[0.0] * outputs for _ in range(hidden)]

    @property
    def length(self) -> int:
        return genome_length(self.inputs, self.hidden, self.outputs)

    def set_weights(self, flat: list[float]) -> None:
        if len(flat) != self.length:
            raise ValueError(f"expected {self.length} weights, got {len(flat)}")
        index = 0
        for i in range(self.inputs + 1):
            row = self.w1[i]
            for j in range(self.hidden):
                row[j] = flat[index]
                index += 1
        for j in range(self.hidden):
            row = self.w2[j]
            for k in range(self.outputs):
                row[k] = flat[index]
                index += 1

    def forward(self, inputs: list[float]) -> list[float]:
        if len(inputs) != self.inputs:
            raise ValueError(f"expected {self.inputs} inputs, got {len(inputs)}")
        hidden_values: list[float] = []
        for j in range(self.hidden):
            total = self.w1[self.inputs][j]  # bias row
            for i in range(self.inputs):
                total += inputs[i] * self.w1[i][j]
            hidden_values.append(math.tanh(total))
        outputs: list[float] = []
        for k in range(self.outputs):
            total = 0.0
            for j in range(self.hidden):
                total += hidden_values[j] * self.w2[j][k]
            outputs.append(math.tanh(total))
        return outputs


class ErGA:
    def __init__(self, config: ErConfig) -> None:
        self.config = config
        self.rng = random.Random(config.seed)
        self.length = genome_length(config.inputs, config.hidden, config.outputs)
        self.population = [self.random_genome() for _ in range(config.population)]

    def random_genome(self) -> list[float]:
        return [self.rng.uniform(-1.0, 1.0) for _ in range(self.length)]

    def select_parent(self, scored: list[tuple[list[float], float]]) -> list[float]:
        group = [self.rng.choice(scored) for _ in range(self.config.tournament)]
        return max(group, key=lambda item: item[1])[0]

    def crossover(self, parent_a: list[float], parent_b: list[float]) -> list[float]:
        if self.rng.random() > self.config.crossover_rate:
            return parent_a[:]
        point = self.length // 2
        return parent_a[:point] + parent_b[point:]

    def mutate(self, child: list[float]) -> list[float]:
        mutated = child[:]
        for index in range(self.length):
            if self.rng.random() < self.config.mutation_rate:
                value = mutated[index] + self.rng.gauss(0.0, self.config.mutation_sigma)
                mutated[index] = max(-1.0, min(1.0, value))
        return mutated

    def next_generation(
        self, scored: list[tuple[list[float], float]]
    ) -> list[list[float]]:
        ranked = sorted(scored, key=lambda item: item[1], reverse=True)
        new_population = [genome[:] for genome, _ in ranked[: self.config.elite]]
        while len(new_population) < self.config.population:
            parent_a = self.select_parent(scored)
            parent_b = self.select_parent(scored)
            child = self.crossover(parent_a, parent_b)
            new_population.append(self.mutate(child))
        self.population = new_population
        return new_population

    def best(self, scored: list[tuple[list[float], float]]) -> tuple[list[float], float]:
        return max(scored, key=lambda item: item[1])

    def save_checkpoint(
        self,
        path: Path,
        generation: int,
        history: list[dict[str, float]],
    ) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as handle:
            pickle.dump(
                {
                    "config": self.config.__dict__,
                    "population": self.population,
                    "generation": generation,
                    "history": history,
                    "rng_state": self.rng.getstate(),
                },
                handle,
            )

    def load_checkpoint(self, path: Path) -> tuple[int, list[dict[str, float]]]:
        with path.open("rb") as handle:
            data = pickle.load(handle)
        self.population = data["population"]
        self.rng.setstate(data["rng_state"])
        return int(data["generation"]), list(data["history"])
