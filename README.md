# federal-election-returns-database

Builds `federal_election_returns.duckdb`, published as
[Nason/federal-election-returns](https://huggingface.co/datasets/Nason/federal-election-returns):
certified US federal general-election returns 2016-2024 (House, Senate,
President) with a verified bridge to FEC candidate IDs, committees and
campaign-finance summaries.

## Sources (all official, pinned by SHA-256 in the in-database `sources` table)

| What | Source |
| --- | --- |
| 2016-2022 House/Senate/special + 2016/2020 presidential results | FEC *Federal Elections* workbooks (`federalelections{2016,2018,2020,2022}.xlsx`) |
| 2024 congressional results | Clerk of the House, *Statistics of the Congressional Election of November 5, 2024* (PDF, page-level provenance) |
| 2024 presidential results | FEC `2024presgeresults.xlsx` |
| 2024 ballot candidate list (context, not results) | FEC `2024congressgecands.xlsx` |
| Candidate finance summaries | FEC `weball16-24.zip`, `webl16-24.zip`, `candidate_summary_2016-2024.csv` |
| Candidate master, committee links, independent expenditures | pinned `Nason/fec-database` revision `3d8b746f` (remote ATTACH, targeted pulls only) |

## Pipeline

1. `tools/download_sources.py` – fetch and SHA-256-verify every source into `data/sources/`.
2. `staging/stage_workbooks.py`, `staging/clerk_parse.py`, `staging/recap_parse.py`,
   `staging/stage_finance.py`, `staging/stage_ie.py` – verbatim extraction into
   `data/staging.duckdb` (openpyxl for xlsx including italics flags; pdfplumber
   for the Clerk PDF including rotated recapitulation pages, which serve as a
   second independent extraction used only for cross-checking).
3. `uv run python build_database.py` – assembles the 21 base tables + 4 views,
   writes `_metadata`/`_columns` + `DICTIONARY.md`, and runs the acceptance
   suite (reconciliation against every published state/district/summary total,
   the Clerk recap cross-check, winner-universe checks, electoral-vote sums,
   bridge match-rate gates, finance uniqueness). The build fails closed if any
   check fails; results land in `evidence/validation.json`.
4. `tools/publish.py` – exact-identity release via datapond-build
   `publish_release` (reader checks with the released Python and R duckdb
   clients, two-commit release, content verification at the final revision).

## Modeling rules enforced by the schema and checks

- Combined-party (fusion) totals are published totals; they are never summed
  with their constituent party lines (`ballot_lines.counts_toward_candidate_votes`).
- RCV round columns are never summed across rounds; the winning stage is
  explicit (`candidate_contest.winning_stage`).
- Special elections republished in a later workbook are deduplicated by
  `election_key` with `contests.is_canonical`; nothing is deleted.
- Links to FEC IDs come only from published IDs or the FEC's own ballot list
  (contest + name); names alone never establish a link. Unmatched and
  ambiguous cases keep their evidence (`fec_candidate_bridge.match_status`).
- Candidate finance is one row per campaign per cycle; independent
  expenditures (support/oppose kept separate) are never added to campaign
  receipts or disbursements.

## Layout

- `build_database.py` – assembly + acceptance suite (fails closed)
- `staging/` – source-to-staging extractors
- `tools/` – `download_sources.py`, `publish.py`
- `tests/test_acceptance.py` – pytest re-running the key invariants on the built file
- `evidence/` – build receipt, validation results, release manifest
- `examples/elections/` – analysis packet (SQL + Python + R)
