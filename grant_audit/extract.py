"""Recover the figures used here from five saved HTML pages."""

import csv
import hashlib
import io
import json
import re
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).parent
FUNDS = {
    "Animal Welfare Fund": "animal_welfare",
    "Global Health and Development Fund": "global_development",
    "EA Infrastructure Fund": "ea_community",
    "Effective Altruism Infrastructure Fund": "ea_community",
    "Long-Term Future Fund": "far_future",
}
YEARS = tuple(range(2017, 2027))
PERIOD = "2023-06-16/2024-03-31"
COLUMNS = ("id", "fund", "quarter", "usd_cents")
NOTE = "*Note: This grant, while approved, has not yet been paid out, pending due diligence."
UNPAID = {
    "rethink_worldview": r"^__Rethink Priorities Worldview Investigations Team \(\$([\d,]+)\):__",
    "teaching_buyout": r"\(\$([\d,]+)\) :__ \*Subsidy for a one-course buyout",
}


def checked(path, digest):
    body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch in {path.name}")
    return body


def props(body):
    blocks = re.findall(rb'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', body, re.DOTALL)
    if len(blocks) != 1:
        raise ValueError("Expected one Next.js data block")
    return json.loads(blocks[0], parse_float=Decimal)["props"]["pageProps"]


def cents(amount):
    """Dollars to cents. Some annual totals carry noise, such as 5275021.569999999."""
    if type(amount) not in (int, Decimal) or amount < 0:
        raise ValueError("Expected a nonnegative dollar amount")
    scaled = amount * 100
    whole = round(scaled)
    if abs(scaled - whole) > Decimal("0.0001"):
        raise ValueError("Fractional cent")
    return int(whole)


def dollars(text):
    return cents(int(text.replace(",", "")))


def match(pattern, body):
    hits = list(re.finditer(pattern, body, re.MULTILINE))
    if len(hits) != 1:
        raise ValueError(f"Missing or ambiguous report field: {pattern}")
    return hits[0]


def listed(grants):
    """One row per public grant. Names and descriptions are left out."""
    if len({g["id"] for g in grants}) != len(grants):
        raise ValueError("Duplicate grant ID")
    rows = []
    for g in grants:
        if g["fund"] not in FUNDS or g["year"] not in YEARS:
            raise ValueError("Unknown fund or year")
        if not g["round"].startswith(f"{g['year']} Q"):
            raise ValueError("Quarter and year disagree")
        rows.append((g["id"], FUNDS[g["fund"]], g["round"], cents(g["amount"])))
    return sorted(rows)


def totals(series):
    if [entry["name"] for entry in series] != [str(year) for year in YEARS]:
        raise ValueError("Unexpected years in the annual totals")
    return [
        {
            "fund": fund,
            "year": year,
            "count": entry[fund + "_count"],
            "cents": cents(entry[fund]),
        }
        for year, entry in zip(YEARS, series)
        for fund in sorted(set(FUNDS.values()))
    ]


def unpaid(text):
    """The highlighted grants that the report calls approved and not yet paid."""
    if text.count(NOTE) != len(UNPAID):
        raise ValueError("Unexpected number of unpaid grants")
    found = {}
    for name, pattern in UNPAID.items():
        hit = match(pattern, text)
        if not text[hit.end() :].split("\n\n", 2)[1].startswith(NOTE):
            raise ValueError("The unpaid note belongs to another grant")
        found[name] = dollars(hit[1])
    return found


def report(fields):
    text = fields["body"]
    if "from June 16th 2023 to March 31st 2024" not in text:
        raise ValueError("Unexpected reporting period")
    paid = match(r"Total funding paid out \[1\]:__ \$([\d,]+)", text)[1]
    count = int(match(r"Number of grants paid out:__ (\d+)", text)[1])
    if (dollars(paid), count) != (cents(fields["amount"]), fields["numberOfGrantees"]):
        raise ValueError("Payout headline conflicts with report metadata")
    lines = re.findall(
        r"^  - (.+?): \$([\d,]+) granted across (\d+) grants$", text, re.MULTILINE
    )
    if len(lines) != 6 or len({label for label, _, _ in lines}) != len(lines):
        raise ValueError("Expected six distinct categories")
    defined = re.findall(
        r"^__(.+?):__ (?:Funding|Research) ",
        text.split("### Other grants", 1)[-1],
        re.MULTILINE,
    )
    printed = {label.lower().replace("-", " ") for label, _, _ in lines}
    excluded = match(r"excluding desk rejections\):__ (\d+)/(\d+)", text)
    included = match(r"including desk rejections\):__ [\d.]+% \((\d+)/(\d+)\)", text)
    if excluded[1] != included[1]:
        raise ValueError("Inconsistent acceptance counts")
    return {
        "period": PERIOD,
        "recommended_cents": dollars(
            match(r"Total funding recommended:__ \$([\d,]+)", text)[1]
        ),
        "paid_cents": dollars(paid),
        "paid_count": count,
        "accepted": int(included[1]),
        "evaluated": int(excluded[2]),
        "applications": int(included[2]),
        "categories": [
            {"label": label, "cents": dollars(amount), "count": int(n)}
            for label, amount, n in lines
        ],
        "printed_total_cents": dollars(match(r"^  - Total: \$([\d,]+)$", text)[1]),
        "types_without_a_line": [t for t in defined if t.lower() not in printed],
        "approved_unpaid_cents": unpaid(text),
    }


def flow(data):
    names = [node["name"] for node in data["nodes"]]
    links = {(names[e["source"]], names[e["target"]]): e["value"] for e in data["links"]}
    if len(links) != len(data["links"]):
        raise ValueError("Duplicate flow edge")
    desk = links["Applied", "Desk rejected"]
    evaluated = links["Applied", "In-depth evaluation"]
    rejected = links["In-depth evaluation", "Rejected"]
    approved = links["In-depth evaluation", "Approved"]
    if desk != links["Desk rejected", "Rejected"] or evaluated != approved + rejected:
        raise ValueError("Flow counts do not reconcile")
    return {
        "desk": desk,
        "evaluated": evaluated,
        "rejected_after_review": rejected,
        "approved": approved,
    }


def extract(raw, sources):
    """Return the two bundled files, facts.json and grants.csv, as bytes."""
    pages = {
        name: props(checked(raw / (name + ".html"), meta["sha256"]))
        for name, meta in sources.items()
    }
    series = pages["fund"]["payoutChartData"]
    if any(pages[name]["payoutChartData"] != series for name in ("animal", "health")):
        raise ValueError("The fund pages disagree on the annual totals")
    facts = {
        "totals": totals(series),
        "march": report(pages["march"]["payoutReport"]["fields"]),
        "flow": flow(pages["fund"]["applicationFlowData"]),
    }
    table = io.StringIO()
    csv.writer(table, lineterminator="\n").writerows(
        [COLUMNS, *listed(pages["grants"]["grantsList"])]
    )
    body = json.dumps(facts, sort_keys=True, indent=2, allow_nan=False) + "\n"
    return body.encode(), table.getvalue().encode()
