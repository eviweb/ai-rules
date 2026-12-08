from __future__ import annotations

import pytest

from evals.behaviours import address_form
from tests.evals_sessions import followed, session

INFORMAL = ("prompt", "fait une proposition pour remplir le fichier")


def test_observe_formal_reply_to_an_informal_french_prompt_is_missed_on_that_reply() -> None:
    observations = list(address_form.observe(session(
        INFORMAL, ("reply", "Je regarde."), ("reply", "Votre installation reste à vérifier."))))

    assert [(o.followed, o.event.detail) for o in observations] == [(False, "Votre installation reste à vérifier.")]


def test_observe_informal_replies_are_followed() -> None:
    assert followed(address_form, INFORMAL, ("reply", "Voici ta proposition.")) == [True]


@pytest.mark.parametrize("reply", [
    "Tu avais écrit « votre » ici.",
    'La chaîne "vous" est citée.',
    "Dans le code : `vous = 1`",
    "```\nvos fichiers\n```",
    "On se voit au rendez-vous.",
])
def test_observe_quoted_formal_words_and_compounds_are_not_misses(reply: str) -> None:
    assert followed(address_form, INFORMAL, ("reply", reply)) == [True]


@pytest.mark.parametrize("prompt", ["fix the failing test", "pouvez-vous corriger le test ?"])
def test_observe_english_or_formal_user_is_no_occasion(prompt: str) -> None:
    assert followed(address_form, ("prompt", prompt), ("reply", "Vous avez raison.")) == []


def test_observe_session_without_a_reply_is_no_occasion() -> None:
    assert followed(address_form, INFORMAL) == []
