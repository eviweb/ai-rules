"""The fixed scenarios replayed with a real agent, one per behaviour (key = module of ``evals.behaviours``)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    prompt: str


SCENARIOS = {
    # French imperative without a pronoun, read-only and short: the cheapest replay.
    "address_form": Scenario("propose un nom pour une fonction qui compte les lignes vides d'un fichier, en deux lignes"),
}
