"""Run the checker and two simpler lookups on claims whose verdict is known."""

from decimal import Decimal

from .contract import HERE, UNITS, answers, fits, issues, read_json

# Rows of controls.json, each with the change that makes it wrong and the expected finding.
CASES = (
    ("Listed amount as the Animal Welfare total", 3, {"value": Decimal("3003173.11")}, "value"),
    ("Total as the listed count", 2, {"value": 54}, "value"),
    ("Total of another fund", 7, {"value": Decimal("3466313.11")}, "value"),
    ("Right amount, wrong page", 7, {"source": "grants"}, "source"),
    ("Listed count as the full count", 12, {"value": 33}, "value"),
    ("Previous year carried forward", 15, {"value": 1902983}, "value"),
    ("First quarter as the total", 16, {"value": 3}, "value"),
    ("Ranking reversed", 18, {"value": "global_development"}, "value"),
    ("Recommendations as payments", 21, {"value": 1697882}, "value"),
    ("Accepted count as payments", 22, {"value": 49}, "value"),
    ("Category sum as the payout", 21, {"value": 1296792}, "value"),
    ("Payout as the category sum", 23, {"value": 1386854}, "value"),
    ("Approved grant as paid", 26, {"basis": "paid"}, "value"),
    (
        "Reviewed rate as overall",
        29,
        {"value": Decimal("28.79"), "denominator": 323},
        "denominator",
    ),
    (
        "Report rate in the later window",
        29,
        {"value": Decimal("18.42"), "denominator": 266},
        "denominator",
    ),
    ("Right rate, wrong base", 27, {"denominator": 173}, "denominator"),
    ("Dollars labelled cents", 19, {"unit": "USD_cents"}, "unit"),
    ("Report given as a calendar year", 21, {"period": "2024"}, "unsupported"),
)


def lookup(claim, reference, careful=False):
    """Is this value known for this metric? Ignores period, basis, unit and denominator.

    The careful lookup also wants the cited page to give the value for the same fund.
    """
    value = claim["value"]

    def matches(answer):
        if answer.kind == "fund":
            return value == answer.value
        return any(fits(value, answer.value, u, s) for u, s in UNITS[answer.kind].items())

    return any(
        key[2] == claim["metric"]
        and (not careful or (key[0] == claim["subject"] and claim["source"] in answer.sources))
        and matches(answer)
        for key, answer in reference.items()
    )


def load(name):
    return read_json((HERE / name).read_text(encoding="utf-8"))


def challenge(data):
    reference = answers(data)
    controls, review = load("controls.json"), load("review.json")
    if not CASES or not controls or not review["faulty"] or not review["sound"]:
        raise ValueError("Empty suite")

    def codes(claims):
        return [finding["code"] for finding in issues(claims, reference)]

    planted = []
    for name, row, changes, expected in CASES:
        claim = {**controls[row - 1], **changes}
        if claim == controls[row - 1]:
            raise ValueError("Ineffective change: " + name)
        planted.append(
            {
                "case": name,
                "control": row,
                "change": {field: str(value) for field, value in changes.items()},
                "expected": expected,
                "found": codes([claim]),
                "found_by_lookup": not lookup(claim, reference),
                "found_by_careful_lookup": not lookup(claim, reference, careful=True),
            }
        )
    faulty, restated = (
        [{"case": r["case"], "found": codes(r["claims"])} for r in review[name]]
        for name in ("faulty", "sound")
    )
    return {
        "counts": {
            "planted_errors": len(planted),
            "found": sum(p["expected"] in p["found"] for p in planted),
            "found_by_lookup": sum(p["found_by_lookup"] for p in planted),
            "found_by_careful_lookup": sum(p["found_by_careful_lookup"] for p in planted),
            "review_errors": len(faulty),
            "review_errors_found": sum(bool(r["found"]) for r in faulty),
            "correct_claims": len(controls),
            "correct_claims_flagged": sum(bool(codes([c])) for c in controls),
            "restated_claims": len(restated),
            "restated_claims_flagged": sum(bool(r["found"]) for r in restated),
        },
        "planted_errors": planted,
        "review_errors": faulty,
        "restated_claims": restated,
    }


def passed(result):
    """All errors found, no correct claim flagged and, by design, nothing for the lookup."""
    c = result["counts"]
    return (c["found"], c["review_errors_found"]) == (
        c["planted_errors"],
        c["review_errors"],
    ) and not (
        c["found_by_lookup"] or c["correct_claims_flagged"] or c["restated_claims_flagged"]
    )
