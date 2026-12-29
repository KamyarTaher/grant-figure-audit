import json

import pytest

from grant_audit import benchmark
from grant_audit.__main__ import main
from grant_audit.contract import evidence


def test_full_corpus(capsys):
    assert main(["benchmark", "--cases"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["counts"] == {
        "annual": 80,
        "listed": 80,
        "ranking": 60,
        "list_as_total": 48,
        "reversed": 60,
    }
    assert not report["failures"]
    cases = report["cases"]
    assert len({json.dumps(row["claim"], sort_keys=True) for row in cases}) == 328
    assert sum(bool(row["expected"]) for row in cases) == 108
    assert all(row["actual"] == row["expected"] for row in cases)
    assert "2026" not in {row["claim"]["period"] for row in cases}


def test_known_2023_example():
    example = {
        "subject": "animal_welfare",
        "metric": "amount",
        "unit": "USD_cents",
        "period": "2023",
    }
    pairs = {
        group: (claim["value"], expected)
        for group, expected, claim in benchmark.cases(evidence())
        if example.items() <= claim.items()
    }
    assert pairs == {
        "listed": (300317311, None),
        "annual": (346631311, None),
        "list_as_total": (300317311, "value"),
    }


@pytest.mark.parametrize(
    "error,wrong", [([], 108), ([{"code": "value"}], 220), ([{"code": "unsupported"}], 328)]
)
def test_no_credit_for_missing_or_irrelevant_findings(monkeypatch, capsys, error, wrong):
    monkeypatch.setattr(benchmark, "issues", lambda *_: error)
    assert main(["benchmark"]) == 1
    assert len(json.loads(capsys.readouterr().out)["failures"]) == wrong


@pytest.mark.parametrize("error", ["empty", "missing", "duplicate", "orphan", "tie"])
def test_incomplete_evidence(error):
    data = evidence()
    if error == "empty":
        data["rows"].clear()
    elif error == "missing":
        data["totals"].pop()
    elif error == "duplicate":
        data["totals"].append(data["totals"][0])
    elif error == "orphan":
        data["rows"][0]["fund"] = "unknown"
    else:
        data["totals"][0]["cents"] = data["totals"][1]["cents"]
    with pytest.raises(ValueError):
        list(benchmark.cases(data))


def test_missing_family(monkeypatch):
    monkeypatch.setattr(benchmark, "cases", lambda data: ())
    with pytest.raises(ValueError, match="Incomplete"):
        benchmark.benchmark(evidence())
