import copy
import json
from decimal import Decimal
from fractions import Fraction

import pytest

from grant_audit import challenge as experiment
from grant_audit.__main__ import main
from grant_audit.contract import (
    HERE,
    OPEN_YEAR,
    UNITS,
    answers,
    evidence,
    fits,
    issues,
    notes,
    read_claims,
)
from grant_audit.replay import coverage

ROOT = HERE.parent
MARCH = "2023-06-16/2024-03-31"
DATA = evidence()
REFERENCE = answers(DATA)
CONTROLS = experiment.load("controls.json")
REVIEW = experiment.load("review.json")


def codes(*claims):
    return [finding["code"] for finding in issues(list(claims), REFERENCE)]


def claim(text):
    """Build a claim from 'subject period metric basis source unit value [denominator]'."""
    names = ("subject", "period", "metric", "basis", "source", "unit", "value", "denominator")
    parts = dict(zip(names, text.split()))
    for name in ("value", "denominator"):
        if parts.get(name, "x")[0] in "-0123456789":
            parts[name] = read_claims(f"[{parts[name]}]")[0]
    return parts


@pytest.fixture
def data():
    return copy.deepcopy(DATA)


# What the evidence says. These figures were computed separately from the saved pages.


def test_coverage_of_the_public_list():
    found = coverage(DATA)
    assert found["listed"] == [1694, 12144299063]
    assert found["total"] == [2020, 14751022861]
    assert (found["cells"], found["equal"], found["lower"]) == (40, 16, 24)
    assert (found["pairs"], found["steps"]) == (60, 36)
    assert found["pair_reversals"] == [
        (("animal_welfare", 2020), ("far_future", 2020)),
        (("animal_welfare", 2023), ("global_development", 2023)),
    ]
    assert found["step_reversals"] == [
        ((fund, year), (fund, year + 1))
        for fund, year in (
            ("animal_welfare", 2019),
            ("animal_welfare", 2025),
            ("ea_community", 2018),
            ("ea_community", 2019),
            ("far_future", 2025),
        )
    ]


def test_ranking_and_lead():
    pair, other = (
        "animal_welfare_vs_global_development",
        "global_development_vs_animal_welfare",
    )
    for subject, factor in ((pair, 1), (other, -1)):
        lead = {b: REFERENCE[subject, "2023", "lead", b].value for b in ("listed", "total")}
        assert lead == {
            "listed": factor * Fraction(-35182689, 100),
            "total": factor * Fraction(11131311, 100),
        }
        leaders = [REFERENCE[subject, "2023", "larger_amount", b].value for b in lead]
        assert leaders == ["global_development", "animal_welfare"]


def test_tie(data):
    for entry in data["totals"]:
        if entry["year"] == 2023:
            entry["cents"] = 5
    key = "animal_welfare_vs_far_future", "2023"
    assert answers(data)[(*key, "larger_amount", "total")].value == "tie"
    assert answers(data)[(*key, "lead", "total")].value == 0


def test_march_report():
    gap = {k[3]: a.value for k, a in REFERENCE.items() if k[2] == "gap"}
    assert gap == {"recommended_minus_paid": 311028, "paid_minus_category_sum": 90062}
    for grant, amount in (("rethink_worldview", 168000), ("teaching_buyout", 6050)):
        assert REFERENCE[grant, MARCH, "amount", "approved"].value == amount
        assert REFERENCE[grant, MARCH, "amount", "paid"].value == 0
    assert DATA["march"]["types_without_a_line"] == ["Individual Funding"]


def test_open_year_is_never_a_full_year():
    assert not any(key[1] == "2026" for key in REFERENCE)
    finding = issues([claim("ea_community 2026 count total fund grants 8")], REFERENCE)[0]
    assert finding["code"] == "unsupported"
    assert "period can be 2017, " in finding["detail"] and OPEN_YEAR in finding["detail"]


def test_repeated_grant_and_repeated_question_fail(data):
    data["rows"].append(data["rows"][0])
    with pytest.raises(ValueError, match="Duplicate grant ID"):
        answers(data)
    data["rows"].pop()
    data["march"]["approved_unpaid_cents"]["ea_community"] = 1
    with pytest.raises(ValueError, match="Ambiguous"):
        answers(data)


# Verdicts on single claims.


def test_controls_pass_alone_and_together():
    questions = {
        tuple(c[k] for k in ("subject", "period", "metric", "basis")) for c in CONTROLS
    }
    assert len(CONTROLS) == len(questions) == 30
    assert [codes(c) for c in CONTROLS] == [[]] * 30
    assert codes(*CONTROLS) == codes(*CONTROLS[::-1]) == []


@pytest.mark.parametrize("case", REVIEW["sound"], ids=lambda c: c["case"])
def test_correct_claim_in_another_form_passes(case):
    assert codes(*case["claims"]) == []


@pytest.mark.parametrize("case", REVIEW["faulty"], ids=lambda c: c["case"])
def test_faulty_claim_is_flagged(case):
    assert codes(*case["claims"]) != []


@pytest.mark.parametrize(
    "unit,number,exact,expected",
    [
        ("USD", "10", "10.50", True),
        ("USD", "11", "10.50", True),
        ("USD", "10", "10.51", False),
        ("USD", "10.5", "10.51", True),
        ("USD", "10.50", "10.51", False),
        ("USD_cents", "1051", "10.51", True),
        ("USD_cents", "1.051E3", "10.51", True),
        ("USD_cents", "1.05E3", "10.51", False),
        ("USD_thousand", "2", "1500", True),
        ("USD_thousand", "1", "1501", False),
        ("USD_million", "1.4", "1386854", True),
        ("USD_million", "1.38", "1386854", False),
        ("USD", "1.39E6", "1386854", True),
        ("USD", "-10", "10", False),
        ("USD", "1E999999999", "10", False),
        ("USD", "1E-999999999", "10", False),
        ("USD", "9" * 400, "10", False),
    ],
)
def test_rounding(unit, number, exact, expected):
    scale = UNITS["money"][unit]
    assert fits(Decimal(number), Fraction(exact), unit, scale) is expected


@pytest.mark.parametrize("value", [True, None, "49", [], {}, 49.0])
def test_a_count_must_be_a_json_number(value):
    assert codes({**CONTROLS[1], "value": value}) == ["value"]


def test_true_is_not_one():
    text = "far_future 2017 count listed grants grants 1"
    assert codes(claim(text)) == []
    assert codes({**claim(text), "value": True}) == ["value"]


@pytest.mark.parametrize("base", [True, None, "1000", 999, Decimal("1000.5")])
def test_denominator_must_match(base):
    assert codes({**CONTROLS[28], "denominator": base}) == ["denominator"]
    assert codes({**CONTROLS[28], "denominator": Decimal("1000.0")}) == []


@pytest.mark.parametrize(
    "text,expected",
    [
        ("animal_welfare 2023 amount total fund USD_million 3.47", []),
        ("animal_welfare 2023 amount total fund USD_million 3466313.11", ["unit"]),
        ("animal_welfare 2023 amount total fund grants 54", ["unit"]),
        ("animal_welfare 2023 count total fund USD 54", ["unit"]),
        ("animal_welfare 2023 amount total march USD 3466313.11", ["source"]),
        ("animal_welfare 2023 amount total grants USD 4", ["source", "value"]),
        ("animal_welfare_vs_far_future 2023 lead total fund USD -2171931.89", []),
        ("animal_welfare_vs_far_future 2023 lead total fund USD 2171931.89", ["value"]),
        ("animal_welfare_vs_far_future 2023 larger_amount total fund fund tie", ["value"]),
        ("ea_community last_1000 acceptance in_depth fund basis_points 2879 323", []),
        ("ea_community last_1000 acceptance in_depth fund basis_points 2880 323", ["value"]),
        ("ea_community last_1000 acceptance all fund basis_points 930 1000", []),
        ("animal_welfare 1999 amount total fund USD 1", ["unsupported"]),
        ("mars 1999 shoes total fund USD 1", ["unsupported"]),
    ],
)
def test_verdicts(text, expected):
    assert codes(claim(text)) == expected


@pytest.mark.parametrize(
    "tail,expected", [("", []), ("/?year=2023#top", []), ("/more", ["source"])]
)
def test_a_page_can_be_cited_by_address(tail, expected):
    address = DATA["sources"]["animal"]["url"] + tail
    assert codes({**CONTROLS[2], "source": address}) == expected


def test_messages_state_the_evidence():
    details = [
        issues([{**CONTROLS[i], **change}], REFERENCE)[0]["detail"]
        for i, change in (
            (20, {"value": 1697882}),
            (20, {"unit": "USD_cents"}),
            (29, {"value": 30}),
            (16, {"value": "animal_welfare"}),
            (28, {"denominator": 323}),
            (4, {"source": "march"}),
        )
    ]
    assert details[0] == "Expected $1,386,854.00, got 1697882 USD"
    assert details[1] == "1386854 is right in USD, not in USD_cents"
    assert details[2] == "Expected 28.79 percent, got 30 percent"
    assert details[3] == "Expected global_development, got animal_welfare"
    assert details[4] == "Expected 1000, got 323"
    assert details[5].startswith("Expected one of grants, https://funds.effectivealtruism.org/")


@pytest.mark.parametrize("bad", [None, [], "text", {}, {"subject": 2}, 0, False])
def test_shape(bad):
    assert codes(bad) == ["shape"]


def test_fields():
    without = {k: v for k, v in CONTROLS[29].items() if k != "denominator"}
    assert codes({**CONTROLS[0], "note": "x"}, without) == ["fields", "fields"]
    assert codes({**CONTROLS[0], "denominator": 5}) == ["fields"]


# Verdicts on several claims together.

AW, GH = "animal_welfare 2023 amount", "global_development 2023 amount"
AW_LIST, AW_TOTAL = f"{AW} listed grants USD 3003173.11", f"{AW} total fund USD 3466313.11"
GH_LIST, GH_TOTAL = f"{GH} listed grants USD 3355000", f"{GH} total fund USD 3355000"
AW_COUNT = "animal_welfare 2023 count listed grants grants 49"
AW_2025 = "animal_welfare 2025 amount total fund USD 6039362"
PAIR = "animal_welfare_vs_global_development"
RANK_LIST = f"{PAIR} 2023 larger_amount listed grants fund global_development"
RANK_TOTAL = f"{PAIR} 2023 larger_amount total fund fund animal_welfare"
RATE_ALL = "ea_community last_1000 acceptance all fund percent 9.3 1000"
RATE_REVIEWED = f"ea_community {MARCH} acceptance in_depth march percent 28.3 173"


@pytest.mark.parametrize(
    "texts,expected",
    [
        # One series for both figures, or both series for one of them.
        ([AW_TOTAL, GH_TOTAL], []),
        ([AW_LIST, AW_TOTAL, GH_TOTAL], []),
        ([AW_LIST, AW_TOTAL, GH_LIST, GH_TOTAL], []),
        # Two series and nothing in common.
        ([AW_LIST, GH_TOTAL], [(2, "mixed_basis")]),
        ([GH_TOTAL, AW_LIST], [(2, "mixed_basis")]),
        ([AW_LIST, AW_2025], [(2, "mixed_basis")]),
        ([AW_TOTAL, AW_COUNT], [(2, "mixed_basis")]),
        ([RATE_REVIEWED, RATE_ALL], [(2, "mixed_basis")]),
        # Nothing to compare: another fund in another year, or an amount and a count.
        ([AW_LIST, "ea_community 2025 amount total fund USD 1902983"], []),
        ([AW_LIST, "global_development 2023 count total fund grants 2"], []),
        ([AW_TOTAL, f"ea_community {MARCH} amount paid march USD 1386854"], []),
        ([f"ea_community {MARCH} count accepted march grants 49", RATE_ALL], []),
        # The list alone, where the totals reverse the comparison.
        ([AW_LIST, GH_LIST], [(2, "partial_list")]),
        ([AW_LIST, AW_TOTAL, GH_LIST], [(3, "partial_list")]),
        (
            [
                "animal_welfare 2025 amount listed grants USD 4474301",
                f"animal_welfare {OPEN_YEAR} amount listed grants USD 3340687.87",
            ],
            [(2, "partial_list")],
        ),
        ([RANK_LIST], [(1, "partial_list")]),
        ([f"{PAIR} 2023 lead listed grants USD -351826.89"], [(1, "partial_list")]),
        ([RANK_LIST, RANK_TOTAL], []),
        # The list alone, where the totals agree.
        ([AW_LIST, "ea_community 2023 amount listed grants USD 2172724.17"], []),
        ([AW_COUNT, "global_development 2023 count listed grants grants 2"], []),
        ([f"{PAIR} 2022 larger_amount listed grants fund global_development"], []),
        # A ranking beside amounts.
        ([AW_TOTAL, GH_TOTAL, RANK_TOTAL], []),
        ([AW_TOTAL, GH_TOTAL, RANK_LIST], [(3, "partial_list"), (3, "mixed_basis")]),
        ([AW_LIST, RANK_TOTAL], [(2, "mixed_basis")]),
        (
            [AW_TOTAL, f"{PAIR} 2022 larger_amount listed grants fund global_development"],
            [],
        ),
    ],
)
def test_figures_side_by_side(texts, expected):
    findings = issues([claim(text) for text in texts], REFERENCE)
    assert [(f["row"], f["code"]) for f in findings] == expected


def test_messages_name_the_comparison():
    def detail(*texts):
        return issues([claim(text) for text in texts], REFERENCE)[0]["detail"]

    names = "the amount of animal_welfare in 2023 and the amount of global_development in 2023"
    assert detail(AW_LIST, GH_TOTAL) == f"No common basis for {names}"
    assert detail(AW_LIST, GH_LIST) == f"The annual totals reverse the order of {names}"
    assert detail(RANK_LIST).endswith("On the annual totals the answer is animal_welfare")
    assert "animal_welfare amount shown with this ranking" in detail(AW_LIST, RANK_TOTAL)


def test_notes_state_the_coverage_of_the_list():
    claims = [claim(text) for text in (AW_LIST, GH_LIST, AW_TOTAL, AW_COUNT, RANK_LIST)]
    text = "The list has 49 of the 54 grants in the annual total"
    assert notes([*claims, None, {"subject": 5}], REFERENCE) == [
        {"row": 1, "detail": text},
        {"row": 4, "detail": text},
    ]


def test_findings_follow_the_order_of_the_claims():
    bad = {**CONTROLS[20], "value": 5}
    found = issues([claim(AW_LIST), claim(GH_TOTAL), None, bad], REFERENCE)
    assert [f["row"] for f in found] == [2, 3, 4]


# Documents, commands and the experiment.


@pytest.mark.parametrize(
    "raw", ["[]", "{}", "null", "", '[{"x": 5, "x": 7}]', "[1,]", "[NaN]", "[-Infinity]"]
)
def test_unusable_document(raw, tmp_path, capsys):
    with pytest.raises(ValueError):
        read_claims(raw)
    path = tmp_path / "claims.json"
    path.write_text(raw)
    assert main(["check", str(path)]) == 2
    assert "Cannot verify" in capsys.readouterr().err


def test_nothing_to_check():
    with pytest.raises(ValueError):
        issues([], REFERENCE)


def test_byte_order_mark_and_deep_nesting(tmp_path, capsys):
    path = tmp_path / "claims.json"
    path.write_text((ROOT / "examples/memo.json").read_text(), encoding="utf-8-sig")
    assert main(["check", str(path)]) == 0
    path.write_text("[" * 200000)
    assert main(["check", str(path)]) == 2


@pytest.mark.parametrize(
    "name,code,rows", [("memo", 0, []), ("misleading", 1, [1, 3, 4, 5, 5]), ("absent", 2, None)]
)
def test_examples(name, code, rows, capsys):
    assert main(["check", str(ROOT / "examples" / (name + ".json"))]) == code
    if rows is not None:
        assert [f["row"] for f in json.loads(capsys.readouterr().out)["findings"]] == rows


def test_a_command_is_required():
    with pytest.raises(SystemExit):
        main([])


def test_missing_pages(tmp_path):
    assert main(["replay", "--raw", str(tmp_path)]) == 2


@pytest.mark.parametrize(
    "command,filename",
    [("replay", "replay.md"), ("challenge", "challenge.json"), ("benchmark", "benchmark.json")],
)
def test_committed_results(command, filename, capsys):
    assert main([command]) == 0
    assert capsys.readouterr().out == (ROOT / "results" / filename).read_text()


def test_experiment_counts():
    result = experiment.challenge(DATA)
    assert experiment.passed(result)
    assert result["counts"] == {
        "planted_errors": 18,
        "found": 18,
        "found_by_lookup": 0,
        "found_by_careful_lookup": 6,
        "review_errors": 24,
        "review_errors_found": 24,
        "correct_claims": 30,
        "correct_claims_flagged": 0,
        "restated_claims": 24,
        "restated_claims_flagged": 0,
    }


def test_the_lookups_can_say_no():
    invented = {**CONTROLS[0], "value": 3003173}
    assert experiment.lookup(CONTROLS[0], REFERENCE, careful=True)
    assert experiment.lookup({**invented, "value": 3003174}, REFERENCE) is False
    elsewhere = {**CONTROLS[0], "source": "march"}
    assert experiment.lookup(elsewhere, REFERENCE)
    assert not experiment.lookup(elsewhere, REFERENCE, careful=True)
    assert experiment.lookup(CONTROLS[16], REFERENCE)
    assert not experiment.lookup({**CONTROLS[16], "value": "mars"}, REFERENCE)


@pytest.mark.parametrize(
    "count",
    [
        "found",
        "found_by_lookup",
        "review_errors_found",
        "correct_claims_flagged",
        "restated_claims_flagged",
    ],
)
def test_every_count_can_fail_the_experiment(count):
    result = experiment.challenge(DATA)
    assert experiment.passed(result)
    result["counts"][count] += 1 if result["counts"][count] == 0 else -1
    assert not experiment.passed(result)


@pytest.mark.parametrize("silent", [True, False])
def test_a_broken_checker_fails_the_experiment(silent, monkeypatch, capsys):
    finding = [{"row": 1, "code": "value", "detail": ""}]
    monkeypatch.setattr(experiment, "issues", lambda *_: [] if silent else finding)
    assert main(["challenge"]) == 1
    counts = json.loads(capsys.readouterr().out)["counts"]
    assert (counts["found"] == 0) is silent
    assert (counts["correct_claims_flagged"] == 30) is not silent


@pytest.mark.parametrize("cases", [(), (("Nothing changes", 1, {}, "value"),)])
def test_an_empty_or_idle_suite_fails(cases, monkeypatch):
    monkeypatch.setattr(experiment, "CASES", cases)
    with pytest.raises(ValueError):
        experiment.challenge(DATA)
