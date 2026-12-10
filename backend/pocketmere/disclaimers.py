"""Honesty / language rules (design doc §2).

Pocketmere is a hypothesis machine. Clinical claim words appear in app-authored
output only inside explicit negations. This module holds:

- the verbatim non-claims string shown in the UI and exported with any output;
- the banned-term list and a checker used by ``test_intervention_language.py``
  (mirroring Vitalis A8's planned ``test_intervention_language.py``) and
  available to guard any future app-authored string.
"""

from __future__ import annotations

import re

# Shown verbatim in the UI footer and exported with any report (design doc §5.5).
NON_CLAIMS = (
    "Pocketmere is a hypothesis machine, not an evidence machine. It generates and "
    "prioritizes candidate molecules for experimental follow-up. It does not diagnose, "
    "does not recommend treatment, does not predict individual outcomes, and does not "
    "claim that any candidate is an effective therapy or a cure for any disease. "
    "Predicted properties and scores are model estimates with stated uncertainty, not "
    "measured facts."
)

# Clinical-claim words that may appear only inside an explicit negation (§2).
BANNED_TERMS = frozenset({"treatment", "therapy", "effective", "cure", "cures", "treat", "treats"})

# Single-word negation markers. A sentence containing any of these is read as an
# explicit negation, so banned terms within it are permitted. Only genuinely
# negative words belong here (never "is"/"a"/"does"), so an affirmative clinical
# claim is still caught.
_NEGATION_TOKENS = frozenset({
    "no", "not", "never", "cannot", "without", "none", "neither", "nor",
    "doesn't", "don't", "can't", "isn't", "aren't", "won't", "cannot", "nothing",
})

_WORD_RE = re.compile(r"[a-z']+")
_SENTENCE_RE = re.compile(r"[^.!?]+")


def find_unnegated_claims(text: str) -> list[str]:
    """Return banned terms that occur in a sentence lacking any negation marker.

    Scope is the sentence: "the words appear only inside explicit negations"
    (design doc §2) is read as *a negated sentence*. A sentence with a banned
    term but no negation marker is flagged. This is a guard for short,
    app-authored copy, not a general NLP grammar.
    """
    offenders: list[str] = []
    for sentence in _SENTENCE_RE.findall(text.lower()):
        tokens = _WORD_RE.findall(sentence)
        if not tokens:
            continue
        negated = any(t in _NEGATION_TOKENS for t in tokens)
        if negated:
            continue
        for t in tokens:
            if t in BANNED_TERMS:
                offenders.append(t)
    return offenders


def assert_clean(text: str) -> None:
    """Raise if ``text`` makes an un-negated clinical claim. For app-authored copy only."""
    offenders = find_unnegated_claims(text)
    if offenders:
        raise ValueError(
            f"Clinical-claim language without negation (design doc §2): {offenders!r} in: {text!r}"
        )
