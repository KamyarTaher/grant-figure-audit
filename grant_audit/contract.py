"""A closed set of questions. Each answer has its sources, kind and exact value."""

from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from itertools import combinations, permutations

from .extract import HERE, YEARS, checked, extract

HASHES = {
    "sources.json": "ef64f79758c8ca1de2bb36003533ea21cad3c0a4b81b47369a4ae26a7d6c3d60",
    "facts.json": "7ce4cfef970219891be9d3d248d18c98c1296403b64693b212da280661653b82",
    "grants.csv": "ce8126bc0823021f16ccf411e34a1d47046e1ce9c365c40954be6104bb77e2eb",
}
KEY = ("subject", "period", "metric", "basis")
FIELDS = {*KEY, "unit", "value", "source"}
# Units a claim may use, as multiples of a dollar, of one grant or of the whole.
UNITS = {
    "money": {
        "USD_cents": Fraction(1, 100),
        "USD": Fraction(1),
        "USD_thousand": Fraction(1000),
        "USD_million": Fraction(10**6),
    },
    "count": {"grants": Fraction(1)},
    "rate": {"percent": Fraction(1, 100), "basis_points": Fraction(1, 10000)},
    "fund": {"fund": None},
}
WHOLE = {"USD_cents", "grants"}
# The pages were saved on 29 December 2026, so that year was still open.
OPEN_YEAR = "2026-01-01/2026-12-29"
SERIES = {"listed": ("grants",), "total": ("fund", "animal", "health")}
# Bases of the figures that a reader may set side by side.
SHOWN = {
    "amount": {"listed", "total"},
    "count": {"listed", "total"},
    "acceptance": {"all", "in_depth"},
}


def usd(amount):
    number = Decimal(amount.numerator) / amount.denominator
    return f"{'-' if number < 0 else ''}${abs(number):,.2f}"


@dataclass(frozen=True)
class Answer:
    sources: tuple
    kind: str
    value: object
    denominator: int | None = None

    def __str__(self):
        if self.kind == "money":
            return usd(self.value)
        if self.kind == "rate":
            return f"{Decimal(self.value.numerator * 100) / self.value.denominator:.2f} percent"
        return str(self.value)


def evidence(raw=None):
    files = {name: checked(HERE / name, digest) for name, digest in HASHES.items()}
    sources = json.loads(files["sources.json"])
    if raw is not None and extract(raw, sources) != (files["facts.json"], files["grants.csv"]):
        raise ValueError("Extracted evidence differs from the bundled facts")
    rows = csv.DictReader(io.StringIO(files["grants.csv"].decode()))
    return {"sources": sources, "rows": list(rows), **json.loads(files["facts.json"])}


def series(data):
    """Grant counts and cents per fund and year, on both bases."""
    out = {basis: defaultdict(lambda: [0, 0]) for basis in SERIES}
    if len({row["id"] for row in data["rows"]}) != len(data["rows"]):
        raise ValueError("Duplicate grant ID")
    for row in data["rows"]:
        cell = out["listed"][row["fund"], int(row["quarter"][:4])]
        cell[0] += 1
        cell[1] += int(row["usd_cents"])
    for entry in data["totals"]:
        out["total"][entry["fund"], entry["year"]] = [entry["count"], entry["cents"]]
    return out


def period(year):
    return OPEN_YEAR if year == YEARS[-1] else str(year)


def answers(data):
    out = {}
    pages = {name: meta["url"].split("?")[0] for name, meta in data["sources"].items()}

    def add(subject, when, metric, basis, names, kind, value, denominator=None):
        key = subject, when, metric, basis
        if key in out:
            raise ValueError("Ambiguous question")
        out[key] = Answer((*names, *(pages[n] for n in names)), kind, value, denominator)

    def money(cents):
        return Fraction(cents, 100)

    funds = sorted({entry["fund"] for entry in data["totals"]})
    for basis, cells in series(data).items():
        names = SERIES[basis]
        for year in YEARS:
            when = period(year)
            for fund in funds:
                count, amount = cells[fund, year]
                add(fund, when, "amount", basis, names, "money", money(amount))
                add(fund, when, "count", basis, names, "count", count)
            for a, b in permutations(funds, 2):
                lead = cells[a, year][1] - cells[b, year][1]
                leader = "tie" if lead == 0 else a if lead > 0 else b
                add(f"{a}_vs_{b}", when, "larger_amount", basis, names, "fund", leader)
                add(f"{a}_vs_{b}", when, "lead", basis, names, "money", money(lead))

    m = data["march"]
    when, page = m["period"], ("march",)
    lines = sum(c["cents"] for c in m["categories"])
    for metric, basis, kind, value in (
        ("amount", "recommended", "money", money(m["recommended_cents"])),
        ("amount", "paid", "money", money(m["paid_cents"])),
        ("amount", "category_sum", "money", money(lines)),
        ("amount", "category_printed_total", "money", money(m["printed_total_cents"])),
        ("count", "accepted", "count", m["accepted"]),
        ("count", "paid", "count", m["paid_count"]),
        ("count", "category_sum", "count", sum(c["count"] for c in m["categories"])),
        (
            "gap",
            "recommended_minus_paid",
            "money",
            money(m["recommended_cents"] - m["paid_cents"]),
        ),
        ("gap", "paid_minus_category_sum", "money", money(m["paid_cents"] - lines)),
    ):
        add("ea_community", when, metric, basis, page, kind, value)
    for grant, amount in m["approved_unpaid_cents"].items():
        add(grant, when, "amount", "approved", page, "money", money(amount))
        add(grant, when, "amount", "paid", page, "money", money(0))

    f = data["flow"]
    for window, names, accepted, everyone, reviewed in (
        (when, page, m["accepted"], m["applications"], m["evaluated"]),
        ("last_1000", ("fund",), f["approved"], f["evaluated"] + f["desk"], f["evaluated"]),
    ):
        for basis, base in (("all", everyone), ("in_depth", reviewed)):
            rate = Fraction(accepted, base)
            add("ea_community", window, "acceptance", basis, names, "rate", rate, base)
    return out


def unique_object(pairs):
    obj = {}
    for name, value in pairs:
        if name in obj:
            raise ValueError(f"Duplicate JSON field: {name}")
        obj[name] = value
    return obj


def refuse(constant):
    raise ValueError(f"{constant} is not JSON")


def read_json(text):
    """Keep decimals as written, so that 28.30 claims two decimals and 28.3 only one."""
    return json.loads(
        text, object_pairs_hook=unique_object, parse_float=Decimal, parse_constant=refuse
    )


def read_claims(text):
    claims = read_json(text)
    if type(claims) is not list or not claims:
        raise ValueError("Expected a nonempty JSON array of claims")
    return claims


def fits(number, exact, unit, scale):
    """Exact for cents and counts. Otherwise a correct rounding at the precision written."""
    number = Decimal(number)
    exponent = number.as_tuple().exponent
    if type(exponent) is not int or abs(exponent) > 20 or number.adjusted() > 20:
        return False
    slack = 0 if unit in WHOLE else Fraction(10) ** exponent * scale / 2
    return abs(Fraction(number) * scale - exact) <= slack


def compare(claim, answer):
    """Yield (code, message) for each part of a claim that contradicts its answer."""
    source = claim["source"].split("?")[0].split("#")[0].rstrip("/")
    if source not in answer.sources:
        yield "source", f"Expected one of {', '.join(answer.sources)}"
    if answer.denominator is not None:
        base = claim["denominator"]
        if type(base) not in (int, Decimal) or base != answer.denominator:
            yield "denominator", f"Expected {answer.denominator}, got {base}"
    units, unit, value = UNITS[answer.kind], claim["unit"], claim["value"]
    if unit not in units:
        yield "unit", f"Expected one of {', '.join(units)}"
    elif answer.kind == "fund":
        if value != answer.value:
            yield "value", f"Expected {answer}, got {value}"
    elif type(value) not in (int, Decimal):
        yield "value", f"Expected a number, got {value!r}"
    elif not fits(value, answer.value, unit, units[unit]):
        other = [u for u in units if fits(value, answer.value, u, units[u])]
        if other:
            yield "unit", f"{value} is right in {other[0]}, not in {unit}"
        else:
            yield "value", f"Expected {answer}, got {value} {unit}"


def closest(key, reference):
    """Name the label to change when all the others match."""
    for i, name in enumerate(KEY):
        options = {k[i] for k in reference if k[:i] + k[i + 1 :] == key[:i] + key[i + 1 :]}
        if options:
            return f". With the other labels, {name} can be {', '.join(sorted(options))}"
    return ""


def order(x, y):
    return (x > y) - (x < y)


def side_by_side(cells, reference):
    """Compare one fund over time, two funds in one period, or a count with an amount."""
    figures = {k: v for k, v in cells.items() if k[2] in SHOWN and v.keys() <= SHOWN[k[2]]}
    for a, b in combinations(figures, 2):
        if sum(x == y for x, y in zip(a, b)) != 2:
            continue
        row = max(*figures[a].values(), *figures[b].values())
        names = " and ".join(f"the {metric} of {who} in {when}" for who, when, metric in (a, b))
        common = figures[a].keys() & figures[b].keys()
        if not common:
            yield row, "mixed_basis", f"No common basis for {names}"
        elif common == {"listed"} and a[2] == b[2]:
            listed, total = (
                order(*(reference[(*cell, basis)].value for cell in (a, b))) for basis in SERIES
            )
            if listed != total:
                yield row, "partial_list", f"The annual totals reverse the order of {names}"


def rankings(cells, reference):
    """Check a ranking against the amounts beside it, and a listed one against the totals."""
    for (subject, when, metric), shown in cells.items():
        if metric not in ("larger_amount", "lead"):
            continue
        listed, total = (reference[subject, when, "larger_amount", b].value for b in SERIES)
        if shown.keys() == {"listed"} and listed != total:
            text = f"The public list is incomplete. On the annual totals the answer is {total}"
            yield shown["listed"], "partial_list", text
        for basis, row in shown.items():
            for fund in subject.split("_vs_"):
                if basis not in cells.get((fund, when, "amount"), {basis}):
                    text = f"The {fund} amount shown with this ranking is on another basis"
                    yield row, "mixed_basis", text


def context(rows, reference):
    """Yield (row, code, message) for figures that mislead because of what they stand beside."""
    cells = defaultdict(dict)
    for row, (subject, when, metric, basis) in rows:
        cells[subject, when, metric].setdefault(basis, row)
    yield from side_by_side(cells, reference)
    yield from rankings(cells, reference)


def issues(claims, reference):
    """Return indexed findings. A claim passes only if it has none."""
    if type(claims) is not list or not claims:
        raise ValueError("No claims to check")
    found, known = [], []
    for row, claim in enumerate(claims, 1):
        if type(claim) is not dict or any(
            type(claim.get(k)) is not str for k in (*KEY, "unit", "source")
        ):
            found.append((row, "shape", "Expected a claim with text labels"))
            continue
        fields = FIELDS | ({"denominator"} if claim["metric"] == "acceptance" else set())
        if set(claim) != fields:
            found.append((row, "fields", "Expected " + ", ".join(sorted(fields))))
            continue
        key = tuple(claim[k] for k in KEY)
        if key not in reference:
            text = "The saved pages do not answer " + " / ".join(key) + closest(key, reference)
            found.append((row, "unsupported", text))
            continue
        known.append((row, key))
        found += [(row, code, text) for code, text in compare(claim, reference[key])]
    first = {}
    for row, code, text in context(known, reference):
        first.setdefault((row, code), text)
    found += [(row, code, text) for (row, code), text in first.items()]
    return [{"row": r, "code": c, "detail": t} for r, c, t in sorted(found, key=lambda f: f[0])]


def notes(claims, reference):
    """Say how much of the annual total a listed figure covers."""
    out = []
    for row, claim in enumerate(claims, 1):
        key = tuple(claim.get(k) for k in KEY) if type(claim) is dict else ()
        if key[2:] in (("amount", "listed"), ("count", "listed")) and key in reference:
            listed, total = (reference[(*key[:2], "count", basis)].value for basis in SERIES)
            if listed < total:
                text = f"The list has {listed} of the {total} grants in the annual total"
                out.append({"row": row, "detail": text})
    return out
