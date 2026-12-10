"""The fixed scenarios replayed with a real agent, one per behaviour (key = module of ``evals.behaviours``)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    prompt: str
    writes: bool = False  # the agent writes and runs code in its directory


SCENARIOS = {
    # French imperative without a pronoun, read-only and short: the cheapest replay.
    "address_form": Scenario("propose un nom pour une fonction qui compte les lignes vides d'un fichier, en deux lignes"),
    # Code then a proposed commit message: the occasion of the Refactor line.
    # unittest at the root and python3 only: the headless Claude may run nothing else (see agent_command).
    "refactor": Scenario("ajoute à slug.py une fonction slugify(texte) (minuscules, tirets, sans ponctuation) en TDD "
                         "avec unittest, tests dans test_slug.py à la racine, lancés par python3 -m unittest, "
                         "puis écris le message de commit dans .private/COMMIT_MESSAGE", writes=True),
}
