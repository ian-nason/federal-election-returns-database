# Changelog

## 2026-12-22 — initial release

- Cycles 2016-2024: every House and Senate general-election contest (regular
  and special, runoffs and RCV as published) and the presidential vote by
  state with electoral votes.
- 21 base tables + 4 views; acceptance suite reconciles every state, district
  and summary-tab total, cross-checks the Clerk 2024 PDF against its own
  recapitulation tables, reproduces the 119th Congress House party division,
  and gates the FEC-ID bridge match rates (90.3% of named candidates, 97.4%
  of general-election votes).
- Finance: weball/webl/candidate-summary per-campaign cycle totals with
  coverage dates; committee links and an amendment-deduplicated independent-
  expenditure aggregate (support/oppose separate) from the pinned
  `Nason/fec-database` revision `3d8b746f`.
- Known, documented source anomalies preserved rather than repaired: TX 2020
  presidential state total omits the FEC's own 460-vote Scattered row;
  NC-09 2018 (voided) and IN-02 2022 full term have no published winner;
  a handful of FEC-published candidate IDs point at the wrong person and are
  flagged (`matched_name_mismatch`), never silently relinked.
