"""Deterministic regression cases derived from the two public EA Funds series."""

from itertools import combinations

from .contract import answers, issues


def cases(data):
    """Build expected verdicts directly from the rows, without the checker's answer table."""
    totals = {(r["year"], r["fund"]): r for r in data["totals"]}
    funds = sorted({fund for year, fund in totals})
    years = range(2017, 2027)
    if (
        len(funds) != 4
        or len(totals) != len(data["totals"])
        or set(totals) != {(year, fund) for year in years for fund in funds}
    ):
        raise ValueError("Expected one annual record per fund and year")
    if not data["rows"] or any(
        (int(row["quarter"][:4]), row["fund"]) not in totals for row in data["rows"]
    ):
        raise ValueError("Missing or unmatched grants")

    for year in years:
        period = str(year) if year < 2026 else "2026-01-01/2026-12-29"
        for fund in funds:
            rows = [
                int(row["usd_cents"])
                for row in data["rows"]
                if row["fund"] == fund and row["quarter"][:4] == str(year)
            ]
            annual = totals[year, fund]
            for metric, unit, listed, total in (
                ("amount", "USD_cents", sum(rows), annual["cents"]),
                ("count", "grants", len(rows), annual["count"]),
            ):
                claim = {"subject": fund, "period": period, "metric": metric, "unit": unit}
                yield "listed", None, dict(claim, source="grants", basis="listed", value=listed)
                full = dict(claim, source="fund", basis="total", value=total)
                yield "annual", None, full
                if listed != total:
                    yield "list_as_total", "value", dict(full, value=listed)

        for a, b in combinations(funds, 2):
            first, second = totals[year, a]["cents"], totals[year, b]["cents"]
            if first == second:
                raise ValueError("The frozen snapshot has no tied annual amounts")
            leader, other = (a, b) if first > second else (b, a)
            ranking = {
                "subject": f"{a}_vs_{b}",
                "period": period,
                "metric": "larger_amount",
                "source": "fund",
                "basis": "total",
                "unit": "fund",
                "value": leader,
            }
            yield "ranking", None, ranking
            yield "reversed", "value", dict(ranking, value=other)


def benchmark(data, include_cases=False):
    reference = answers(data)
    counts, details, failures = {}, [], []
    for group, expected, claim in cases(data):
        got = [f["code"] for f in issues([claim], reference)]
        counts[group] = counts.get(group, 0) + 1
        record = {
            "group": group,
            "claim": claim,
            "expected": [] if expected is None else [expected],
            "actual": got,
        }
        if got != record["expected"]:
            failures.append(record)
        if include_cases:
            details.append(record)
    if set(counts) != {"annual", "listed", "ranking", "list_as_total", "reversed"}:
        raise ValueError("Incomplete benchmark")
    result = {"counts": counts, "failures": failures}
    if include_cases:
        result["cases"] = details
    return result
