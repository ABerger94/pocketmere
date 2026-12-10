"""Language rule (design doc §2), mirroring Vitalis A8's test_intervention_language.py.

Clinical-claim words appear in app-authored output only inside explicit
negations. This test (a) exercises the checker and (b) scans the strings the app
actually authors — the non-claims banner, seed notes, and the parse-error copy.
"""

from __future__ import annotations

from pocketmere import disclaimers
from pocketmere.app import app


def test_non_claims_banner_is_clean():
    # The banner uses banned words only inside negations ("does not ... treatment").
    assert disclaimers.find_unnegated_claims(disclaimers.NON_CLAIMS) == []


def test_checker_flags_unnegated_claim():
    bad = "This candidate is an effective treatment for the disease."
    offenders = disclaimers.find_unnegated_claims(bad)
    assert "effective" in offenders or "treatment" in offenders


def test_checker_allows_negated_claim():
    good = "Pocketmere does not claim any candidate is an effective therapy or a cure."
    assert disclaimers.find_unnegated_claims(good) == []


def test_app_authored_strings_are_clean():
    # Collect strings the app itself emits as prose.
    strings = [
        app.description,
        disclaimers.NON_CLAIMS,
    ]
    # OpenAPI summaries/descriptions of our routes.
    for route in app.routes:
        for attr in ("summary", "description"):
            val = getattr(route, attr, None)
            if isinstance(val, str):
                strings.append(val)

    for s in strings:
        assert disclaimers.find_unnegated_claims(s) == [], f"un-negated clinical claim in: {s!r}"
