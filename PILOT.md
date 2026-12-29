# Proposed test on new publishers

The pilot would test whether checking dates, currencies and the meaning of a figure catches more misleading claims than looking up a number. The current command tests only the EA Funds snapshot.

## What would be fixed before scoring

1. Publish the protocol, exclusions and scoring code. Use the [360Giving registry](https://registry.threesixtygiving.org/) and [field definitions](https://standard.threesixtygiving.org/en/latest/technical/reference/). Work on separate development publishers. Freeze the checker, baseline and a separate SQL calculation before selecting the test publishers.
2. Record a dated registry snapshot and order eligible publishers by a published deterministic rule. Take the first 12, or six for a smaller run. Require permission to redistribute the relevant fields, stable grant IDs, dates and positive GBP awards in each year from 2020 to 2024. Exclude conflicting IDs and ambiguous amounts under fixed rules. Publish the exclusion log. If too few qualify, report the shortfall and do not claim success.
3. Publish the permitted fields needed to reproduce the sums, with attribution, licences, URLs, retrieval dates and checksums. Omit names of individuals, descriptions and contact details. Keep the original licence on each extract. Run the benchmark offline from these files.

## Paired tests

For each publisher and calendar year, compute a count of distinct awards and a sum in integer pence from the published records. These are statements about the extract. Each correct claim gets one altered counterpart. The schedule, fixed in advance, rotates through a wrong year, an omitted award, a duplicate, a currency substitution and a payment claim backed only by award data. Use currency and payment changes only on amounts. Skip unchanged mutations under a published replacement rule and log each one.

Both systems receive the same claims and underlying records. The baseline accepts a number if it occurs among that publisher's results for the same measure in any year. Count every baseline rejection of an altered claim as a detection. Give the checker credit only for the expected reason. If an award alone cannot establish payment, the right response is to flag the lack of evidence. Any warning on a correct claim counts as a false alarm. Report both systems' results by error type and publisher, including ties. Record exclusions before scoring and keep the first run visible after fixes.

## Decision

The full test has 120 altered claims and 120 controls. Require at least 108 correct detections, at least 12 more than the baseline, and at most six false alarms. Halve these counts for six publishers. Publish failures as well as successes. The thresholds are practical criteria for continuing development. The results cannot measure how often errors occur in published reports, whether people use the check, or how a funding decision changes.
