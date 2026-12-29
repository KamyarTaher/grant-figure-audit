"""Print what the saved figures support. Every number is computed from the evidence."""

from fractions import Fraction
from itertools import combinations

from .contract import YEARS, answers, series, usd

NAMES = {
    "animal_welfare": "Animal Welfare",
    "global_development": "Global Health and Development",
    "ea_community": "EA Infrastructure",
    "far_future": "Long-Term Future",
}


def money(cents):
    return usd(Fraction(cents, 100))


def coverage(data):
    """Compare the public list with the annual totals, by fund and year."""
    listed, total = series(data).values()
    cells = [(fund, year) for fund in NAMES for year in YEARS]
    pairs = [((a, year), (b, year)) for year in YEARS for a, b in combinations(NAMES, 2)]
    steps = [((fund, year), (fund, year + 1)) for fund in NAMES for year in YEARS[:-1]]

    def reversals(comparisons):
        def order(figures, a, b):
            change = figures[b][1] - figures[a][1]
            return (change > 0) - (change < 0)

        return [(a, b) for a, b in comparisons if order(listed, a, b) != order(total, a, b)]

    return {
        "listed": [sum(listed[cell][i] for cell in cells) for i in (0, 1)],
        "total": [sum(total[cell][i] for cell in cells) for i in (0, 1)],
        "cells": len(cells),
        "equal": sum(listed[cell] == total[cell] for cell in cells),
        "lower": sum(all(x < y for x, y in zip(listed[c], total[c])) for c in cells),
        "pairs": len(pairs),
        "pair_reversals": reversals(pairs),
        "steps": len(steps),
        "step_reversals": reversals(steps),
    }


def replay(data):
    ref, c, m, f = answers(data), coverage(data), data["march"], data["flow"]
    listed, total = series(data).values()

    def lead(basis):
        key = "animal_welfare_vs_global_development", "2023"
        winner = NAMES[ref[(*key, "larger_amount", basis)].value]
        return f"{winner} leads by {usd(abs(ref[(*key, 'lead', basis)].value))}"

    def comparison(a, b):
        if a[1] == b[1]:
            label = f"{a[1]}, {NAMES[a[0]]} and {NAMES[b[0]]}"
        else:
            label = f"{NAMES[a[0]]}, {a[1]} and {b[1]}"
        amounts = [money(figures[cell][1]) for figures in (listed, total) for cell in (a, b)]
        return f"| {label} | {' | '.join(amounts)} |"

    def rates(window, accepted):
        found = (ref["ea_community", window, "acceptance", s] for s in ("all", "in_depth"))
        return " | ".join(f"{accepted}/{rate.denominator} ({rate})" for rate in found)

    reversals = c["pair_reversals"] + c["step_reversals"]
    table = "\n".join(comparison(a, b) for a, b in reversals)
    last = max(row["quarter"] for row in data["rows"])
    start, end = m["period"].split("/")
    category_sum = sum(line["cents"] for line in m["categories"])
    category_count = sum(line["count"] for line in m["categories"])
    waiting = " and ".join(money(cents) for cents in m["approved_unpaid_cents"].values())
    return f"""\
# What EA Funds' public figures support

Pages saved on 29 December 2026. [Addresses and checksums](../grant_audit/sources.json)

## The public grants list is incomplete

| Source, 2017 to 2026 | Grants | Amount |
| --- | ---: | ---: |
| Public grants list | {c["listed"][0]:,} | {money(c["listed"][1])} |
| Annual totals in the fund pages' data | {c["total"][0]:,} | {money(c["total"][1])} |

* The two agree on count and amount in {c["equal"]} of {c["cells"]} fund-years. In the other \
{c["lower"]}, the list is lower on both.
* Which of two funds granted more in a year changes in {len(c["pair_reversals"])} of \
{c["pairs"]} comparisons. For Animal Welfare and Global Health in 2023, {lead("listed")} on \
the list and {lead("total")} on the totals.
* Whether a fund's grants rose or fell from one year to the next changes in \
{len(c["step_reversals"])} of {c["steps"]} comparisons.
* The list stops at {last}, and 2026 was still open when the pages were saved.

| Comparison that changes | List, first | List, second | Totals, first | Totals, second |
| --- | ---: | ---: | ---: | ---: |
{table}

## EA Infrastructure Fund report, {start} to {end}

| Measure | Count | Amount |
| --- | ---: | ---: |
| Recommended | | {money(m["recommended_cents"])} |
| Accepted applications | {m["accepted"]} | |
| Paid out | {m["paid_count"]} | {money(m["paid_cents"])} |
| Sum of the six category lines | {category_count} | {money(category_sum)} |
| Total printed under those lines | | {money(m["printed_total_cents"])} |

* Recommendations exceed payouts by {money(m["recommended_cents"] - m["paid_cents"])}. The \
report marks two highlighted grants, {waiting}, as approved and not yet paid.
* The six lines fall {money(m["printed_total_cents"] - category_sum)} short of the total \
printed under them. The appendix defines a seventh type, \
{", ".join(m["types_without_a_line"])}, that has no line. The six counts already add up to the \
{category_count} grants paid out, so the missing line may not be the cause.

## Acceptance rates

| Source | All applications | Reviewed in depth |
| --- | ---: | ---: |
| March 2024 report | {rates(m["period"], m["accepted"])} |
| Last 1,000 applications | {rates("last_1000", f["approved"])} |

The two groups may overlap. Neither is a rate for the pilot program.
"""
