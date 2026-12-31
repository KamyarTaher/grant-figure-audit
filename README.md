# Grant figure audit

On 29 December 2026, EA Funds' public list contained 1,694 grants. The annual totals in the data behind its fund pages counted 2,020. Add up the list for 2023 and Global Health and Development leads Animal Welfare by **$351,826.89**. Use the totals and Animal Welfare leads by **$111,313.11**. A memo that treats the list as a complete account would reverse the ranking. The figures alone cannot explain the gap.

This Python prototype checks such figures before they go into a memo. You state each figure with its fund, period, basis, page and unit. The checker compares it with a saved copy of the evidence and reports what the evidence supports. It cannot read prose, and it does not judge where money does the most good.

[Findings](results/replay.md) · [Test results](results/challenge.json) · [Corpus check](results/benchmark.json) · [Sources](grant_audit/sources.json)

**How often does that comparison change?** The ranking reverses in two
of 60 annual fund pairs in the [saved data](results/replay.md). Confidential
grants and reporting dates are possible explanations. The check flags a difference
in coverage. A reviewer still decides which source the memo needs.

**How to count the tests.** The [328 development cases](results/benchmark.json)
reuse these figures. They comprise 220 controls, 60 reversals and 48
substitutions of a listed figure for an annual total. The smaller challenge
below overlaps them. Do not add the two counts. The [proposed test on new
publishers](PILOT.md) has no results yet.

## Try it

Python 3.9 or later. It runs offline and has no dependencies.

```sh
python3 -m grant_audit check examples/memo.json
python3 -m grant_audit replay
python3 -m grant_audit challenge
python3 -m grant_audit benchmark
```

The first memo passes. Run the misleading memo separately
because its expected exit status is 1. It returns findings on four of five rows.

```sh
python3 -m grant_audit check examples/misleading.json
```

Its first row uses the ranking from the public list.

```json
{"subject": "animal_welfare_vs_global_development", "period": "2023", "metric": "larger_amount",
 "basis": "listed", "source": "grants", "unit": "fund", "value": "global_development"}
```

The public list does say this, so the checker does not call it false. It answers `The public list is incomplete. On the annual totals the answer is animal_welfare`.

The third row reports $1,697,882 as paid out. The March 2024 report gives that amount as recommended, and the checker answers `Expected $1,386,854.00, got 1697882 USD`.

## What it can check

| Label | Accepted values |
| --- | --- |
| subject | `animal_welfare`, `global_development`, `ea_community` (EA Infrastructure), `far_future` (Long-Term Future), or two of them joined by `_vs_` |
| period | A year from 2017 to 2025, `2026-01-01/2026-12-29`, the report's `2023-06-16/2024-03-31`, or `last_1000` for the latest 1,000 applications |
| metric | `amount`, `count`, `larger_amount`, `lead` (first fund minus second), `gap`, `acceptance` |
| basis | `listed` for the public list and `total` for the annual totals. The report has its own, such as `recommended`, `paid` and `category_sum`. |
| source | `grants` for the public list, `fund`, `animal` or `health` for the fund pages, `march` for the report, or the address of the page |
| unit | `USD`, `USD_thousand`, `USD_million`, `USD_cents`, `grants`, `percent`, `basis_points`, `fund` |

[controls.json](grant_audit/controls.json) has 30 worked examples. An acceptance rate also needs its `denominator`.

A rounded figure passes if the rounding is correct at the precision written. The exact rate of 28.32 percent can be given as 28.3 but not as 28.30. Cents and counts must be exact.

| Finding | Meaning |
| --- | --- |
| `value`, `unit`, `source`, `denominator` | The evidence contradicts this part of the claim. |
| `partial_list` | The public list says so, but the annual totals reverse the comparison. |
| `mixed_basis` | Figures that a reader would compare have no basis in common. |
| `unsupported` | The saved pages do not answer the question, so a person has to look. |
| `shape`, `fields` | The claim is malformed. |

Figures from the public list also get a note that says how many of the year's grants the list holds. Exit status 0 means no findings, 1 means findings and 2 means unusable input or evidence. Notes do not change it. A clean result covers only the claims submitted. A reviewer still has to check that they were copied correctly from the memo and that nothing important was left out.

## Evidence

Five EA Funds pages were saved on 29 December 2026. [sources.json](grant_audit/sources.json) records their addresses, retrieval times and checksums.

- **Public list.** The [grants database](https://funds.effectivealtruism.org/grants) says it "lists grants we have recommended in the past". [grants.csv](grant_audit/grants.csv) keeps the ID, fund, quarter and amount of each grant and leaves out names and descriptions.
- **Annual totals.** The [Animal Welfare](https://funds.effectivealtruism.org/funds/animal-welfare), [Global Health](https://funds.effectivealtruism.org/funds/global-development) and [EA Infrastructure](https://funds.effectivealtruism.org/funds/ea-community) pages load the same series in a field named `payoutChartData`. The saved pages show no chart or table of it.
- **Report.** The [March 2024 report](https://funds.effectivealtruism.org/payouts/march-2024-ea-infrastructure-fund-grant-recommendations) gives the amounts recommended and paid out. It says the database covers "all of the non-confidential grants", which may explain why the list is shorter.
- **Applications.** The EA Infrastructure page also holds the outcome of the last 1,000 applications.

The pages are not republished here. With the same saved files, `python3 -m grant_audit replay --raw FOLDER` checks the five checksums and rebuilds the evidence byte for byte. Live pages change, so a new download will not match.

## What the tests show

| Claims with a known verdict | Flagged |
| --- | ---: |
| 18 planted errors | 18 |
| 24 errors from later reviews, such as rankings from the partial list, mixed series and cut-off decimals | 24 |
| 30 correct claims | 0 |
| 24 correct claims in other units, roundings or citations | 0 |

The 18 planted errors reuse real figures. They were chosen so that a lookup of the value alone misses all of them. A lookup that also matches the fund and the page finds 6.

An earlier, unpublished version flagged all 24 restated claims and accepted 8 of the 24 later errors, the ranking above among them. Those claims guided the repair, so this table shows consistency. It says nothing about new memos, about how often real memos contain such errors, or about whether the tool helps a reader.

To run the tests, install pytest and use `python3 -m pytest -W error`. The workflow repeats them on Python 3.9 to 3.15 and compares every result file byte for byte.

## A reproducible check across the public figures

`python3 -m grant_audit benchmark --cases` prints all 328 claims with their expected and actual findings. The [generator](grant_audit/benchmark.py) computes the expected values from the bundled rows and annual figures without calling the checker's aggregation or comparison functions. It tests each claim separately. The final period ends on 29 December 2026.

* The 220 controls cover the counts and amounts on both bases for each of 40 fund-years, plus the 60 pairwise rankings from annual amounts.
* The 108 errors reverse each of those rankings and substitute a listed count or amount for an annual figure wherever the two differ. Only the expected finding earns credit. A missed error, a different warning or a false alarm makes the command exit with status 1.

The [saved result](results/benchmark.json) shows no mismatches. These cases share the same evidence as the earlier tests and some overlap. They cannot establish accuracy on another publisher's data or a benefit for donors.

The [proposed pilot](PILOT.md) would test new publishers. To report a counterexample, open an issue or pull request with the smallest claim you can reproduce, a public source and the result you expected. Please omit personal details and private documents.

## Authorship and license

AI models wrote this prototype. OpenAI Codex wrote the first version, and Anthropic's Claude reviewed and corrected it. No independent person has reviewed it. The code is under the [MIT License](LICENSE). The figures come from EA Funds, which has not reviewed or endorsed this work.
