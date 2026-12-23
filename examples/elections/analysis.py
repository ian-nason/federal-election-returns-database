#!/usr/bin/env python3
"""Federal election returns + finance bridge: worked examples (Python).

Run:  python analysis.py [path-or-URL-to-federal_election_returns.duckdb]

Descriptive aggregation of published, candidate-level public records only:
no causal inference, no donor-level data, no individual-level enrichment.
"""

import sys

import duckdb

DB = sys.argv[1] if len(sys.argv) > 1 else '../../federal_election_returns.duckdb'

con = duckdb.connect()
if DB.startswith('http'):
    con.execute("INSTALL httpfs; LOAD httpfs")
con.execute(f"ATTACH '{DB}' AS er (READ_ONLY)")


def show(title, sql):
    print(f"\n=== {title} ===")
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    widths = [max(len(c), *(len(str(r[i])) for r in rows)) if rows else len(c)
              for i, c in enumerate(cols)]
    print('  '.join(c.ljust(w) for c, w in zip(cols, widths)))
    for r in rows:
        print('  '.join(str(v).ljust(w) for v, w in zip(r, widths)))


# 1. Vote share, margin, receipts, disbursements and outside spending for the
#    closest 2024 Senate races, with explicit finance coverage dates.
show("2024 Senate: margin, money and coverage dates (closest races)", """
WITH margins AS (
  SELECT w.candidate_contest_id, w.state_abbr, w.candidate_name, w.party_labels,
         ROUND(w.vote_share_general, 4) AS winner_share,
         ROUND(w.vote_share_general - MAX(r.vote_share_general), 4) AS margin
  FROM er.v_contest_winners w
  JOIN er.v_general_candidate_results r
    ON r.cycle = w.cycle AND r.office = w.office AND r.state_abbr = w.state_abbr
   AND r.district_norm = w.district_norm AND r.is_canonical AND NOT r.is_winner
  WHERE w.cycle = 2024 AND w.office = 'S' AND w.is_canonical
  GROUP BY w.candidate_contest_id, w.state_abbr, w.candidate_name, w.party_labels,
           w.vote_share_general)
SELECT m.state_abbr, m.candidate_name, m.winner_share, m.margin,
       f.total_receipts, f.total_disbursements, f.coverage_end_date,
       ie_s.total_amount AS ie_supporting, ie_o.total_amount AS ie_opposing
FROM margins m
LEFT JOIN er.v_candidate_finance f USING (candidate_contest_id)
LEFT JOIN er.fec_candidate_bridge b USING (candidate_contest_id)
LEFT JOIN (SELECT cand_id, cycle, SUM(total_amount) total_amount
           FROM er.ie_candidate_summary WHERE sup_opp = 'S' GROUP BY 1,2) ie_s
  ON ie_s.cand_id = b.result_fec_id AND ie_s.cycle = b.cycle
LEFT JOIN (SELECT cand_id, cycle, SUM(total_amount) total_amount
           FROM er.ie_candidate_summary WHERE sup_opp = 'O' GROUP BY 1,2) ie_o
  ON ie_o.cand_id = b.result_fec_id AND ie_o.cycle = b.cycle
ORDER BY m.margin LIMIT 8
""")

# 2. Match rates by candidates AND by votes, per cycle, with the omitted share
#    stated explicitly.
show("Bridge match rates per cycle (named candidates, canonical contests)", """
SELECT b.cycle,
       ROUND(COUNT(*) FILTER (WHERE b.match_status = 'matched') * 100.0 / COUNT(*), 2)
         AS matched_pct_of_candidates,
       ROUND(SUM(cc.general_votes_total) FILTER (WHERE b.match_status = 'matched') * 100.0
             / SUM(cc.general_votes_total), 2) AS matched_pct_of_votes,
       COUNT(*) FILTER (WHERE b.match_status <> 'matched') AS candidates_omitted_from_finance_joins
FROM er.fec_candidate_bridge b
JOIN er.candidate_contest cc USING (candidate_contest_id)
JOIN er.contests c ON c.contest_id = cc.contest_id
WHERE cc.candidate_kind = 'named' AND c.is_canonical AND cc.general_votes_total IS NOT NULL
GROUP BY 1 ORDER BY 1
""")

# 3. Fusion demonstration: the published combined total is the candidate's
#    total; its party lines are detail, never additive on top of it.
show("Fusion race: NY-17 2022 (combined total vs party lines)", """
SELECT candidate_name, line_kind, party_label, general_votes, combined_votes,
       counts_toward_candidate_votes
FROM er.ballot_lines
WHERE cycle = 2022 AND state_abbr = 'NY' AND district_norm = '17' AND office = 'H'
  AND (general_votes IS NOT NULL OR combined_votes IS NOT NULL)
ORDER BY candidate_name, line_kind
""")

# 4. Runoff demonstration: GA Senate 2020 regular - general share and runoff
#    share have different denominators and are never mixed.
show("Runoff race: GA Senate 2020 (regular seat)", """
SELECT cc.candidate_name, cc.party_labels, cc.general_votes_total,
       ROUND(cc.vote_share_general, 4) AS share_general,
       cc.ge_runoff_votes, ROUND(cc.vote_share_runoff, 4) AS share_runoff,
       cc.is_winner, cc.winning_stage
FROM er.candidate_contest cc
JOIN er.contests c ON c.contest_id = cc.contest_id AND c.is_canonical AND NOT c.is_special
WHERE cc.cycle = 2020 AND cc.state_abbr = 'GA' AND cc.office = 'S'
  AND cc.general_votes_total IS NOT NULL
ORDER BY cc.general_votes_total DESC
""")

# 5. Missing-ID demonstration: left unmatched with evidence.
show("Missing-ID case: FL-19 2020 (published ID absent from the FEC master)", """
SELECT b.candidate_name, b.result_fec_id, b.match_status, b.id_source,
       cc.general_votes_total, cc.is_winner
FROM er.fec_candidate_bridge b
JOIN er.candidate_contest cc USING (candidate_contest_id)
WHERE b.cycle = 2020 AND b.state_abbr = 'FL' AND b.district_norm = '19'
""")

print("\nNote: finance coverage runs to each file's coverage_end_date (often past "
      "election day); matched_pct_of_votes/candidates above state exactly what any "
      "finance join covers and omits.")
