-- Federal election returns + finance bridge: worked examples (DuckDB SQL).
-- ATTACH the published database (or a local build) read-only as `er`:
--   ATTACH 'federal_election_returns.duckdb' AS er (READ_ONLY);
-- Scope guard: everything here is descriptive aggregation of published,
-- candidate-level public records. No causal claims, no donor-level data.

-- ------------------------------------------------------------------
-- 1. Vote share and margin per canonical contest (2024 Senate shown).
--    Denominator: candidate-countable general votes in the contest
--    (combined-party totals excluded, so fusion lines are never doubled).
SELECT w.state_abbr,
       w.candidate_name                       AS winner,
       w.party_labels,
       w.general_votes_total                  AS winner_votes,
       ROUND(w.vote_share_general, 4)         AS winner_share,
       ROUND(w.vote_share_general
             - MAX(r.vote_share_general), 4)  AS margin_vs_runner_up,
       w.winning_stage
FROM er.v_contest_winners w
JOIN er.v_general_candidate_results r
  ON  r.cycle = w.cycle AND r.office = w.office
  AND r.state_abbr = w.state_abbr AND r.district_norm = w.district_norm
  AND r.is_canonical AND NOT r.is_winner AND r.vote_share_general IS NOT NULL
WHERE w.cycle = 2024 AND w.office = 'S' AND w.is_canonical
GROUP BY w.state_abbr, w.candidate_name, w.party_labels, w.general_votes_total,
         w.vote_share_general, w.winning_stage
ORDER BY margin_vs_runner_up;

-- ------------------------------------------------------------------
-- 2. Winner receipts and disbursements, WITH THEIR COVERAGE DATES.
--    coverage_end_date can postdate election day: a summary that covers
--    post-election amendment periods is not what voters knew pre-vote.
SELECT f.state_abbr, f.candidate_name, f.total_receipts, f.total_disbursements,
       f.coverage_end_date,
       f.coverage_end_date > DATE '2024-11-05' AS covers_post_election_activity
FROM er.v_contest_winners w
JOIN er.v_candidate_finance f USING (candidate_contest_id)
WHERE w.cycle = 2024 AND w.office = 'S'
ORDER BY f.total_receipts DESC NULLS LAST;

-- ------------------------------------------------------------------
-- 3. Outside spending: independent expenditures FOR and AGAINST each 2024
--    Senate candidate, kept separate from each other and from the campaign's
--    own spending (they are different actors' dollars; never add them up).
SELECT b.state_abbr, b.candidate_name,
       SUM(ie.total_amount) FILTER (WHERE ie.sup_opp = 'S') AS ie_supporting,
       SUM(ie.total_amount) FILTER (WHERE ie.sup_opp = 'O') AS ie_opposing,
       MAX(f.total_disbursements)                           AS campaign_own_spending
FROM er.fec_candidate_bridge b
JOIN er.candidate_contest cc USING (candidate_contest_id)
JOIN er.contests c ON c.contest_id = cc.contest_id AND c.is_canonical
LEFT JOIN er.ie_candidate_summary ie
  ON ie.cand_id = b.result_fec_id AND ie.cycle = b.cycle
LEFT JOIN er.v_candidate_finance f USING (candidate_contest_id)
WHERE b.cycle = 2024 AND b.office = 'S' AND b.match_status = 'matched'
GROUP BY 1, 2
ORDER BY COALESCE(ie_supporting, 0) + COALESCE(ie_opposing, 0) DESC
LIMIT 15;

-- ------------------------------------------------------------------
-- 4. Bridge match rates, BY CANDIDATES and BY VOTES, with the omitted races
--    and candidates stated rather than hidden.
SELECT b.match_status,
       COUNT(*)                                        AS candidates,
       SUM(cc.general_votes_total)                     AS general_votes,
       ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2)   AS pct_candidates,
       ROUND(SUM(cc.general_votes_total) * 100.0
             / SUM(SUM(cc.general_votes_total)) OVER (), 2) AS pct_votes
FROM er.fec_candidate_bridge b
JOIN er.candidate_contest cc USING (candidate_contest_id)
JOIN er.contests c ON c.contest_id = cc.contest_id
WHERE cc.candidate_kind = 'named' AND c.is_canonical
  AND cc.general_votes_total IS NOT NULL
GROUP BY 1 ORDER BY general_votes DESC;

-- ------------------------------------------------------------------
-- 5. FUSION race: NY-17 2022. The combined-party total is the published
--    candidate total; the D and WF lines are its constituents. Summing the
--    party lines WITH the combined row would double-count.
SELECT candidate_name, line_kind, party_label, general_votes, combined_votes,
       counts_toward_candidate_votes
FROM er.ballot_lines
WHERE cycle = 2022 AND state_abbr = 'NY' AND district_norm = '17' AND office = 'H'
  AND (general_votes IS NOT NULL OR combined_votes IS NOT NULL)
ORDER BY candidate_name, line_kind;

-- ------------------------------------------------------------------
-- 6. RUNOFF race: GA Senate 2020 special/regular went to a GE runoff.
--    vote_share_general uses general-election votes; the runoff has its own
--    columns and its own denominator. Rounds are never summed.
SELECT cc.candidate_name, cc.party_labels,
       cc.general_votes_total, ROUND(cc.vote_share_general, 4) AS share_general,
       cc.ge_runoff_votes,     ROUND(cc.vote_share_runoff, 4)  AS share_runoff,
       cc.is_winner, cc.winning_stage
FROM er.candidate_contest cc
JOIN er.contests c ON c.contest_id = cc.contest_id AND c.is_canonical
WHERE cc.cycle = 2020 AND cc.state_abbr = 'GA' AND cc.office = 'S'
ORDER BY c.is_special, cc.general_votes_total DESC NULLS LAST;

--    RCV race: ME-02 2022 is published with RCV round columns; the winner's
--    stage is the final round, and round columns are never summed.
SELECT candidate_name, party_labels, general_votes_total,
       rcv1_votes, rcv2_votes, is_winner, winning_stage
FROM er.v_general_candidate_results
WHERE cycle = 2022 AND state_abbr = 'ME' AND district_norm = '02' AND office = 'H'
ORDER BY general_votes_total DESC NULLS LAST;

-- ------------------------------------------------------------------
-- 7. MISSING-ID case: Byron Donalds, FL-19 2020. The workbook printed an FEC
--    ID that exists nowhere in the FEC candidate master; the link is left
--    unmatched WITH its evidence (names alone never establish a link).
SELECT b.candidate_name, b.result_fec_id, b.match_status, b.id_source,
       cc.general_votes_total, cc.is_winner
FROM er.fec_candidate_bridge b
JOIN er.candidate_contest cc USING (candidate_contest_id)
WHERE b.cycle = 2020 AND b.state_abbr = 'FL' AND b.district_norm = '19';

-- ------------------------------------------------------------------
-- 8. Honest coverage: canonical contests with no published winner, and the
--    races a finance join necessarily omits (no matched FEC ID).
SELECT 'no_published_winner' AS what, cycle, state_abbr, district_norm, office
FROM er.contests c
WHERE c.is_canonical AND NOT EXISTS
  (SELECT 1 FROM er.candidate_contest cc
   WHERE cc.contest_id = c.contest_id AND cc.is_winner)
UNION ALL
SELECT 'winner_without_finance_match', w.cycle, w.state_abbr, w.district_norm, w.office
FROM er.v_contest_winners w
JOIN er.fec_candidate_bridge b USING (candidate_contest_id)
WHERE w.is_canonical AND b.match_status <> 'matched'
ORDER BY 1, 2, 3, 4;
