"""Acceptance tests against the built federal_election_returns.duckdb.

These re-assert the key invariants on the artifact itself (read-only), so they
can run against a freshly built file or a downloaded release.
"""

import os

import duckdb
import pytest

DB = os.path.join(os.path.dirname(__file__), '..', 'federal_election_returns.duckdb')


@pytest.fixture(scope='module')
def con():
    if not os.path.exists(DB):
        pytest.skip('database not built')
    c = duckdb.connect(DB, read_only=True)
    yield c
    c.close()


def one(con, sql, *params):
    return con.execute(sql, params or None).fetchone()[0]


def test_table_universe(con):
    tables = {r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_type='BASE TABLE'").fetchall()}
    expected = {'sources', 'house_senate_results', 'contests', 'ballot_lines', 'candidate_contest',
                'contest_totals', 'clerk_2024_lines', 'clerk_2024_recap', 'president_state_results',
                'president_2024_cells', 'party_labels', 'ge_summary_official', 'workbook_notes',
                'ballot_candidates_2024', 'fec_candidate_bridge', 'fec_candidates_snapshot',
                'candidate_committees', 'finance_weball', 'finance_webl', 'finance_candidate_summary',
                'ie_candidate_summary', '_metadata', '_columns'}
    assert tables == expected


def test_canonical_contest_counts(con):
    got = dict(((c, o, s), n) for c, o, s, n in con.execute(
        "SELECT cycle, office, is_special, COUNT(*) FROM contests WHERE is_canonical GROUP BY 1,2,3").fetchall())
    assert got[(2024, 'H', False)] == 441
    assert got[(2018, 'H', False)] == 440          # PR Resident Commissioner is a 4-year seat
    assert sum(v for (c, o, s), v in got.items() if o == 'S' and not s) == 167
    assert sum(v for (c, o, s), v in got.items() if s) == 41
    assert sum(got.values()) == 2411   # 2,424 contests - 13 non-canonical republications


def test_single_winner_rule(con):
    bad = con.execute("""
      SELECT c.cycle, c.state_abbr, c.district_norm, c.term_type
      FROM contests c LEFT JOIN candidate_contest cc
        ON cc.contest_id = c.contest_id AND cc.is_winner
      WHERE c.is_canonical GROUP BY 1,2,3,4, c.contest_id
      HAVING COUNT(cc.candidate_contest_id) <> 1""").fetchall()
    assert sorted(bad) == [(2018, 'NC', '09', None), (2022, 'IN', '02', 'full')]


def test_state_sums_match_summary_tabs(con):
    n = one(con, """
      WITH cand AS (
        SELECT h.cycle, h.chamber, h.state_abbr_norm s,
               SUM(h.general_votes) + COALESCE(SUM(h.ge_runoff_votes), 0) v
        FROM house_senate_results h
        WHERE h.sheet_kind = 'regular' AND h.row_kind = 'ballot_line' AND NOT h.is_combined_total_line
        GROUP BY 1,2,3),
      summ AS (
        SELECT cycle, state_abbr s,
               CASE WHEN measure = 'U.S. Senate Vote' THEN 'S' ELSE 'H' END chamber, value
        FROM ge_summary_official
        WHERE measure IN ('U.S. Senate Vote', 'U.S. House Vote') AND state_abbr <> 'TOTAL')
      SELECT COUNT(*) FROM summ LEFT JOIN cand USING (cycle, chamber, s)
      WHERE COALESCE(summ.value, 0) IS DISTINCT FROM COALESCE(cand.v, 0)""")
    assert n == 0


def test_never_sum_combined_with_lines(con):
    assert one(con, """SELECT COUNT(*) FROM ballot_lines
      WHERE line_kind = 'combined_total' AND counts_toward_candidate_votes""") == 0
    assert one(con, "SELECT COUNT(*) FROM candidate_contest WHERE n_distinct_combined > 1") == 0
    assert one(con, "SELECT COUNT(*) FROM candidate_contest WHERE total_method = 'unresolved_multiline'") == 0


def test_house_2024_party_division(con):
    got = dict(con.execute("""
      SELECT CASE WHEN party_labels LIKE 'Republican%' THEN 'R'
                  WHEN party_labels LIKE 'Democrat%' THEN 'D' ELSE 'other' END, COUNT(*)
      FROM candidate_contest cc JOIN contests c USING (contest_id)
      WHERE cc.cycle = 2024 AND c.office = 'H' AND cc.is_winner AND c.is_canonical
        AND NOT c.is_special AND c.state_abbr NOT IN ('AS','DC','GU','MP','PR','VI')
      GROUP BY 1""").fetchall())
    assert got == {'R': 220, 'D': 215}


def test_electoral_votes(con):
    ev = dict(con.execute("""SELECT cycle, SUM(electoral_votes) FROM president_state_results
      WHERE NOT is_national_row AND NOT is_state_total_row GROUP BY 1""").fetchall())
    assert ev == {2016: 531, 2020: 538, 2024: 538}


def test_vote_share_bounds(con):
    assert one(con, """SELECT COUNT(*) FROM candidate_contest
      WHERE vote_share_general < 0 OR vote_share_general > 1""") == 0


def test_bridge_never_links_on_name_alone(con):
    srcs = {r[0] for r in con.execute(
        "SELECT DISTINCT id_source FROM fec_candidate_bridge WHERE match_status LIKE 'matched%'").fetchall()}
    assert srcs <= {'published_in_results_workbook', 'fec_ballot_list_contest_and_name'}
    rates = con.execute("""
      SELECT COUNT(*) FILTER (WHERE match_status = 'matched') * 1.0 / COUNT(*),
             SUM(cc.general_votes_total) FILTER (WHERE match_status = 'matched') * 1.0
               / SUM(cc.general_votes_total)
      FROM fec_candidate_bridge b
      JOIN candidate_contest cc USING (candidate_contest_id)
      JOIN contests c ON c.contest_id = cc.contest_id
      WHERE cc.candidate_kind = 'named' AND c.is_canonical
        AND cc.general_votes_total IS NOT NULL""").fetchone()
    assert rates[0] >= 0.89 and rates[1] >= 0.965


def test_finance_no_duplicated_dollars(con):
    for t, k in (('finance_weball', 'CAND_ID'), ('finance_webl', 'CAND_ID'),
                 ('finance_candidate_summary', 'Cand_Id')):
        assert one(con, f"""SELECT COUNT(*) FROM
          (SELECT cycle, {k} FROM {t} GROUP BY 1,2 HAVING COUNT(*) > 1)""") == 0
    # the finance view is 1:1 with candidate_contest, so joining cannot duplicate
    assert one(con, "SELECT COUNT(*) FROM v_candidate_finance") == \
        one(con, "SELECT COUNT(DISTINCT candidate_contest_id) FROM v_candidate_finance")


def test_ie_support_oppose_separate(con):
    assert one(con, """SELECT COUNT(*) FROM (SELECT cycle, cand_id, sup_opp, ele_type
      FROM ie_candidate_summary GROUP BY 1,2,3,4 HAVING COUNT(*) > 1)""") == 0
    assert {r[0] for r in con.execute(
        "SELECT DISTINCT sup_opp_label FROM ie_candidate_summary WHERE sup_opp IN ('S','O')").fetchall()} \
        == {'support', 'oppose'}


def test_no_street_addresses(con):
    cols = {r[0].lower() for r in con.execute('DESCRIBE finance_candidate_summary').fetchall()}
    assert not any('street' in c for c in cols)
    cols = {r[0].lower() for r in con.execute('DESCRIBE fec_candidates_snapshot').fetchall()}
    assert not any('st1' in c or 'street' in c for c in cols)
