#!/usr/bin/env Rscript
# Federal election returns + finance bridge: worked examples (R).
# Usage: Rscript analysis.R [path-or-URL-to-federal_election_returns.duckdb]
# Descriptive aggregation of published candidate-level public records only.

library(duckdb)

args <- commandArgs(trailingOnly = TRUE)
db <- if (length(args) >= 1) args[[1]] else "../../federal_election_returns.duckdb"

con <- dbConnect(duckdb::duckdb())
if (startsWith(db, "http")) dbExecute(con, "INSTALL httpfs; LOAD httpfs")
dbExecute(con, sprintf("ATTACH '%s' AS er (READ_ONLY)", db))

show <- function(title, sql) {
  cat("\n===", title, "===\n")
  print(dbGetQuery(con, sql), row.names = FALSE)
}

# 1. 2024 House: winner vote share vs campaign receipts (with coverage dates).
show("2024 House: tightest margins with receipts and coverage dates", "
WITH margins AS (
  SELECT w.candidate_contest_id, w.state_abbr, w.district_norm, w.candidate_name,
         ROUND(w.vote_share_general, 4) AS winner_share,
         ROUND(w.vote_share_general - MAX(r.vote_share_general), 4) AS margin
  FROM er.v_contest_winners w
  JOIN er.v_general_candidate_results r
    ON r.cycle = w.cycle AND r.office = w.office AND r.state_abbr = w.state_abbr
   AND r.district_norm = w.district_norm AND r.is_canonical AND NOT r.is_winner
  WHERE w.cycle = 2024 AND w.office = 'H' AND w.is_canonical
  GROUP BY w.candidate_contest_id, w.state_abbr, w.district_norm, w.candidate_name,
           w.vote_share_general)
SELECT m.state_abbr, m.district_norm, m.candidate_name, m.winner_share, m.margin,
       f.total_receipts, f.total_disbursements, f.coverage_end_date
FROM margins m LEFT JOIN er.v_candidate_finance f USING (candidate_contest_id)
ORDER BY m.margin LIMIT 10")

# 2. Outside spending kept separate from campaign spending (2022 Senate).
show("2022 Senate: IE support/oppose vs campaign's own disbursements", "
SELECT b.state_abbr, b.candidate_name,
       SUM(ie.total_amount) FILTER (WHERE ie.sup_opp = 'S') AS ie_supporting,
       SUM(ie.total_amount) FILTER (WHERE ie.sup_opp = 'O') AS ie_opposing,
       MAX(f.total_disbursements) AS campaign_own_spending
FROM er.fec_candidate_bridge b
JOIN er.candidate_contest cc USING (candidate_contest_id)
JOIN er.contests c ON c.contest_id = cc.contest_id AND c.is_canonical
LEFT JOIN er.ie_candidate_summary ie ON ie.cand_id = b.result_fec_id AND ie.cycle = b.cycle
LEFT JOIN er.v_candidate_finance f USING (candidate_contest_id)
WHERE b.cycle = 2022 AND b.office = 'S' AND b.match_status = 'matched'
GROUP BY 1, 2
ORDER BY COALESCE(ie_supporting, 0) + COALESCE(ie_opposing, 0) DESC LIMIT 10")

# 3. Match rates by candidates and by votes (what finance joins omit).
show("Bridge match rates (named candidates, canonical contests)", "
SELECT b.cycle,
       ROUND(COUNT(*) FILTER (WHERE b.match_status = 'matched') * 100.0 / COUNT(*), 2)
         AS matched_pct_candidates,
       ROUND(SUM(cc.general_votes_total) FILTER (WHERE b.match_status = 'matched') * 100.0
             / SUM(cc.general_votes_total), 2) AS matched_pct_votes
FROM er.fec_candidate_bridge b
JOIN er.candidate_contest cc USING (candidate_contest_id)
JOIN er.contests c ON c.contest_id = cc.contest_id
WHERE cc.candidate_kind = 'named' AND c.is_canonical AND cc.general_votes_total IS NOT NULL
GROUP BY 1 ORDER BY 1")

# 4. RCV demonstration: AK at-large 2022 (round columns are never summed).
show("RCV race: AK at-large 2022", "
SELECT candidate_name, party_labels, general_votes_total,
       rcv1_votes, rcv2_votes, rcv3_votes, is_winner, winning_stage
FROM er.v_general_candidate_results
WHERE cycle = 2022 AND state_abbr = 'AK' AND office = 'H' AND is_canonical
ORDER BY general_votes_total DESC NULLS LAST")

# 5. Fusion demonstration: CT-05 2022.
show("Fusion race: CT-05 2022", "
SELECT candidate_name, line_kind, party_label, general_votes, combined_votes,
       counts_toward_candidate_votes
FROM er.ballot_lines
WHERE cycle = 2022 AND state_abbr = 'CT' AND district_norm = '05' AND office = 'H'
  AND (general_votes IS NOT NULL OR combined_votes IS NOT NULL)
ORDER BY candidate_name, line_kind")

# 6. Missing-ID demonstration.
show("Missing-ID case: FL-19 2020", "
SELECT b.candidate_name, b.result_fec_id, b.match_status, b.id_source
FROM er.fec_candidate_bridge b
WHERE b.cycle = 2020 AND b.state_abbr = 'FL' AND b.district_norm = '19'")

dbDisconnect(con, shutdown = TRUE)
