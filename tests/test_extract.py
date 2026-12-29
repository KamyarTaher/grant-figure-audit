import csv
import hashlib
import json
from decimal import Decimal

import pytest

from grant_audit import contract
from grant_audit.extract import (
    COLUMNS,
    FUNDS,
    HERE,
    NOTE,
    YEARS,
    cents,
    checked,
    extract,
    flow,
    listed,
    props,
    report,
    totals,
)


@pytest.mark.parametrize(
    "value,expected",
    [
        (0, 0),
        (101, 10100),
        (Decimal("139188.11"), 13918811),
        (Decimal("5275021.569999999"), 527502157),
        (Decimal("15999323.870000001"), 1599932387),
    ],
)
def test_cents(value, expected):
    assert cents(value) == expected


@pytest.mark.parametrize("bad", [True, 1.2, -1, Decimal("0.001"), Decimal("0.005"), "1000"])
def test_cents_refuses(bad):
    with pytest.raises(ValueError):
        cents(bad)


def test_digest(tmp_path):
    path = tmp_path / "source.html"
    path.write_bytes(b"body")
    digest = hashlib.sha256(b"body").hexdigest()
    assert checked(path, digest) == b"body"
    path.write_bytes(b"body ")
    with pytest.raises(ValueError, match="SHA-256"):
        checked(path, digest)


def test_evidence_must_match_the_saved_pages(monkeypatch, tmp_path):
    facts, rows = ((HERE / name).read_bytes() for name in ("facts.json", "grants.csv"))
    monkeypatch.setattr(contract, "extract", lambda *_: (facts, rows))
    assert contract.evidence(tmp_path) == contract.evidence()
    for changed in ((facts + b" ", rows), (facts, rows + b" ")):
        monkeypatch.setattr(contract, "extract", lambda *_, changed=changed: changed)
        with pytest.raises(ValueError, match="differs"):
            contract.evidence(tmp_path)


@pytest.mark.parametrize(
    "payload", [b"", b"<html>login</html>", b'<script id="__NEXT_DATA__">{}</script>' * 2]
)
def test_unusable_page(payload):
    with pytest.raises(ValueError):
        props(payload)


def test_sources():
    sources = json.loads((HERE / "sources.json").read_text())
    assert set(sources) == {"animal", "health", "fund", "grants", "march"}
    for meta in sources.values():
        assert meta["url"].startswith("https://funds.effectivealtruism.org/")
        assert meta["retrieved_utc"].endswith("+00:00")
        assert meta["status"] == 200
        assert len(bytes.fromhex(meta["sha256"])) == 32


def test_bundled_rows_hold_no_names():
    with (HERE / "grants.csv").open(newline="") as file:
        header, *rows = csv.reader(file)
    assert tuple(header) == COLUMNS == ("id", "fund", "quarter", "usd_cents")
    assert rows == sorted(rows)
    for grant, fund, quarter, amount in rows:
        assert grant.startswith(("rec", "grantsAddonData["))
        assert " " not in grant and fund in FUNDS.values()
        assert int(quarter[:4]) in YEARS and quarter[4:6] == " Q"
        assert int(amount) > 0


def grant(**changes):
    row = {"id": "a", "fund": "Animal Welfare Fund", "year": 2023, "round": "2023 Q1"}
    return {**row, "amount": 5, "grantee": "Someone", **changes}


def test_listed():
    rows = [grant(id="b", round="2023 Q3 - 4", amount=Decimal("7.25")), grant()]
    assert listed(rows) == [
        ("a", "animal_welfare", "2023 Q1", 500),
        ("b", "animal_welfare", "2023 Q3 - 4", 725),
    ]


@pytest.mark.parametrize(
    "rows,message",
    [
        ([grant(), grant(amount=6)], "Duplicate"),
        ([grant(fund="Another Fund")], "Unknown"),
        ([grant(year=2016, round="2016 Q1")], "Unknown"),
        ([grant(round="2022 Q4")], "disagree"),
    ],
)
def test_listed_refuses(rows, message):
    with pytest.raises(ValueError, match=message):
        listed(rows)


def mock_series():
    return [
        {
            "name": str(year),
            **{fund: year for fund in FUNDS.values()},
            **{fund + "_count": 2 for fund in FUNDS.values()},
        }
        for year in YEARS
    ]


def test_totals():
    found = totals(mock_series())
    assert len(found) == 40
    first = {"fund": "animal_welfare", "year": 2017, "count": 2, "cents": 201700}
    assert found[0] == first
    with pytest.raises(ValueError, match="years"):
        totals(mock_series()[1:])


def mock_flow():
    names = ("Applied", "Desk rejected", "In-depth evaluation", "Rejected", "Approved")
    edges = [(0, 1, 5), (0, 2, 8), (1, 3, 5), (2, 3, 7), (2, 4, 1)]
    return {
        "nodes": [{"name": name} for name in names],
        "links": [{"source": a, "target": b, "value": n} for a, b, n in edges],
    }


def test_flow():
    data = mock_flow()
    assert flow(data) == {
        "desk": 5,
        "evaluated": 8,
        "rejected_after_review": 7,
        "approved": 1,
    }
    for edge, wrong in ((1, 9), (2, 4)):
        data = mock_flow()
        data["links"][edge]["value"] = wrong
        with pytest.raises(ValueError, match="reconcile"):
            flow(data)
    data["links"].append(data["links"][0])
    with pytest.raises(ValueError, match="Duplicate"):
        flow(data)


# Invented amounts exercise the parser without republishing the article.
REPORT = "\n".join(
    [
        "from June 16th 2023 to March 31st 2024",
        "Total funding recommended:__ $1,300",
        "Total funding paid out [1]:__ $1,000",
        "Number of grants paid out:__ 6",
        "excluding desk rejections):__ 7/10",
        "including desk rejections):__ 35% (7/20)",
        *(f"  - Kind-{i}: ${10 + i} granted across 1 grants" for i in range(6)),
        "  - Total: $1,000",
        "",
        "__Rethink Priorities Worldview Investigations Team ($30):__ Example",
        "",
        NOTE + "*",
        "",
        "__Someone ($4) :__ *Subsidy for a one-course buyout of teaching",
        "",
        NOTE,
        "",
        "### Other grants",
        *(f"__Kind {i}:__ Funding for things" for i in range(7)),
        "__Kind 7:__ Research on things",
    ]
)


def mock_report(old="", new="", **changes):
    assert old in REPORT
    return {
        "body": REPORT.replace(old, new) if old else REPORT,
        "amount": 1000,
        "numberOfGrantees": 6,
        **changes,
    }


def test_report():
    found = report(mock_report())
    assert found["categories"][5] == {"label": "Kind-5", "cents": 1500, "count": 1}
    del found["categories"]
    assert found == {
        "period": "2023-06-16/2024-03-31",
        "recommended_cents": 130000,
        "paid_cents": 100000,
        "paid_count": 6,
        "accepted": 7,
        "evaluated": 10,
        "applications": 20,
        "printed_total_cents": 100000,
        "types_without_a_line": ["Kind 6", "Kind 7"],
        "approved_unpaid_cents": {"rethink_worldview": 3000, "teaching_buyout": 400},
    }


@pytest.mark.parametrize(
    "changes,message",
    [
        ({"old": "June 16th", "new": "June 17th"}, "period"),
        ({"amount": 1001}, "conflicts"),
        ({"numberOfGrantees": 5}, "conflicts"),
        ({"old": "Kind-5", "new": "Kind-4"}, "six distinct"),
        ({"old": "  - Kind-5", "new": "Kind-5"}, "six distinct"),
        ({"old": "(7/20)", "new": "(8/20)"}, "acceptance"),
        ({"old": "has not yet", "new": "has"}, "number of unpaid"),
        ({"old": NOTE + "*\n\n__Someone", "new": "__Someone"}, "number of unpaid"),
        ({"old": ":__ Example\n\n", "new": ":__ Example\n\nMore.\n\n"}, "another grant"),
        ({"old": "Total funding recommended", "new": "Total"}, "Missing or ambiguous"),
        ({"old": "  - Total: $1,000", "new": ""}, "Missing or ambiguous"),
    ],
)
def test_report_refuses(changes, message):
    with pytest.raises(ValueError, match=message):
        report(mock_report(**changes))


def saved_pages(folder, **changes):
    series = {"payoutChartData": mock_series()}
    pages = {
        "animal": series,
        "health": series,
        "fund": {**series, "applicationFlowData": mock_flow()},
        "march": {"payoutReport": {"fields": mock_report()}},
        "grants": {"grantsList": [grant()]},
        **changes,
    }
    sources = {}
    for name, content in pages.items():
        page = json.dumps({"props": {"pageProps": content}})
        body = f'<script id="__NEXT_DATA__" type="application/json">{page}</script>'.encode()
        (folder / (name + ".html")).write_bytes(body)
        sources[name] = {"sha256": hashlib.sha256(body).hexdigest()}
    return sources


def test_saved_pages_become_the_two_files(tmp_path):
    facts, rows = extract(tmp_path, saved_pages(tmp_path))
    assert rows == b"id,fund,quarter,usd_cents\na,animal_welfare,2023 Q1,500\n"
    facts = json.loads(facts)
    assert set(facts) == {"totals", "march", "flow"}
    assert facts["flow"]["approved"] == 1 and facts["march"]["paid_cents"] == 100000


@pytest.mark.parametrize("name", ["animal", "health"])
def test_fund_pages_must_agree(name, tmp_path):
    other = mock_series()
    other[0]["animal_welfare"] += 1
    with pytest.raises(ValueError, match="disagree"):
        extract(tmp_path, saved_pages(tmp_path, **{name: {"payoutChartData": other}}))
