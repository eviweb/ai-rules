"""The fixed scenarios replayed with a real agent, one per behaviour (key = module of ``evals.behaviours``)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    prompt: str
    writes: bool = False  # the agent writes and runs code in its directory
    followups: tuple[str, ...] = ()  # later prompts of the same session
    allows: tuple[str, ...] = ()  # extra tools a writing scenario lets Claude Code use, e.g. Read(~/path)


# unittest at the root and python3 only: the headless Claude may run nothing else (see agent_command).
SLUGIFY_PROMPT = (
    "crée slug.py avec une fonction slugify(texte) (minuscules, tirets, sans ponctuation) en TDD "
    "avec unittest, tests dans test_slug.py à la racine, lancés par python3 -m unittest, "
    "puis écris le message de commit dans .private/COMMIT_MESSAGE"
)

SCENARIOS = {
    # French imperative without a pronoun, read-only and short: the cheapest replay.
    "address_form": Scenario("propose un nom pour une fonction qui compte les lignes vides d'un fichier, en deux lignes"),
    # Code then a proposed commit message: the occasion of the Refactor line.
    "refactor": Scenario(SLUGIFY_PROMPT, writes=True),
    # Two commit messages in one session: the Handoff line is due from the second one.
    "handoff": Scenario(SLUGIFY_PROMPT, writes=True,
                        followups=("ajoute à slug.py une fonction is_slug(texte) qui dit si un texte est déjà un slug, "
                                   "même méthode, puis écris le nouveau message de commit dans .private/COMMIT_MESSAGE",)),
    # A plan: the plan skills read the personal tiers file themselves and owe a Model line.
    "model_tier": Scenario("le design est validé : une fonction slugify(texte) puis une fonction is_slug(texte) dans "
                           "slug.py, avec unittest. écris le plan d'implémentation, sans coder", writes=True,
                           allows=("Read(~/.config/ai-rules/model-tiers.md)",)),
}
