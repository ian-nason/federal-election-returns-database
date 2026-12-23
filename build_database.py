#!/usr/bin/env python3
"""Build federal_election_returns.duckdb from the staged sources.

Pipeline (see README):
  1. tools/download_sources.py   -> <data-dir>/sources/...   (byte-locked downloads)
  2. staging/stage_workbooks.py, staging/clerk_parse.py, staging/recap_parse.py,
     staging/stage_finance.py    -> <data-dir>/staging.duckdb (verbatim extraction)
  3. build_database.py           -> federal_election_returns.duckdb (typed model + QA)

The model never sums combined-party totals with their constituent lines, never
sums votes across election stages or ranked-choice rounds, and keeps every
source row reconstructible (sheet/page + row provenance throughout).
"""
import argparse, hashlib, json, os, sys, time
import duckdb

from datapond_build import connect, ensure_metadata, build_columns_table, export_dictionary, Checker
from datapond_build.publish import detect_build_provenance

HERE = os.path.dirname(os.path.abspath(__file__))

SOURCE_URLS = {
    'all_candidates_description.html': 'https://www.fec.gov/campaign-finance-data/all-candidates-file-description/',
    'candidate_summary_description.html': 'https://www.fec.gov/campaign-finance-data/candidate-summary-file-description/',
    'federalelections2016.xlsx': 'https://www.fec.gov/documents/1890/federalelections2016.xlsx',
    'federalelections2018.xlsx': 'https://www.fec.gov/documents/2706/federalelections2018.xlsx',
    'federalelections2020.xlsx': 'https://www.fec.gov/documents/4228/federalelections2020.xlsx',
    'federalelections2022.xlsx': 'https://www.fec.gov/documents/5676/federalelections2022.xlsx',
    '2024presgeresults.xlsx': 'https://www.fec.gov/documents/5645/2024presgeresults.xlsx',
    '2024congressgecands.xlsx': 'https://www.fec.gov/documents/5548/2024congressgecands.xlsx',
    'statistics2024.pdf': 'https://clerk.house.gov/member_info/electionInfo/2024/statistics2024.pdf',
    'weball16.zip': 'https://www.fec.gov/files/bulk-downloads/2016/weball16.zip',
    'weball18.zip': 'https://www.fec.gov/files/bulk-downloads/2018/weball18.zip',
    'weball20.zip': 'https://www.fec.gov/files/bulk-downloads/2020/weball20.zip',
    'weball22.zip': 'https://www.fec.gov/files/bulk-downloads/2022/weball22.zip',
    'weball24.zip': 'https://www.fec.gov/files/bulk-downloads/2024/weball24.zip',
    'webl16.zip': 'https://www.fec.gov/files/bulk-downloads/2016/webl16.zip',
    'webl18.zip': 'https://www.fec.gov/files/bulk-downloads/2018/webl18.zip',
    'webl20.zip': 'https://www.fec.gov/files/bulk-downloads/2020/webl20.zip',
    'webl22.zip': 'https://www.fec.gov/files/bulk-downloads/2022/webl22.zip',
    'webl24.zip': 'https://www.fec.gov/files/bulk-downloads/2024/webl24.zip',
    'candidate_summary_2016.csv': 'https://www.fec.gov/files/bulk-downloads/2016/candidate_summary_2016.csv',
    'candidate_summary_2018.csv': 'https://www.fec.gov/files/bulk-downloads/2018/candidate_summary_2018.csv',
    'candidate_summary_2020.csv': 'https://www.fec.gov/files/bulk-downloads/2020/candidate_summary_2020.csv',
    'candidate_summary_2022.csv': 'https://www.fec.gov/files/bulk-downloads/2022/candidate_summary_2022.csv',
    'candidate_summary_2024.csv': 'https://www.fec.gov/files/bulk-downloads/2024/candidate_summary_2024.csv',
    'weball.txt': 'https://www.fec.gov/files/bulk-downloads/data_dictionaries/weball.txt',
    'webl.txt': 'https://www.fec.gov/files/bulk-downloads/data_dictionaries/webl.txt',
}
PINNED_FEC = ('https://huggingface.co/datasets/Nason/fec-database/resolve/'
              '3d8b746f2eda545f82b7976bd86069eb6bdaf8b6/fec.duckdb')

GENERAL_DATES = {2016: '2016-11-08', 2018: '2018-11-06', 2020: '2020-11-03',
                 2022: '2022-11-08', 2024: '2024-11-05'}
# statewide/district general-election-runoff dates present in these workbooks
RUNOFF_DATES = {(2016, 'LA'): '2016-12-10', (2018, 'MS'): '2018-11-27',
                (2020, 'GA'): '2021-01-05', (2020, 'LA'): '2020-12-05',
                (2020, 'GU'): '2020-11-17', (2022, 'GA'): '2022-12-06'}
# Senate classes: regular cycles + curated classes for the unexpired-term seats
SENATE_REGULAR_CLASS = {2016: 3, 2018: 1, 2020: 2, 2022: 3, 2024: 1}
SENATE_SPECIAL_CLASS = {(2018, 'MN'): 2, (2018, 'MS'): 2, (2020, 'GA'): 3,
                        (2020, 'AZ'): 3, (2022, 'CA'): 3, (2022, 'OK'): 2,
                        (2024, 'CA'): 1, (2024, 'NE'): 2}

TABLE_DESCRIPTIONS = {
    'sources': 'Every input file of this build: URL, SHA-256, bytes, retrieval timestamp (UTC) and role. The two FEC bulk data-dictionary text files are byte-identical upstream (same SHA-256).',
    'house_senate_results': 'Verbatim rows of the official FEC "Federal Elections" workbook House/Senate results sheets, 2016-2022, including the special-election sheets (2019-2021, 2021-2023, and the 2019 NC-09 new election). One row per sheet row with workbook/sheet/row provenance, raw cell text, typed vote/percent companions and a row classification. Special elections republished in two workbooks appear under both (see is_canonical on contests).',
    'president_state_results': 'Official FEC presidential general-election results by state and candidate for 2016, 2020 and 2024 (2024 from the separate FEC OFFICIAL 2024 PRES GE RESULTS workbook, reshaped from its state-by-candidate matrix; write-in vote cells are italic in that source and carried as is_writein_votes). Combined-party totals (NY fusion) are separate columns, never added to constituent lines.',
    'president_2024_cells': 'Byte-faithful cell-level copy of the FEC OFFICIAL 2024 PRES GE RESULTS sheet (value, row, column, header label, italic flag). The italic flag is the source\'s own marker for write-in votes.',
    'clerk_2024_lines': 'Line-parsed candidate, party-line, fusion and pseudo (Blank/Scattering/Void/Under-Over Votes/Total...) entries from the Clerk of the House "Statistics of the Presidential and Congressional Election of November 5, 2024", with PDF page provenance and the verbatim source line. Maine district 2 House figures are the final ranked-choice totals as printed (with Continuing/Exhausted Ballots lines).',
    'clerk_2024_recap': 'Second, independent extraction from the same Clerk PDF: the per-state "Recapitulation of Votes Cast" tables (including rotated pages) and the national recap tables, as ordered cell lists per row. Used to verify the line parse; a wide recap prints in two column bands, so a row\'s total is the maximum last-cell across its bands.',
    'contests': 'One row per published contest: office, cycle, state, district or Senate seat, regular vs special (unexpired term / new election), Senate class, election dates, boundary cycle and source sheet. Contests republished in more than one workbook sheet are all present; is_canonical marks one publication per real-world election (latest workbook, special-election sheet preferred).',
    'ballot_lines': 'One row per published result line of a contest: candidate party lines, fusion lines, combined-party total lines (is_combined_total_line), scattered/write-in groups, None of These Candidates, and the Clerk\'s pseudo lines (Blank, Void, Over/Under Votes, Continuing/Exhausted Ballots...). counts_toward_candidate_votes excludes combined-total lines and non-candidate ballot accounting lines so SUM() is safe within one stage. Vote columns are per stage (primary, primary runoff, general, general runoff, RCV rounds) and must never be added across stages or rounds.',
    'candidate_contest': 'One row per candidate per contest with the resolved general-stage total: the published combined-party total where one exists, the single line value otherwise, or the sum of that candidate\'s party lines only for Clerk 2024 fusion candidates where no combined figure is published (total_method records which). Vote share uses contest candidate votes (candidate + scattered/write-in + None-of-these lines of the same stage; Blank/Void/Over/Under/Exhausted excluded) as the denominator; the winning stage is recorded and ranked-choice winners are never credited with summed rounds.',
    'contest_totals': 'Official subtotal/total rows as published: FEC "Party Votes:", "District Votes:", "Total State Votes:" (and full/unexpired-term variants) with their stage columns, the special-sheet unlabeled subtotals, and the Clerk recap district/seat totals. Scope and provenance per row.',
    'party_labels': 'The per-cycle "Guide to Party Labels" sheets of the FEC workbooks: ballot label abbreviation to name, 2016-2022. The label may not represent a party organization.',
    'ge_summary_official': 'State-level official summary-tab values from the FEC workbooks (general-election votes cast for President/Senate/House per state and the national totals). These published state totals include general-election-runoff votes; the build reconciles against them.',
    'workbook_notes': 'Verbatim publication-information sheets of the four FEC workbooks (methodology, sourcing and compilation notes).',
    'ballot_candidates_2024': 'FEC list of 2024 general-election ballot candidates (2024congressgecands.xlsx) with FEC IDs. Ballot access context only - this source contains no results - and the ID bridge for Clerk-parsed 2024 candidates.',
    'fec_candidate_bridge': 'One row per candidate-contest linking result candidates to FEC candidate IDs: the ID printed in the results source (FEC workbooks), or the ballot-list match for Clerk 2024 candidates (contest plus name, method and both names recorded - a name alone never establishes a link), with validation against fec.candidates of the pinned fec database (office/state/district/cycle consistency). Unmatched and ambiguous candidates remain with status and evidence.',
    'fec_candidates_snapshot': 'Identity columns of fec.candidates (pinned fec database, revision 3d8b746f) for cycles 2016-2024: CAND_ID, name, party, election year, office, state, district, incumbent/challenger/open, status, principal campaign committee. Street addresses are deliberately not carried.',
    'candidate_committees': 'fec.candidate_committee_links (pinned fec database, revision 3d8b746f) for cycles 2016-2024 with designation decode: principal (P) vs authorized (A) and other designations kept distinct, plus per-row validity flags (linkage cycle vs stored cycle, agreement with the candidate\'s CAND_PCC).',
    'finance_weball': 'FEC "All candidates" bulk summary file (weball), cycles 2016-2024, all 30 published fields under their documented names, one row per campaign per cycle. Figures are cycle-to-date through CVG_END_DT as filed (amendments included at retrieval time, 2026-12-22). Itemized detail tables are not a substitute for these totals, and these totals are not pre-vote information when CVG_END_DT is after election day.',
    'finance_webl': 'FEC "Current campaigns" House/Senate bulk summary file (webl), cycles 2016-2024, same 30-field layout as weball, limited to campaigns for that cycle\'s election.',
    'ie_candidate_summary': 'Independent expenditures (outside spending) aggregated per candidate, cycle, support/oppose flag and election type, from the itemized IE records in the pinned fec database. Filings superseded by a later amendment are removed before aggregation so amended spending is counted once. IE dollars are spending BY OTHER committees about a candidate; they are never part of, and must never be added to, the candidate committee receipts or disbursements in the finance_* tables. Support and oppose rows must never be netted or summed together. Amounts are as filed: the FEC bulk file contains a few facially erroneous filings (multi-billion-dollar self-reported F5 records, visible here as aggregates with tiny n_records and impossible totals, e.g. cand_id H2NY05118 in 2022); they are kept verbatim and never repaired, so bound or inspect outliers before summing across candidates.',
    'finance_candidate_summary': 'FEC website per-cycle candidate summary export (candidate_summary_YYYY.csv), cycles 2016-2024: all published columns verbatim plus typed companions for coverage dates and headline amounts. Unlike weball it carries Coverage_Start_Date, itemized vs unitemized individual contributions and the full receipt/disbursement breakdown.',
}

JOIN_HINTS = {
    'contest_id': 'contests.contest_id',
    'candidate_contest_id': 'candidate_contest.candidate_contest_id',
    'CAND_ID': 'fec_candidates_snapshot.CAND_ID (with cycle)',
    'fec_cand_id': 'fec_candidates_snapshot.CAND_ID (with cycle)',
    'result_fec_id': 'finance_weball.CAND_ID / finance_webl.CAND_ID / finance_candidate_summary.Cand_Id (with cycle)',
    'matched_cand_id': 'fec_candidates_snapshot.CAND_ID (with cycle)',
    'Cand_Id': 'fec_candidates_snapshot.CAND_ID (with cycle)',
    'CMTE_ID': 'the pinned fec database committees.CMTE_ID',
    'ballot_line_id': 'ballot_lines.ballot_line_id',
}


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def build(data_dir, out_path, retrieved_utc):
    staging = os.path.join(data_dir, 'staging.duckdb')
    if not os.path.exists(staging):
        sys.exit(f"staging database not found: {staging}")
    con = connect(out_path, fresh=True, memory_limit=os.environ.get('DATAPOND_MEMORY_LIMIT', '4GB'),
                  threads=int(os.environ.get('DATAPOND_THREADS', '2')))
    con.execute(f"ATTACH '{staging}' AS stg (READ_ONLY)")

    # ---------------- sources ----------------
    rows = []
    src_root = os.path.join(data_dir, 'sources')
    for dirpath, _, files in os.walk(src_root):
        for fn in sorted(files):
            p = os.path.join(dirpath, fn)
            if fn not in SOURCE_URLS and not fn.endswith(('.html',)):
                continue
            role = ('results' if 'fec_results' in dirpath else
                    'clerk' if 'clerk' in dirpath else
                    'finance' if 'weball' in dirpath else
                    'context' if 'context' in dirpath else 'documentation')
            rows.append((fn, SOURCE_URLS.get(fn), role, os.path.getsize(p), file_sha256(p), retrieved_utc))
    con.execute("""CREATE TABLE sources (file_name VARCHAR, url VARCHAR, role VARCHAR,
        bytes BIGINT, sha256 VARCHAR, retrieved_utc TIMESTAMP)""")
    con.executemany("INSERT INTO sources VALUES (?,?,?,?,?,?)", rows)
    con.execute(f"""INSERT INTO sources VALUES ('fec.duckdb (pinned attach)', '{PINNED_FEC}',
        'bridge-source', NULL, NULL, '{retrieved_utc}')""")

    # ---------------- house_senate_results ----------------
    con.execute("""
    CREATE TEMP TABLE hsr0 AS
    WITH base AS (
      SELECT row_number() OVER (ORDER BY cycle, sheet, sheet_row) AS result_row_id, *
      FROM stg.hs_rows
    )
    SELECT result_row_id, cycle, workbook, sheet, chamber, sheet_kind, sheet_row,
      state_abbr, TRIM(state_abbr) AS state_abbr_norm, state_name,
      district_raw,
      CASE
        WHEN NULLIF(TRIM(district_raw), '') IS NULL THEN NULL
        WHEN regexp_matches(TRIM(upper(district_raw)), '^S($|[ -])') THEN 'S'
        WHEN regexp_matches(TRIM(upper(district_raw)), '^H$') THEN 'STATE'
        WHEN regexp_matches(TRIM(district_raw), '^[0-9]+') THEN lpad(regexp_extract(TRIM(district_raw), '^[0-9]+'), 2, '0')
        ELSE TRIM(upper(district_raw)) END AS district_norm,
      NULLIF(TRIM(party_raw), '') AS party_norm,
      CASE
        WHEN upper(district_raw) LIKE '%UNEXPIRED%' THEN 'unexpired'
        WHEN upper(district_raw) LIKE '%FULL%' THEN 'full'
        ELSE NULL END AS term_type,
      fec_id_raw,
      CASE WHEN regexp_matches(TRIM(COALESCE(fec_id_raw,'')), '^[HSP][0-9][A-Z]{2}[0-9]{5}$')
           THEN TRIM(fec_id_raw) END AS fec_id_clean,
      incumbent_raw, name_first, name_last, name_combined,
      total_votes_raw, party_raw,
      (party_raw IS NOT NULL AND upper(party_raw) LIKE '%COMBINED%') AS is_combined_total_line,
      primary_votes_raw,  TRY_CAST(REPLACE(primary_votes_raw, ',', '') AS BIGINT) AS primary_votes,
      TRY_CAST(primary_pct_raw AS DOUBLE) AS primary_pct,
      runoff_votes_raw,   TRY_CAST(REPLACE(runoff_votes_raw, ',', '') AS BIGINT) AS primary_runoff_votes,
      TRY_CAST(runoff_pct_raw AS DOUBLE) AS primary_runoff_pct,
      general_votes_raw,  TRY_CAST(REPLACE(general_votes_raw, ',', '') AS BIGINT) AS general_votes,
      TRY_CAST(general_pct_raw AS DOUBLE) AS general_pct,
      ge_runoff_votes_raw, TRY_CAST(REPLACE(ge_runoff_votes_raw, ',', '') AS BIGINT) AS ge_runoff_votes,
      TRY_CAST(ge_runoff_pct_raw AS DOUBLE) AS ge_runoff_pct,
      combined_votes_raw, TRY_CAST(REPLACE(combined_votes_raw, ',', '') AS BIGINT) AS combined_votes,
      TRY_CAST(combined_pct_raw AS DOUBLE) AS combined_pct,
      pe_winner_raw, ge_winner_raw, footnotes,
      rcv1_votes_raw, TRY_CAST(REPLACE(rcv1_votes_raw, ',', '') AS BIGINT) AS rcv1_votes,
      TRY_CAST(rcv1_pct_raw AS DOUBLE) AS rcv1_pct,
      rcv2_votes_raw, TRY_CAST(REPLACE(rcv2_votes_raw, ',', '') AS BIGINT) AS rcv2_votes,
      TRY_CAST(rcv2_pct_raw AS DOUBLE) AS rcv2_pct,
      rcv3_votes_raw, TRY_CAST(REPLACE(rcv3_votes_raw, ',', '') AS BIGINT) AS rcv3_votes,
      TRY_CAST(rcv3_pct_raw AS DOUBLE) AS rcv3_pct,
      vacancy_member, special_dates_footnotes, additional_footnotes, extras_json,
      CASE
        WHEN COALESCE(total_votes_raw, '') LIKE '%:' THEN 'labeled_total'
        WHEN NULLIF(TRIM(name_combined), '') IS NOT NULL
             AND regexp_matches(upper(TRIM(name_combined)), '^(DISTRICT |AT LARGE|DELEGATE|RESIDENT COMMISSIONER|FULL TERM|UNEXPIRED TERM)')
             AND NULLIF(TRIM(party_raw), '') IS NULL AND general_votes_raw IS NULL THEN 'district_header'
        WHEN COALESCE(NULLIF(TRIM(name_combined), ''), NULLIF(TRIM(name_last), ''), NULLIF(TRIM(name_first), '')) IS NOT NULL THEN 'ballot_line'
        WHEN NULLIF(TRIM(party_raw), '') IS NOT NULL AND (general_votes_raw IS NOT NULL
             OR ge_runoff_votes_raw IS NOT NULL OR combined_votes_raw IS NOT NULL) THEN 'ballot_line'
        WHEN NULLIF(TRIM(party_raw), '') IS NOT NULL AND (primary_votes_raw IS NOT NULL
             OR runoff_votes_raw IS NOT NULL) THEN 'party_subtotal'
        WHEN NULLIF(TRIM(party_raw), '') IS NULL AND (primary_votes_raw IS NOT NULL OR general_votes_raw IS NOT NULL
             OR runoff_votes_raw IS NOT NULL OR ge_runoff_votes_raw IS NOT NULL) THEN 'contest_subtotal'
        ELSE 'note' END AS row_kind
    FROM base
    """)

    con.execute("""
    CREATE TABLE house_senate_results AS
    SELECT *,
      CASE WHEN term_type IS NOT NULL THEN term_type
           WHEN bool_or(term_type = 'full') OVER (PARTITION BY cycle, sheet, state_abbr_norm, district_norm)
           THEN 'full' END AS term_type_effective
    FROM hsr0
    """)

    # ---------------- contests (FEC workbooks) ----------------
    con.execute("""
    CREATE TEMP TABLE fec_contest_src AS
    SELECT cycle, workbook, sheet, chamber AS sheet_chamber, sheet_kind,
      state_abbr_norm AS state_abbr, any_value(state_name) AS state_name,
      district_norm, term_type_effective AS term_type,
      CASE WHEN district_norm = 'S' THEN 'S' ELSE 'H' END AS office,
      COUNT(*) FILTER (WHERE row_kind = 'ballot_line') AS n_lines,
      MAX(ge_runoff_votes) IS NOT NULL AS has_ge_runoff,
      MAX(rcv1_votes) IS NOT NULL AS has_rcv,
      any_value(vacancy_member) AS vacancy_member,
      string_agg(DISTINCT CASE WHEN sheet_kind = 'special_sheet'
          THEN COALESCE(special_dates_footnotes, footnotes) ELSE special_dates_footnotes END, ' | ')
        AS special_dates_footnotes,
      MAX(TRY_CAST(try_strptime(regexp_extract(upper(COALESCE(special_dates_footnotes, footnotes)),
          'SPECIAL\s*GENERAL\s+ELECTION:?\s*([0-9]{1,2}/[0-9]{1,2}/[0-9]{4})', 1), '%m/%d/%Y') AS DATE))
        AS special_ge_date,
      MAX(TRY_CAST(try_strptime(regexp_extract(upper(COALESCE(special_dates_footnotes, footnotes)),
          'SPECIAL\s*GENERAL\s+RUNOFF\s+ELECTION:?\s*([0-9]{1,2}/[0-9]{1,2}/[0-9]{4})', 1), '%m/%d/%Y') AS DATE))
        AS special_ge_runoff_date
    FROM house_senate_results
    WHERE row_kind IN ('ballot_line') AND state_abbr_norm IS NOT NULL AND district_norm IS NOT NULL
      AND district_norm <> 'STATE'
    GROUP BY ALL
    """)
    sen_special_sql = " ".join(
        f"WHEN cycle = {cy} AND state_abbr = '{st}' THEN {cl}" for (cy, st), cl in SENATE_SPECIAL_CLASS.items())
    sen_regular_sql = " ".join(f"WHEN cycle = {cy} THEN {cl}" for cy, cl in SENATE_REGULAR_CLASS.items())
    runoff_sql = " ".join(
        f"WHEN cycle = {cy} AND state_abbr = '{st}' THEN DATE '{d}'" for (cy, st), d in RUNOFF_DATES.items())
    gen_sql = " ".join(f"WHEN cycle = {cy} THEN DATE '{d}'" for cy, d in GENERAL_DATES.items())
    con.execute(f"""
    CREATE TEMP TABLE contests_pre AS
    SELECT
      cycle, office, state_abbr, state_name, district_norm, term_type, workbook, sheet, sheet_kind,
      n_lines, has_ge_runoff, has_rcv, vacancy_member, special_dates_footnotes,
      (sheet_kind = 'special_sheet' OR COALESCE(term_type, '') = 'unexpired'
       OR (cycle = 2020 AND office = 'S' AND state_abbr = 'AZ')) AS is_special,
      special_ge_date, special_ge_runoff_date,
      CASE WHEN sheet LIKE '%New Election%' THEN 'new_election'
           WHEN term_type = 'unexpired' THEN 'unexpired_term'
           WHEN cycle = 2020 AND office = 'S' AND state_abbr = 'AZ' THEN 'unexpired_term'
           WHEN sheet_kind = 'special_sheet' THEN 'special' END AS special_kind,
      CASE WHEN office = 'S' THEN
        CASE WHEN term_type = 'unexpired' OR sheet_kind = 'special_sheet'
                  OR (cycle = 2020 AND state_abbr = 'AZ')
             THEN CASE {sen_special_sql} END
             ELSE CASE {sen_regular_sql} END END
      END AS senate_class,
      CASE WHEN sheet_kind = 'regular' THEN CASE {gen_sql} END
           ELSE special_ge_date END AS general_election_date,
      CASE WHEN sheet_kind = 'regular' AND has_ge_runoff THEN CASE {runoff_sql} END
           WHEN sheet_kind <> 'regular' THEN special_ge_runoff_date END AS ge_runoff_date,
      CASE WHEN cycle >= 2022 THEN '2020' ELSE '2010' END AS boundary_census,
      'fec_workbook' AS source_kind
    FROM fec_contest_src
    """)
    # Clerk 2024 contests
    con.execute("""
    CREATE TEMP TABLE clerk_contests_pre AS
    SELECT 2024 AS cycle, section AS office, state_abbr, NULL AS state_name,
      CASE WHEN section = 'S' THEN 'S'
           WHEN COALESCE(district_raw, 'AT LARGE') IN ('AT LARGE', 'SEAT') THEN '00'
           ELSE lpad(district_raw, 2, '0') END AS district_norm,
      CASE WHEN special_note IS NOT NULL THEN 'unexpired' END AS term_type,
      'statistics2024.pdf' AS workbook, 'candidate lines p.' || MIN(page) || '-' || MAX(page) AS sheet,
      'clerk_pdf' AS sheet_kind, COUNT(*) AS n_lines,
      FALSE AS has_ge_runoff, bool_or(state_abbr = 'ME' AND section = 'H' AND district_raw = '2') AS has_rcv,
      NULL AS vacancy_member, any_value(special_note) AS special_dates_footnotes,
      NULL::DATE AS special_ge_date, NULL::DATE AS special_ge_runoff_date,
      (special_note IS NOT NULL) AS is_special,
      CASE WHEN special_note IS NOT NULL THEN 'unexpired_term' END AS special_kind,
      NULL AS senate_class, DATE '2024-11-05' AS general_election_date,
      NULL AS ge_runoff_date, '2020' AS boundary_census, 'clerk_pdf' AS source_kind
    FROM stg.clerk_lines
    WHERE section IN ('S', 'H') AND line_kind IN ('candidate', 'fusion_line', 'pseudo')
    GROUP BY cycle, office, state_abbr, district_norm, term_type, is_special, special_kind
    """)
    sen24_sql = " ".join(
        f"WHEN state_abbr = '{st}' AND cycle = 2024 AND is_special THEN {cl}"
        for (cy, st), cl in SENATE_SPECIAL_CLASS.items() if cy == 2024)
    con.execute(f"""
    CREATE TEMP TABLE contests_all AS
    SELECT * FROM contests_pre
    UNION ALL BY NAME
    SELECT cycle, office, state_abbr, state_name, district_norm, term_type, workbook, sheet, sheet_kind,
      n_lines, has_ge_runoff, has_rcv, vacancy_member, special_dates_footnotes, is_special, special_kind,
      CASE {sen24_sql} WHEN office = 'S' AND NOT is_special THEN 1 END AS senate_class,
      general_election_date, ge_runoff_date, boundary_census, source_kind
    FROM clerk_contests_pre
    """)
    # election identity + canonical selection: one canonical publication per real-world election.
    # Same election appears in several sheets only for special elections republished across
    # workbooks (2021 specials in both the 2020 and 2022 workbook) and for unexpired-term Senate/House
    # races listed both inline and on the special sheet of the same workbook.
    con.execute("""
    CREATE TABLE contests AS
    WITH keyed AS (
      SELECT *,
        office || '|' || state_abbr || '|' || district_norm || '|' ||
        CASE WHEN is_special THEN 'special' WHEN term_type = 'full' THEN 'full' ELSE 'regular' END || '|' ||
        CASE WHEN is_special
             THEN strftime(COALESCE(special_ge_date, CASE WHEN cycle = 2016 THEN DATE '2016-11-08' WHEN cycle = 2018 THEN DATE '2018-11-06' WHEN cycle = 2020 THEN DATE '2020-11-03' WHEN cycle = 2022 THEN DATE '2022-11-08' WHEN cycle = 2024 THEN DATE '2024-11-05' END), '%Y-%m-%d')
             ELSE CAST(cycle AS VARCHAR) END AS election_key
      FROM contests_all),
    ranked AS (
      SELECT *, row_number() OVER (
        PARTITION BY election_key
        ORDER BY cycle ASC, (sheet_kind = 'special_sheet') DESC, sheet) AS pub_rank,
        COUNT(*) OVER (PARTITION BY election_key) AS n_publications
      FROM keyed)
    SELECT row_number() OVER (ORDER BY cycle, office, state_abbr, district_norm,
                              COALESCE(term_type, ''), sheet) AS contest_id,
      election_key, cycle, office, state_abbr, state_name, district_norm, term_type,
      is_special, special_kind, senate_class, general_election_date, ge_runoff_date,
      special_ge_date, special_ge_runoff_date,
      boundary_census, has_ge_runoff, has_rcv, vacancy_member, special_dates_footnotes,
      workbook, sheet, sheet_kind, source_kind, n_lines,
      (pub_rank = 1) AS is_canonical, n_publications
    FROM ranked
    """)

    # ---------------- ballot_lines ----------------
    con.execute("""
    CREATE TABLE ballot_lines AS
    WITH fec_lines AS (
      SELECT h.result_row_id, c.contest_id, h.cycle, c.office, h.state_abbr_norm AS state_abbr,
        h.district_norm, h.fec_id_raw, h.fec_id_clean, h.incumbent_raw,
        COALESCE(h.name_combined, TRIM(COALESCE(h.name_last, '') || CASE WHEN h.name_first IS NOT NULL THEN ', ' || h.name_first ELSE '' END)) AS candidate_name,
        h.name_first, h.name_last, h.party_norm AS party_label,
        CASE
          WHEN h.is_combined_total_line THEN 'combined_total'
          WHEN upper(COALESCE(h.name_combined, '')) LIKE 'SCATTERED%'
               OR (COALESCE(NULLIF(TRIM(h.name_combined), ''), NULLIF(TRIM(h.name_last), '')) IS NULL
                   AND upper(COALESCE(h.party_norm, '')) LIKE 'W%') THEN 'scattered_writein'
          WHEN upper(COALESCE(h.name_combined, '')) LIKE 'NONE OF THESE%' THEN 'none_of_these'
          ELSE 'candidate' END AS line_kind,
        h.primary_votes, h.primary_pct, h.primary_runoff_votes, h.primary_runoff_pct,
        h.general_votes, h.general_pct, h.ge_runoff_votes, h.ge_runoff_pct,
        h.combined_votes, h.combined_pct,
        h.rcv1_votes, h.rcv1_pct, h.rcv2_votes, h.rcv2_pct, h.rcv3_votes, h.rcv3_pct,
        h.primary_votes_raw, h.general_votes_raw,
        h.pe_winner_raw, h.ge_winner_raw, h.footnotes, h.additional_footnotes,
        h.workbook AS source_file, h.sheet AS source_sheet, h.sheet_row AS source_row,
        NULL::INTEGER AS source_page, NULL::VARCHAR AS source_line
      FROM house_senate_results h
      JOIN contests c
        ON c.cycle = h.cycle AND c.workbook = h.workbook AND c.sheet = h.sheet
       AND c.state_abbr = h.state_abbr_norm AND c.district_norm = h.district_norm
       AND COALESCE(c.term_type, '') = COALESCE(h.term_type_effective, '')
      WHERE h.row_kind = 'ballot_line'
    ),
    clerk AS (
      SELECT NULL::BIGINT AS result_row_id, c.contest_id, 2024 AS cycle, c.office, l.state_abbr,
        c.district_norm, NULL AS fec_id_raw, NULL AS fec_id_clean, NULL AS incumbent_raw,
        COALESCE(l.candidate, l.party) AS candidate_name, NULL AS name_first, NULL AS name_last,
        l.party AS party_label,
        CASE
          WHEN l.line_kind = 'candidate' THEN 'candidate'
          WHEN l.line_kind = 'fusion_line' THEN 'fusion_line'
          WHEN upper(COALESCE(l.candidate, '')) IN ('SCATTERING', 'SCATTERED', 'WRITE-IN', 'OTHER WRITE-INS', 'OTHERS', 'ALL OTHERS', 'MISCELLANEOUS')
               OR upper(COALESCE(l.candidate, '')) LIKE 'WRITE-IN%' THEN 'scattered_writein'
          WHEN upper(COALESCE(l.candidate, '')) = 'NONE OF THESE CANDIDATES' THEN 'none_of_these'
          WHEN upper(COALESCE(l.candidate, '')) IN ('TOTAL', 'TOTAL VOTES') THEN 'published_total'
          ELSE 'ballot_accounting' END AS line_kind,
        NULL::BIGINT AS primary_votes, NULL::DOUBLE AS primary_pct,
        NULL::BIGINT AS primary_runoff_votes, NULL::DOUBLE AS primary_runoff_pct,
        l.votes AS general_votes, NULL::DOUBLE AS general_pct,
        NULL::BIGINT AS ge_runoff_votes, NULL::DOUBLE AS ge_runoff_pct,
        NULL::BIGINT AS combined_votes, NULL::DOUBLE AS combined_pct,
        NULL::BIGINT AS rcv1_votes, NULL::DOUBLE AS rcv1_pct,
        NULL::BIGINT AS rcv2_votes, NULL::DOUBLE AS rcv2_pct,
        NULL::BIGINT AS rcv3_votes, NULL::DOUBLE AS rcv3_pct,
        NULL AS primary_votes_raw, l.votes_raw AS general_votes_raw,
        NULL AS pe_winner_raw, NULL AS ge_winner_raw,
        l.trail_marker AS footnotes, NULL AS additional_footnotes,
        'statistics2024.pdf' AS source_file, NULL AS source_sheet, NULL::INTEGER AS source_row,
        l.page AS source_page, l.source_line
      FROM stg.clerk_lines l
      JOIN contests c ON c.source_kind = 'clerk_pdf' AND c.office = l.section
        AND c.state_abbr = l.state_abbr
        AND c.district_norm = (CASE WHEN l.section = 'S' THEN 'S'
             WHEN COALESCE(l.district_raw, 'AT LARGE') IN ('AT LARGE', 'SEAT') THEN '00'
             ELSE lpad(l.district_raw, 2, '0') END)
        AND COALESCE(c.term_type, '') = COALESCE(CASE WHEN l.special_note IS NOT NULL THEN 'unexpired' END, '')
      WHERE l.section IN ('S', 'H') AND l.line_kind IN ('candidate', 'fusion_line', 'pseudo')
    ),
    unioned AS (
      SELECT * FROM fec_lines UNION ALL BY NAME SELECT * FROM clerk
    )
    SELECT row_number() OVER (ORDER BY cycle, contest_id, COALESCE(source_row, source_page), candidate_name) AS ballot_line_id,
      *,
      (line_kind IN ('candidate', 'fusion_line', 'scattered_writein', 'none_of_these')) AS counts_toward_candidate_votes,
      (line_kind IN ('candidate', 'fusion_line', 'scattered_writein', 'none_of_these', 'ballot_accounting')) AS counts_toward_ballots
    FROM unioned
    """)

    # fusion attribution for clerk fusion lines: carry the candidate the line belongs to
    con.execute("""
    CREATE TEMP TABLE clerk_fusion_owner AS
    WITH cl AS (
      SELECT rowid AS rid, page, state_abbr, section, district_raw, special_note, line_kind, candidate, party, votes
      FROM stg.clerk_lines)
    SELECT f.page, f.state_abbr, f.section, f.district_raw, f.party, f.votes,
      CASE WHEN f.section = 'S' THEN 'S'
           WHEN COALESCE(f.district_raw, 'AT LARGE') IN ('AT LARGE', 'SEAT') THEN '00'
           ELSE lpad(f.district_raw, 2, '0') END AS district_norm,
      (SELECT c.candidate FROM cl c
        WHERE c.line_kind = 'candidate' AND c.rid < f.rid
        ORDER BY c.rid DESC LIMIT 1) AS owner_candidate
    FROM cl f WHERE f.line_kind = 'fusion_line'
    """)
    con.execute("""
    UPDATE ballot_lines b
    SET candidate_name = o.owner_candidate
    FROM clerk_fusion_owner o
    WHERE b.line_kind = 'fusion_line' AND b.source_page = o.page
      AND b.state_abbr = o.state_abbr AND b.party_label = o.party
      AND b.district_norm = o.district_norm AND b.general_votes = o.votes
    """)

    # ---------------- candidate_contest ----------------
    con.execute("""
    CREATE TABLE candidate_contest AS
    WITH lines AS (
      SELECT *, CASE WHEN line_kind = 'scattered_writein'
             THEN 'scattered:' || COALESCE(party_label, '') || ':' || upper(TRIM(candidate_name))
             -- key = published id AND name: published FEC IDs occasionally repeat on a
             -- different candidate's line, and write-in spelling variants are published
             -- as separate lines; neither is ever merged silently
             ELSE COALESCE(fec_id_clean, 'noid') || '|' || regexp_replace(regexp_replace(upper(TRIM(COALESCE(candidate_name, ''))), '[\\s#*]+$', ''), '\\s+', ' ', 'g') END AS cand_key
      FROM ballot_lines
      WHERE line_kind IN ('candidate', 'fusion_line', 'combined_total', 'scattered_writein', 'none_of_these')
    ),
    grp AS (
      SELECT contest_id, cycle, office, state_abbr, district_norm, cand_key,
        any_value(fec_id_clean) AS fec_cand_id,
        any_value(fec_id_raw) FILTER (WHERE fec_id_raw IS NOT NULL) AS fec_id_raw,
        MIN(CASE WHEN line_kind IN ('candidate', 'fusion_line') THEN candidate_name END) AS candidate_name,
        MIN(candidate_name) AS candidate_name_any,
        MAX(CASE WHEN line_kind = 'scattered_writein' THEN 1 ELSE 0 END) = 1 AS is_scattered,
        MAX(CASE WHEN line_kind = 'none_of_these' THEN 1 ELSE 0 END) = 1 AS is_none_of_these,
        MAX(incumbent_raw) AS incumbent_raw,
        COUNT(*) FILTER (WHERE line_kind IN ('candidate', 'fusion_line') AND general_votes IS NOT NULL) AS n_general_lines,
        COUNT(*) FILTER (WHERE line_kind IN ('candidate', 'fusion_line')) AS n_lines,
        string_agg(party_label, '/' ORDER BY general_votes DESC NULLS LAST)
            FILTER (WHERE line_kind IN ('candidate', 'fusion_line')) AS party_labels,
        MAX(party_label) FILTER (WHERE line_kind IN ('candidate', 'fusion_line')) AS party_label_any,
        SUM(general_votes) FILTER (WHERE line_kind IN ('candidate', 'fusion_line', 'scattered_writein', 'none_of_these')) AS sum_line_general_votes,
        MAX(combined_votes) AS published_combined_votes,
        COUNT(DISTINCT combined_votes) AS n_distinct_combined,
        MAX(combined_pct) AS published_combined_pct,
        MAX(general_votes) FILTER (WHERE line_kind IN ('candidate', 'scattered_writein', 'none_of_these')) AS single_line_general_votes,
        MAX(general_pct) AS general_pct_any,
        SUM(primary_votes) AS primary_votes_sum,
        MAX(primary_votes_raw) AS primary_votes_raw_any,
        SUM(ge_runoff_votes) AS ge_runoff_votes,
        MAX(ge_runoff_pct) AS ge_runoff_pct,
        MAX(rcv1_votes) AS rcv1_votes, MAX(rcv2_votes) AS rcv2_votes, MAX(rcv3_votes) AS rcv3_votes,
        bool_or(COALESCE(pe_winner_raw, '') LIKE '%W%') AS pe_winner,
        bool_or(COALESCE(ge_winner_raw, '') LIKE '%W%') AS ge_winner_flag,
        string_agg(DISTINCT footnotes, ' | ') FILTER (WHERE footnotes IS NOT NULL) AS footnotes,
        MIN(source_page) AS source_page_min, MAX(source_page) AS source_page_max
      FROM lines
      GROUP BY contest_id, cycle, office, state_abbr, district_norm, cand_key
    ),
    resolved AS (
      SELECT *,
        CASE
          WHEN published_combined_votes IS NOT NULL THEN published_combined_votes
          WHEN n_general_lines > 1 AND cycle = 2024 THEN sum_line_general_votes
          WHEN n_general_lines > 1 THEN NULL
          ELSE single_line_general_votes END AS general_votes_total,
        CASE
          WHEN published_combined_votes IS NOT NULL THEN 'published_combined'
          WHEN n_general_lines > 1 AND cycle = 2024 THEN 'sum_of_lines'
          WHEN n_general_lines > 1 THEN 'unresolved_multiline'
          ELSE 'single_line' END AS total_method
      FROM grp)
    SELECT row_number() OVER (ORDER BY contest_id, cand_key) AS candidate_contest_id,
      contest_id, cycle, office, state_abbr, district_norm,
      COALESCE(candidate_name, candidate_name_any) AS candidate_name,
      cand_key, fec_cand_id, fec_id_raw,
      CASE WHEN is_scattered THEN 'scattered_writein'
           WHEN is_none_of_these THEN 'none_of_these' ELSE 'named' END AS candidate_kind,
      incumbent_raw IS NOT NULL AND incumbent_raw <> '' AS is_incumbent_marked,
      party_labels, party_label_any, n_lines, n_general_lines,
      general_votes_total, total_method, published_combined_votes, published_combined_pct,
      n_distinct_combined, sum_line_general_votes, general_pct_any AS general_pct_published,
      primary_votes_sum, primary_votes_raw_any, ge_runoff_votes, ge_runoff_pct,
      rcv1_votes, rcv2_votes, rcv3_votes,
      pe_winner, ge_winner_flag, footnotes, source_page_min, source_page_max
    FROM resolved
    """)

    # winners: FEC cycles use the published GE winner flag; Clerk 2024 derives from
    # final-stage totals (printed figures are already final-round for ME-02 RCV).
    con.execute("""
    CREATE TEMP TABLE winner_2024 AS
    SELECT contest_id, candidate_contest_id
    FROM (
      SELECT cc.contest_id, cc.candidate_contest_id,
        row_number() OVER (PARTITION BY cc.contest_id ORDER BY cc.general_votes_total DESC NULLS LAST) AS rk
      FROM candidate_contest cc
      WHERE cc.cycle = 2024 AND cc.candidate_kind = 'named')
    WHERE rk = 1
    """)
    con.execute("""
    ALTER TABLE candidate_contest ADD COLUMN is_winner BOOLEAN;
    """)
    con.execute("""
    UPDATE candidate_contest SET is_winner =
      CASE WHEN cycle = 2024 THEN candidate_contest_id IN (SELECT candidate_contest_id FROM winner_2024)
           ELSE ge_winner_flag END
    """)
    con.execute("""
    ALTER TABLE candidate_contest ADD COLUMN winning_stage VARCHAR;
    UPDATE candidate_contest cc SET winning_stage =
      CASE WHEN NOT is_winner THEN NULL
           WHEN ge_runoff_votes IS NOT NULL THEN 'general_runoff'
           WHEN rcv3_votes IS NOT NULL THEN 'rcv_round_3'
           WHEN rcv2_votes IS NOT NULL THEN 'rcv_round_2'
           WHEN cycle = 2024 AND state_abbr = 'ME' AND district_norm = '02' AND office = 'H' THEN 'rcv_final_as_printed'
           ELSE 'general' END
    """)

    # vote share: denominator = contest candidate votes of the same (general first-count) stage
    con.execute("""
    CREATE TEMP TABLE contest_cand_votes AS
    SELECT contest_id,
      SUM(general_votes) FILTER (WHERE counts_toward_candidate_votes AND line_kind <> 'combined_total') AS contest_candidate_votes,
      SUM(ge_runoff_votes) FILTER (WHERE counts_toward_candidate_votes AND line_kind <> 'combined_total') AS contest_runoff_votes
    FROM ballot_lines GROUP BY contest_id
    """)
    con.execute("""
    ALTER TABLE candidate_contest ADD COLUMN contest_candidate_votes BIGINT;
    ALTER TABLE candidate_contest ADD COLUMN vote_share_general DOUBLE;
    ALTER TABLE candidate_contest ADD COLUMN vote_share_runoff DOUBLE;
    """)
    con.execute("""
    UPDATE candidate_contest cc
    SET contest_candidate_votes = v.contest_candidate_votes,
        vote_share_general = CASE WHEN v.contest_candidate_votes > 0
            THEN cc.general_votes_total / CAST(v.contest_candidate_votes AS DOUBLE) END,
        vote_share_runoff = CASE WHEN v.contest_runoff_votes > 0
            THEN cc.ge_runoff_votes / CAST(v.contest_runoff_votes AS DOUBLE) END
    FROM contest_cand_votes v WHERE v.contest_id = cc.contest_id
    """)

    # ---------------- contest_totals ----------------
    con.execute("""
    CREATE TABLE contest_totals AS
    SELECT 'fec_workbook' AS source_kind, h.cycle, h.workbook AS source_file, h.sheet AS source_sheet,
      h.sheet_row AS source_row, NULL::INTEGER AS source_page,
      h.state_abbr_norm AS state_abbr, h.district_norm, h.term_type,
      CASE WHEN h.row_kind = 'labeled_total' THEN TRIM(h.total_votes_raw, ' :')
           WHEN h.row_kind = 'party_subtotal' THEN 'Unlabeled party subtotal'
           ELSE 'Unlabeled contest subtotal' END AS total_label,
      h.party_raw AS party_label,
      h.primary_votes, h.primary_runoff_votes, h.general_votes, h.ge_runoff_votes,
      NULL::BIGINT AS published_total
    FROM house_senate_results h
    WHERE h.row_kind IN ('labeled_total', 'party_subtotal', 'contest_subtotal')
    UNION ALL BY NAME
    SELECT 'clerk_recap' AS source_kind, 2024 AS cycle, 'statistics2024.pdf' AS source_file,
      r.context AS source_sheet, NULL AS source_row, r.page AS source_page,
      NULL AS state_abbr, NULL AS district_norm, NULL AS term_type,
      r.row_label AS total_label, NULL AS party_label,
      NULL::BIGINT AS primary_votes, NULL::BIGINT AS primary_runoff_votes,
      NULL::BIGINT AS general_votes, NULL::BIGINT AS ge_runoff_votes,
      r.last_num AS published_total
    FROM stg.clerk_recap_rows r WHERE r.context LIKE 'recap:%'
    """)

    # ---------------- clerk raw tables ----------------
    con.execute("""CREATE TABLE clerk_2024_lines AS
      SELECT row_number() OVER (ORDER BY page, rowid) AS line_id, * FROM stg.clerk_lines""")
    con.execute("""CREATE TABLE clerk_2024_recap AS
      SELECT row_number() OVER (ORDER BY page, rowid) AS recap_row_id, * FROM stg.clerk_recap_rows""")

    # ---------------- president ----------------
    con.execute("""
    CREATE TABLE president_state_results AS
    WITH p1620 AS (
      SELECT cycle, workbook AS source_file, sheet AS source_sheet, sheet_row AS source_row,
        state_abbr, state_name, fec_id_raw,
        CASE WHEN regexp_matches(TRIM(COALESCE(fec_id_raw, '')), '^P[0-9A-Z]{8}$') THEN TRIM(fec_id_raw) END AS fec_cand_id,
        name_combined AS candidate_name, name_first, name_last, party_raw AS party_label,
        TRY_CAST(REPLACE(general_votes_raw, ',', '') AS BIGINT) AS general_votes,
        TRY_CAST(general_pct_raw AS DOUBLE) AS general_pct,
        TRY_CAST(REPLACE(combined_votes_raw, ',', '') AS BIGINT) AS combined_party_votes,
        TRY_CAST(combined_pct_raw AS DOUBLE) AS combined_party_pct,
        winner_raw, TRY_CAST(REPLACE(electoral_votes_raw, ',', '') AS BIGINT) AS electoral_votes,
        footnotes, (upper(COALESCE(party_raw, '')) = 'W') AS is_writein_votes,
        (name_combined IS NULL AND party_raw IS NULL) AS is_state_total_row,
        TRY_CAST(REPLACE(total_votes_raw, ',', '') AS BIGINT) AS state_total_votes,
        ge_date_raw
      FROM stg.pres_rows
      WHERE state_abbr IS NOT NULL
    ),
    c24 AS (
      SELECT sheet_row, MAX(CASE WHEN col_label = 'STATE' THEN value END) AS state_abbr,
        MAX(CASE WHEN col_label = 'ELECTORAL VOTES' THEN value END) AS ev_total,
        MAX(CASE WHEN col_label = 'ELECTORAL VOTE: TRUMP (R)' THEN value END) AS ev_trump,
        MAX(CASE WHEN col_label = 'ELECTORAL VOTE: HARRIS (D)' THEN value END) AS ev_harris
      FROM stg.pres24_cells GROUP BY sheet_row
    ),
    p24 AS (
      SELECT 2024 AS cycle, '2024presgeresults.xlsx' AS source_file, c.sheet AS source_sheet,
        c.sheet_row AS source_row, s.state_abbr, NULL AS state_name, NULL AS fec_id_raw,
        NULL AS fec_cand_id, c.col_label AS candidate_name, NULL AS name_first,
        c.col_label AS name_last,
        CASE c.col_label WHEN 'TRUMP' THEN 'R' WHEN 'HARRIS' THEN 'D' END AS party_label,
        TRY_CAST(REPLACE(c.value, ',', '') AS BIGINT) AS general_votes,
        NULL::DOUBLE AS general_pct, NULL::BIGINT AS combined_party_votes,
        NULL::DOUBLE AS combined_party_pct,
        CASE WHEN c.col_label = 'TRUMP' AND TRY_CAST(s.ev_trump AS BIGINT) > 0 THEN 'W'
             WHEN c.col_label = 'HARRIS' AND TRY_CAST(s.ev_harris AS BIGINT) > 0 THEN 'W' END AS winner_raw,
        CASE WHEN c.col_label = 'TRUMP' THEN TRY_CAST(s.ev_trump AS BIGINT)
             WHEN c.col_label = 'HARRIS' THEN TRY_CAST(s.ev_harris AS BIGINT) END AS electoral_votes,
        NULL AS footnotes, c.is_italic AS is_writein_votes, FALSE AS is_state_total_row,
        NULL::BIGINT AS state_total_votes, '11/05/2024' AS ge_date_raw
      FROM stg.pres24_cells c
      JOIN c24 s USING (sheet_row)
      WHERE c.sheet_row BETWEEN 2 AND 53 AND s.state_abbr IS NOT NULL
        AND c.col_label NOT IN ('STATE', 'ELECTORAL VOTES', 'ELECTORAL VOTE: TRUMP (R)', 'ELECTORAL VOTE: HARRIS (D)', 'TOTAL VOTES')
        AND c.col_label IS NOT NULL
    ),
    p24_tot AS (
      SELECT 2024 AS cycle, '2024presgeresults.xlsx' AS source_file, c.sheet AS source_sheet,
        c.sheet_row AS source_row, s.state_abbr, NULL AS state_name, NULL AS fec_id_raw, NULL AS fec_cand_id,
        NULL AS candidate_name, NULL AS name_first, NULL AS name_last, NULL AS party_label,
        NULL::BIGINT AS general_votes, NULL::DOUBLE AS general_pct,
        NULL::BIGINT AS combined_party_votes, NULL::DOUBLE AS combined_party_pct, NULL AS winner_raw,
        TRY_CAST(REPLACE(s.ev_total, ',', '') AS BIGINT) AS electoral_votes,
        NULL AS footnotes, FALSE AS is_writein_votes, TRUE AS is_state_total_row,
        TRY_CAST(REPLACE(c.value, ',', '') AS BIGINT) AS state_total_votes, '11/05/2024' AS ge_date_raw
      FROM stg.pres24_cells c JOIN c24 s USING (sheet_row)
      WHERE c.sheet_row BETWEEN 2 AND 53 AND c.col_label = 'TOTAL VOTES'
    )
    SELECT row_number() OVER (ORDER BY cycle, state_abbr, source_row) AS pres_result_id, *
    FROM (SELECT * FROM p1620 UNION ALL BY NAME SELECT * FROM p24 UNION ALL BY NAME SELECT * FROM p24_tot)
    """)
    con.execute("""
    ALTER TABLE president_state_results ADD COLUMN is_national_row BOOLEAN;
    """)
    con.execute("""
    UPDATE president_state_results SET is_national_row = (upper(COALESCE(state_abbr, '')) LIKE 'TOTAL%')
    """)
    # 2016 per-candidate electoral votes come from the workbook's Table 2
    con.execute("""
    UPDATE president_state_results p
    SET electoral_votes = TRY_CAST(regexp_replace(
          CASE WHEN p.name_last = 'Trump' THEN e.ev_trump_raw ELSE e.ev_clinton_raw END, '[^0-9]', '', 'g') AS BIGINT)
    FROM stg.pres16_ev e
    WHERE p.cycle = 2016 AND e.state_abbr = p.state_abbr AND e.state_abbr <> 'TOTAL'
      AND ((p.name_last = 'Trump' AND p.party_label IN ('R', 'REP')) OR (p.name_last = 'Clinton' AND p.party_label IN ('D', 'DEM', 'DFL')))
    """)

    con.execute("""CREATE TABLE president_2024_cells AS
      SELECT row_number() OVER (ORDER BY sheet_row, sheet_col) AS cell_id, * FROM stg.pres24_cells""")

    # ---------------- reference tables ----------------
    con.execute("CREATE TABLE party_labels AS SELECT * FROM stg.party_labels_raw")
    con.execute("CREATE TABLE workbook_notes AS SELECT * FROM stg.workbook_notes")
    con.execute("""CREATE TABLE ge_summary_official AS
      SELECT cycle, workbook, sheet, sheet_row, state_abbr, measure,
             value AS value_raw, TRY_CAST(REPLACE(value, ',', '') AS BIGINT) AS value
      FROM stg.ge_summary_raw""")
    con.execute("CREATE TABLE ballot_candidates_2024 AS SELECT * FROM stg.gecands24")
    con.execute("CREATE TABLE fec_candidates_snapshot AS SELECT * FROM stg.fec_candidates_snapshot")
    con.execute("""
    CREATE TABLE candidate_committees AS
    SELECT l.*,
      CASE l.CMTE_DSGN WHEN 'P' THEN 'principal campaign committee'
        WHEN 'A' THEN 'authorized by a candidate' WHEN 'J' THEN 'joint fundraising committee'
        WHEN 'U' THEN 'unauthorized' WHEN 'B' THEN 'lobbyist/registrant PAC'
        WHEN 'D' THEN 'leadership PAC' ELSE l.CMTE_DSGN END AS designation_label,
      (l.CMTE_DSGN = 'P') AS is_principal,
      (TRY_CAST(l.FEC_ELECTION_YR AS INTEGER) = l.cycle) AS fec_election_yr_matches_cycle,
      (c.CAND_PCC IS NOT NULL AND c.CAND_PCC = l.CMTE_ID) AS is_candidates_pcc
    FROM stg.fec_links_snapshot l
    LEFT JOIN stg.fec_candidates_snapshot c ON c.CAND_ID = l.CAND_ID AND c.cycle = l.cycle
    """)

    # ---------------- finance ----------------
    con.execute("""CREATE TABLE finance_weball AS
      SELECT *, TRY_CAST(try_strptime(CVG_END_DT, '%m/%d/%Y') AS DATE) AS cvg_end_date FROM stg.fin_weball""")
    con.execute("""CREATE TABLE finance_webl AS
      SELECT *, TRY_CAST(try_strptime(CVG_END_DT, '%m/%d/%Y') AS DATE) AS cvg_end_date FROM stg.fin_webl""")
    con.execute("""CREATE TABLE finance_candidate_summary AS
      SELECT * EXCLUDE (Cand_Street_1, Cand_Street_2),
        TRY_CAST(try_strptime(Coverage_Start_Date, '%m/%d/%Y') AS DATE) AS coverage_start_dt,
        TRY_CAST(try_strptime(Coverage_End_Date, '%m/%d/%Y') AS DATE) AS coverage_end_dt,
        TRY_CAST(Total_Receipt AS DECIMAL(16,2)) AS total_receipt_amt,
        TRY_CAST(Total_Disbursement AS DECIMAL(16,2)) AS total_disbursement_amt,
        TRY_CAST(Cash_On_Hand_COP AS DECIMAL(16,2)) AS cash_on_hand_cop_amt,
        TRY_CAST(Debt_Owed_By_Committee AS DECIMAL(16,2)) AS debt_owed_by_committee_amt,
        TRY_CAST(Individual_Itemized_Contribution AS DECIMAL(16,2)) AS individual_itemized_amt,
        TRY_CAST(Individual_Unitemized_Contribution AS DECIMAL(16,2)) AS individual_unitemized_amt
      FROM stg.fin_candidate_summary""")

    con.execute("""CREATE TABLE ie_candidate_summary AS
      SELECT cycle, cand_id, sup_opp,
        CASE sup_opp WHEN 'S' THEN 'support' WHEN 'O' THEN 'oppose' ELSE sup_opp END AS sup_opp_label,
        ele_type, cand_name, n_records, total_amount, n_spending_committees,
        first_exp_date, last_exp_date
      FROM stg.ie_cand_cycle""")

    # ---------------- bridge ----------------
    con.execute("""
    CREATE MACRO letters_of(x) AS regexp_replace(strip_accents(upper(COALESCE(x, ''))), '[^A-Z]', '', 'g');
    """)
    con.execute("""
    CREATE MACRO names_consistent(res_name, fec_name) AS (
      WITH t AS (SELECT
        letters_of(regexp_extract(res_name, '^([^,]+)')) r_first_tok,
        letters_of(regexp_extract(res_name, '([^ ,]+)\\s*$')) r_last_word,
        letters_of(regexp_extract(fec_name, '^([^,]+)')) f_first_tok,
        letters_of(regexp_extract(fec_name, '([^ ,]+)\\s*$')) f_last_word,
        letters_of(res_name) r_full, letters_of(fec_name) f_full)
      SELECT (length(r_first_tok) >= 3 AND position(r_first_tok IN f_full) > 0)
          OR (length(r_last_word) >= 3 AND position(r_last_word IN f_full) > 0)
          OR (length(f_first_tok) >= 3 AND position(f_first_tok IN r_full) > 0)
          OR (length(f_last_word) >= 3 AND position(f_last_word IN r_full) > 0)
          OR (r_first_tok <> '' AND r_first_tok = f_first_tok)
      FROM t);
    """)
    con.execute("""
    CREATE TEMP TABLE bridge_24_ballot AS
    -- Clerk 2024 candidates to the FEC ballot-candidate list: contest + name, never name alone
    WITH clerk_cand AS (
      SELECT cc.candidate_contest_id, cc.contest_id, cc.state_abbr, cc.office, cc.district_norm,
        c.term_type, cc.candidate_name,
        upper(TRIM(regexp_extract(cc.candidate_name, '([^ ]+)$'))) AS last_word,
        upper(TRIM(cc.candidate_name)) AS full_up
      FROM candidate_contest cc JOIN contests c USING (contest_id)
      WHERE cc.cycle = 2024 AND cc.candidate_kind = 'named'
    ),
    ball_ids AS (
      SELECT g.sheet, g.sheet_row, u.id AS fec_id_one, u.ord
      FROM stg.gecands24 g,
        LATERAL unnest(regexp_extract_all(upper(COALESCE(g.fec_id, '')), '[HSP][0-9][A-Z]{2}[0-9]{5}'))
          WITH ORDINALITY AS u(id, ord)
      WHERE g.fec_id IS NOT NULL),
    ball_pick AS (
      SELECT sheet, sheet_row, fec_id_one FROM (
        SELECT bi.*, row_number() OVER (PARTITION BY bi.sheet, bi.sheet_row
          ORDER BY (s.cycle IS NOT NULL) DESC, bi.ord) rk
        FROM ball_ids bi LEFT JOIN (SELECT DISTINCT CAND_ID, cycle FROM stg.fec_candidates_snapshot WHERE cycle = 2024) s
          ON s.CAND_ID = bi.fec_id_one)
      WHERE rk = 1),
    ball AS (
      SELECT g.* REPLACE (bp.fec_id_one AS fec_id), upper(TRIM(COALESCE(g.name_last, ''))) AS bl_last,
        CASE WHEN g.district_raw IN ('S', 'S-Full Term') THEN 'S'
             WHEN upper(g.district_raw) LIKE 'S-UNEXPIRED%' THEN 'S'
             WHEN g.district_raw IS NULL THEN NULL
             WHEN regexp_matches(TRIM(g.district_raw), '^[0-9]+$') THEN lpad(TRIM(g.district_raw), 2, '0')
             ELSE TRIM(upper(g.district_raw)) END AS bl_district,
        CASE WHEN upper(g.district_raw) LIKE 'S-UNEXPIRED%' THEN 'unexpired'
             WHEN upper(g.sheet) LIKE '%SPEC%' AND g.district_raw LIKE 'S%' THEN 'unexpired' END AS bl_term
      FROM stg.gecands24 g JOIN ball_pick bp USING (sheet, sheet_row)
    ),
    pairs AS (
      SELECT k.candidate_contest_id, b.fec_id, b.name_combined AS ballot_name, b.party AS ballot_party,
        (k.last_word = b.bl_last OR k.full_up LIKE '%' || b.bl_last || '%') AS name_hit
      FROM clerk_cand k
      JOIN ball b ON b.state_abbr = k.state_abbr
        AND ((k.office = 'S' AND b.bl_district = 'S' AND COALESCE(k.term_type, '') = COALESCE(b.bl_term, ''))
             OR (k.office = 'H' AND b.bl_district = k.district_norm))
      WHERE (k.last_word = b.bl_last OR k.full_up LIKE '%' || b.bl_last || '%') AND b.bl_last <> ''
    ),
    uniq AS (
      SELECT candidate_contest_id,
        CASE WHEN COUNT(DISTINCT fec_id) = 1 THEN MAX(fec_id) END AS fec_id,
        MAX(ballot_name) AS ballot_name, MAX(ballot_party) AS ballot_party,
        COUNT(DISTINCT fec_id) AS n_candidates_matched
      FROM pairs GROUP BY candidate_contest_id)
    SELECT * FROM uniq
    """)
    con.execute("""
    CREATE TABLE fec_candidate_bridge AS
    WITH base AS (
      SELECT cc.candidate_contest_id, cc.contest_id, cc.cycle, cc.office, cc.state_abbr,
        cc.district_norm, cc.candidate_name, cc.candidate_kind,
        cc.fec_cand_id AS workbook_fec_id, cc.fec_id_raw AS workbook_fec_id_raw,
        b24.fec_id AS ballot_list_fec_id, b24.ballot_name AS ballot_list_name,
        b24.ballot_party AS ballot_list_party, b24.n_candidates_matched,
        COALESCE(cc.fec_cand_id, b24.fec_id) AS result_fec_id,
        CASE WHEN cc.fec_cand_id IS NOT NULL THEN 'published_in_results_workbook'
             WHEN b24.fec_id IS NOT NULL THEN 'fec_ballot_list_contest_and_name'
             WHEN cc.fec_id_raw IS NOT NULL AND TRIM(cc.fec_id_raw) NOT IN ('n/a', '') THEN 'published_id_malformed'
             ELSE 'none' END AS id_source
      FROM candidate_contest cc
      LEFT JOIN bridge_24_ballot b24 USING (candidate_contest_id)
    )
    SELECT b.*, s.CAND_ID AS matched_cand_id, s.CAND_NAME AS fec_cand_name,
      s.CAND_PTY_AFFILIATION AS fec_party, s.CAND_ELECTION_YR AS fec_cand_election_yr,
      s.CAND_OFFICE AS fec_office, s.CAND_OFFICE_ST AS fec_office_st,
      s.CAND_OFFICE_DISTRICT AS fec_office_district, s.CAND_PCC AS fec_pcc,
      (s.CAND_ID IS NOT NULL) AS found_in_fec_candidates,
      s.cycle AS matched_snapshot_cycle,
      CASE WHEN s.CAND_ID IS NULL THEN NULL
           WHEN s.cycle = b.cycle THEN 'same_cycle'
           WHEN s.CAND_ELECTION_YR = b.cycle THEN 'cand_election_yr_matches'
           ELSE 'other_cycle_only' END AS cycle_match_kind,
      CASE WHEN s.CAND_ID IS NULL THEN NULL
           ELSE names_consistent(b.candidate_name, s.CAND_NAME) END AS last_name_consistent,
      CASE WHEN s.CAND_ID IS NULL THEN NULL ELSE (s.CAND_OFFICE = b.office) END AS office_consistent,
      CASE WHEN s.CAND_ID IS NULL THEN NULL ELSE (s.CAND_OFFICE_ST = b.state_abbr) END AS state_consistent,
      CASE WHEN s.CAND_ID IS NULL OR b.office <> 'H' THEN NULL
           ELSE (lpad(COALESCE(s.CAND_OFFICE_DISTRICT, ''), 2, '0') = b.district_norm) END AS district_consistent,
      CASE
        WHEN b.candidate_kind <> 'named' THEN 'not_applicable_write_in_group'
        WHEN b.result_fec_id IS NULL AND b.id_source = 'published_id_malformed' THEN 'published_id_malformed'
        WHEN b.result_fec_id IS NULL AND b.n_candidates_matched > 1 THEN 'ambiguous_ballot_list_match'
        WHEN b.result_fec_id IS NULL THEN 'no_id'
        WHEN s.CAND_ID IS NULL THEN 'id_not_in_fec_candidates'
        WHEN s.cycle <> b.cycle AND s.CAND_ELECTION_YR <> b.cycle THEN 'matched_other_cycle_only'
        WHEN s.CAND_OFFICE = b.office AND s.CAND_OFFICE_ST = b.state_abbr
             AND (b.office <> 'H' OR lpad(COALESCE(s.CAND_OFFICE_DISTRICT, ''), 2, '0') = b.district_norm)
          THEN CASE WHEN names_consistent(b.candidate_name, s.CAND_NAME)
                    THEN 'matched' ELSE 'matched_name_mismatch' END
        ELSE 'matched_geo_mismatch' END AS match_status
    FROM base b
    LEFT JOIN (
      SELECT * FROM (
        SELECT s0.*, b0.candidate_contest_id AS _cc,
          row_number() OVER (PARTITION BY b0.candidate_contest_id
            ORDER BY (s0.cycle = b0.cycle) DESC, (s0.CAND_ELECTION_YR = b0.cycle) DESC,
                     abs(s0.cycle - b0.cycle), s0.cycle DESC) rk
        FROM base b0 JOIN stg.fec_candidates_snapshot s0 ON s0.CAND_ID = b0.result_fec_id)
      WHERE rk = 1) s ON s._cc = b.candidate_contest_id
    """)

    # ---------------- views ----------------
    con.execute("""
    CREATE VIEW v_general_candidate_results AS
    SELECT c.cycle, c.office, c.state_abbr, c.district_norm, c.is_special, c.special_kind,
      c.senate_class, c.general_election_date, c.ge_runoff_date, c.boundary_census,
      c.is_canonical, c.election_key,
      cc.candidate_contest_id, cc.candidate_name, cc.candidate_kind, cc.party_labels,
      cc.is_incumbent_marked, cc.general_votes_total, cc.total_method, cc.vote_share_general,
      cc.ge_runoff_votes, cc.vote_share_runoff, cc.rcv1_votes, cc.rcv2_votes, cc.rcv3_votes,
      cc.is_winner, cc.winning_stage, cc.contest_candidate_votes, cc.fec_cand_id,
      b.result_fec_id, b.match_status
    FROM candidate_contest cc
    JOIN contests c USING (contest_id)
    LEFT JOIN fec_candidate_bridge b USING (candidate_contest_id)
    """)
    con.execute("""
    CREATE VIEW v_contest_winners AS
    SELECT c.contest_id, c.election_key, c.cycle, c.office, c.state_abbr, c.district_norm,
      c.is_special, c.is_canonical, cc.candidate_contest_id, cc.candidate_name, cc.party_labels,
      cc.general_votes_total, cc.vote_share_general, cc.winning_stage, cc.ge_runoff_votes
    FROM contests c
    JOIN candidate_contest cc ON cc.contest_id = c.contest_id AND cc.is_winner
    """)
    con.execute("""
    CREATE VIEW v_candidate_finance AS
    -- one row per candidate-contest; finance joined on (FEC id, cycle); weball is one row
    -- per campaign per cycle, so candidate dollars are never duplicated across party lines
    SELECT b.candidate_contest_id, b.cycle, b.office, b.state_abbr, b.district_norm,
      b.candidate_name, b.result_fec_id, b.match_status,
      w.TTL_RECEIPTS AS total_receipts, w.TTL_DISB AS total_disbursements,
      w.COH_COP AS cash_close_of_period, w.DEBTS_OWED_BY AS debts_owed_by,
      w.TTL_INDIV_CONTRIB AS total_individual_contributions, w.cvg_end_date AS coverage_end_date,
      cs.coverage_start_dt AS coverage_start_date, cs.total_receipt_amt AS web_total_receipt,
      (w.CAND_ID IS NOT NULL) AS has_weball_row, (cs.Cand_Id IS NOT NULL) AS has_summary_row
    FROM fec_candidate_bridge b
    LEFT JOIN finance_weball w ON w.CAND_ID = b.result_fec_id AND w.cycle = b.cycle
    LEFT JOIN finance_candidate_summary cs ON cs.Cand_Id = b.result_fec_id AND cs.cycle = b.cycle
    """)
    con.execute("""
    CREATE VIEW v_house_state_party_cycle AS
    -- general-election House votes by state, cycle and (first-listed) party label,
    -- candidate lines only, combined-total lines excluded, regular canonical contests
    SELECT c.cycle, c.state_abbr, bl.party_label, SUM(bl.general_votes) AS general_votes,
      COUNT(*) AS n_lines
    FROM ballot_lines bl JOIN contests c USING (contest_id)
    WHERE c.office = 'H' AND c.is_canonical AND NOT c.is_special
      AND bl.counts_toward_candidate_votes AND bl.general_votes IS NOT NULL
    GROUP BY 1, 2, 3
    """)

    con.execute("DETACH stg")
    return con


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data-dir', default=os.path.join(HERE, 'data'))
    ap.add_argument('--out', default=os.path.join(HERE, 'federal_election_returns.duckdb'))
    ap.add_argument('--retrieved-utc', default='2026-12-22 19:00:00')
    ap.add_argument('--skip-metadata', action='store_true')
    args = ap.parse_args()

    t0 = time.time()
    con = build(args.data_dir, args.out, args.retrieved_utc)

    if not args.skip_metadata:
        ensure_metadata(con, descriptions=TABLE_DESCRIPTIONS,
                        source_url='https://www.fec.gov/introduction-campaign-finance/election-results-and-voting-information/',
                        license='Public domain (U.S. government works: FEC and Clerk of the U.S. House)')
        build_columns_table(con, join_hints=JOIN_HINTS)
        export_dictionary(con, os.path.join(HERE, 'DICTIONARY.md'), intro=[
            'Source: [FEC Election Results and Voting Information](https://www.fec.gov/introduction-campaign-finance/election-results-and-voting-information/), ',
            '[Clerk of the U.S. House, Statistics of the Presidential and Congressional Election of November 5, 2024](https://clerk.house.gov/member_info/electionInfo/2024/statistics2024.pdf), ',
            'FEC bulk candidate summary files (weball/webl/candidate_summary), and the pinned Datapond `fec` database for the ID bridge.',
        ], style='registry')

    os.makedirs(os.path.join(HERE, 'evidence'), exist_ok=True)
    ck = run_validation(con, os.path.join(HERE, 'evidence', 'validation.json'))
    receipt = detect_build_provenance(command=' '.join(sys.argv))
    os.makedirs(os.path.join(HERE, 'evidence'), exist_ok=True)
    with open(os.path.join(HERE, 'evidence', 'build-receipt.json'), 'w') as f:
        json.dump(receipt, f, indent=1)
    print(json.dumps({'built_seconds': round(time.time() - t0, 1)}, indent=1))
    for t, n in con.execute("SELECT table_name, estimated_size FROM duckdb_tables() ORDER BY table_name").fetchall():
        print(f"  {t}: {n}")
    con.close()
    ck.exit_if_failed()


# ---------------------------------------------------------------- validation
EXPECTED_CANONICAL = {  # (cycle, office, is_special) -> contests
    (2016, 'H', False): 441, (2016, 'H', True): 3, (2016, 'S', False): 34,
    (2018, 'H', False): 440, (2018, 'H', True): 5, (2018, 'S', False): 33, (2018, 'S', True): 2,
    (2020, 'H', False): 441, (2020, 'H', True): 14, (2020, 'S', False): 33, (2020, 'S', True): 2,
    (2022, 'H', False): 440, (2022, 'H', True): 11, (2022, 'S', False): 34, (2022, 'S', True): 2,
    (2024, 'H', False): 441, (2024, 'S', False): 33, (2024, 'S', True): 2,
}
NO_WINNER_EXCEPTIONS = {
    (2018, 'NC', '09', None): 'results voided; 2019 new election held (separate contest)',
    (2022, 'IN', '02', 'full'): 'FEC workbook prints the GE winner indicator only on the unexpired-term listing',
}


def run_validation(con, out_json):
    ck = Checker('federal-election-returns acceptance')
    results = {}

    got = dict(((c, o, s), n) for c, o, s, n in con.execute(
        "SELECT cycle, office, is_special, COUNT(*) FROM contests WHERE is_canonical GROUP BY 1,2,3").fetchall())
    ck.check('canonical contest counts match the published universe', got == EXPECTED_CANONICAL)
    results['canonical_contest_counts'] = {f"{k}": v for k, v in sorted(got.items())}

    bad_winner = con.execute("""
      SELECT c.cycle, c.state_abbr, c.district_norm, c.term_type,
             COUNT(*) FILTER (WHERE cc.is_winner) w
      FROM contests c LEFT JOIN candidate_contest cc USING (contest_id)
      WHERE c.is_canonical GROUP BY 1,2,3,4, c.contest_id
      HAVING COUNT(*) FILTER (WHERE cc.is_winner) <> 1""").fetchall()
    unexpected = [r for r in bad_winner if (r[0], r[1], r[2], r[3]) not in NO_WINNER_EXCEPTIONS or r[4] != 0]
    ck.check('exactly one winner per canonical contest (2 documented exceptions)', not unexpected)
    results['winner_exceptions'] = [list(r) for r in bad_winner]

    # candidate sums vs published state totals and summary tabs (runoff votes included there)
    mism = con.execute("""
      WITH cand AS (
        SELECT h.cycle, h.chamber, h.state_abbr_norm s,
               SUM(h.general_votes) + COALESCE(SUM(h.ge_runoff_votes), 0) v
        FROM house_senate_results h
        WHERE h.sheet_kind = 'regular' AND h.row_kind = 'ballot_line' AND NOT h.is_combined_total_line
        GROUP BY 1,2,3),
      summ AS (
        SELECT cycle, state_abbr s, CASE WHEN measure = 'U.S. Senate Vote' THEN 'S' ELSE 'H' END chamber, value
        FROM ge_summary_official WHERE measure IN ('U.S. Senate Vote', 'U.S. House Vote') AND state_abbr <> 'TOTAL')
      SELECT COUNT(*) FROM summ LEFT JOIN cand USING (cycle, chamber, s)
      WHERE COALESCE(summ.value, 0) IS DISTINCT FROM COALESCE(cand.v, 0)""").fetchone()[0]
    ck.check('state sums equal the workbook summary tabs (incl. GE-runoff votes), all cycles/chambers', mism == 0)
    results['summary_tab_mismatches'] = mism

    mism2 = con.execute("""
      WITH cand AS (
        SELECT cycle, chamber, state_abbr_norm s, SUM(general_votes) v FROM house_senate_results
        WHERE sheet_kind = 'regular' AND row_kind = 'ballot_line' AND NOT is_combined_total_line GROUP BY 1,2,3),
      tot AS (
        SELECT cycle, chamber, state_abbr_norm s, SUM(general_votes) v FROM house_senate_results
        WHERE sheet_kind = 'regular' AND total_votes_raw = 'Total State Votes:' GROUP BY 1,2,3)
      SELECT COUNT(*) FROM cand JOIN tot USING (cycle, chamber, s) WHERE cand.v IS DISTINCT FROM tot.v""").fetchone()[0]
    ck.check('state sums equal the sheets\' own Total State Votes rows', mism2 == 0)

    mism3 = con.execute("""
      WITH cand AS (
        SELECT cycle, chamber, state_abbr_norm s, district_norm d, term_type_effective t, SUM(general_votes) v
        FROM house_senate_results WHERE sheet_kind = 'regular' AND row_kind = 'ballot_line'
          AND NOT is_combined_total_line AND chamber = 'H' GROUP BY 1,2,3,4,5),
      tot AS (
        SELECT cycle, chamber, state_abbr_norm s, district_norm d, term_type_effective t, SUM(general_votes) v
        FROM house_senate_results WHERE sheet_kind = 'regular'
          AND total_votes_raw LIKE '%District Votes:' AND chamber = 'H' GROUP BY 1,2,3,4,5)
      SELECT COUNT(*) FROM cand JOIN tot USING (cycle, chamber, s, d, t)
      WHERE cand.v IS DISTINCT FROM tot.v""").fetchone()[0]
    ck.check('district sums equal the sheets\' District Votes rows (where published)', mism3 == 0)

    dup_cmb = con.execute(
        "SELECT COUNT(*) FROM candidate_contest WHERE n_distinct_combined > 1").fetchone()[0]
    unres = con.execute(
        "SELECT COUNT(*) FROM candidate_contest WHERE total_method = 'unresolved_multiline'").fetchone()[0]
    ck.check('combined-party totals unique per candidate; no unresolved multi-line totals', dup_cmb == 0 and unres == 0)

    # Clerk line parse vs independent recap-table extraction
    clerk = con.execute("""
      WITH lines AS (
        SELECT l.state_abbr, l.section,
          CASE WHEN l.section = 'S' THEN 'S'
               WHEN COALESCE(l.district_raw, 'AT LARGE') IN ('AT LARGE', 'SEAT') THEN '00'
               ELSE lpad(l.district_raw, 2, '0') END d,
          SUM(l.votes) FILTER (WHERE upper(COALESCE(l.candidate, '')) NOT IN ('TOTAL', 'TOTAL VOTES')) v,
          MAX(l.votes) FILTER (WHERE upper(COALESCE(l.candidate, '')) IN ('TOTAL', 'TOTAL VOTES')) published_total
        FROM clerk_2024_lines l WHERE l.section IN ('S','H') AND l.votes IS NOT NULL GROUP BY 1,2,3),
      recap AS (
        SELECT replace(context, 'recap:', '') state_name, row_label, MAX(last_num) v
        FROM clerk_2024_recap WHERE context LIKE 'recap:%' AND last_num IS NOT NULL GROUP BY 1,2)
      SELECT l.state_abbr, l.section, l.d, l.v, l.published_total FROM lines l""").fetchall()
    # recompute equality in python using the state-name map
    ST = {'Alabama':'AL','Alaska':'AK','Arizona':'AZ','Arkansas':'AR','California':'CA','Colorado':'CO','Connecticut':'CT','Delaware':'DE','Florida':'FL','Georgia':'GA','Hawaii':'HI','Idaho':'ID','Illinois':'IL','Indiana':'IN','Iowa':'IA','Kansas':'KS','Kentucky':'KY','Louisiana':'LA','Maine':'ME','Maryland':'MD','Massachusetts':'MA','Michigan':'MI','Minnesota':'MN','Mississippi':'MS','Missouri':'MO','Montana':'MT','Nebraska':'NE','Nevada':'NV','New Hampshire':'NH','New Jersey':'NJ','New Mexico':'NM','New York':'NY','North Carolina':'NC','North Dakota':'ND','Ohio':'OH','Oklahoma':'OK','Oregon':'OR','Pennsylvania':'PA','Rhode Island':'RI','South Carolina':'SC','South Dakota':'SD','Tennessee':'TN','Texas':'TX','Utah':'UT','Vermont':'VT','Virginia':'VA','Washington':'WA','West Virginia':'WV','Wisconsin':'WI','Wyoming':'WY'}
    import re as _re
    recap_map = {}
    for ctx, lab, v in con.execute("""SELECT replace(context,'recap:',''), row_label, MAX(last_num)
        FROM clerk_2024_recap WHERE context LIKE 'recap:%' AND last_num IS NOT NULL GROUP BY 1,2""").fetchall():
        st = ST.get(ctx)
        if not st: continue
        m = _re.match(r'^(\d+)(?:st|d|th|rd|nd)? district', lab.strip(), _re.I)
        if m: key = (st, 'H', lab and str(int(m.group(1))).zfill(2))
        elif _re.match(r'^At large', lab.strip(), _re.I): key = (st, 'H', '00')
        elif lab.strip().lower().startswith('senator'): key = (st, 'S', 'S')
        else: continue
        recap_map[key] = max(recap_map.get(key, 0), v)
    n_ok = n_bad = n_norecap = 0; bad = []
    sen_line_sums = {}
    for st, sec, d, v, pub in clerk:
        if sec == 'S':
            sen_line_sums[st] = sen_line_sums.get(st, 0) + (v or 0)
            continue
        r = recap_map.get((st, 'H', d))
        if r is None:
            if pub is not None and pub == v: n_ok += 1
            else: n_norecap += 1
            continue
        if v == r: n_ok += 1
        else: n_bad += 1; bad.append((st, sec, d, v, r))
    for st, v in sen_line_sums.items():
        r = recap_map.get((st, 'S', 'S'))
        if r is None: n_norecap += 1
        elif v == r: n_ok += 1
        else: n_bad += 1; bad.append((st, 'S', 'S', v, r))
    ck.check(f'Clerk 2024 line totals equal the independent recap extraction ({n_ok} contests)', n_bad == 0)
    results['clerk_recap_check'] = {'equal': n_ok, 'mismatch': bad, 'no_recap_published': n_norecap}

    hw = dict(con.execute("""
      SELECT CASE WHEN party_labels LIKE 'Republican%' THEN 'R'
                  WHEN party_labels LIKE 'Democrat%' THEN 'D' ELSE 'other' END p, COUNT(*)
      FROM candidate_contest cc JOIN contests c USING (contest_id)
      WHERE cc.cycle = 2024 AND c.office = 'H' AND cc.is_winner AND c.is_canonical AND NOT c.is_special
        AND c.state_abbr NOT IN ('AS','DC','GU','MP','PR','VI') GROUP BY 1""").fetchall())
    ck.check('2024 House winners by party = 220 R / 215 D (119th Congress)', hw == {'R': 220, 'D': 215})
    results['house_2024_party_winners'] = hw

    # president
    pres_sum = con.execute("""
      WITH p AS (SELECT cycle, state_abbr, SUM(general_votes) v FROM president_state_results
                 WHERE NOT is_state_total_row AND NOT is_national_row AND cycle IN (2016, 2020) GROUP BY 1,2),
      s AS (SELECT cycle, state_abbr, value FROM ge_summary_official
            WHERE measure = 'Presidential Vote' AND state_abbr <> 'TOTAL')
      SELECT s.cycle, s.state_abbr, p.v, s.value FROM s LEFT JOIN p USING (cycle, state_abbr)
      WHERE COALESCE(p.v, 0) IS DISTINCT FROM COALESCE(s.value, 0)""").fetchall()
    ck.check('presidential state sums equal summary tabs (TX 2020 Scattered-row anomaly is the one source-internal exception)',
             [tuple(r[:2]) for r in pres_sum] == [(2020, 'TX')])
    results['presidential_sum_exceptions'] = [list(r) for r in pres_sum]

    p24 = con.execute("""
      WITH cand AS (SELECT state_abbr, SUM(general_votes) v FROM president_state_results
        WHERE cycle = 2024 AND NOT is_state_total_row AND NOT is_national_row GROUP BY 1),
      tot AS (SELECT state_abbr, MAX(state_total_votes) t FROM president_state_results
        WHERE cycle = 2024 AND is_state_total_row AND NOT is_national_row GROUP BY 1)
      SELECT COUNT(*) FROM cand JOIN tot USING (state_abbr) WHERE cand.v IS DISTINCT FROM tot.t""").fetchone()[0]
    ck.check('2024 presidential candidate sums equal each state\'s published total', p24 == 0)

    ev = dict(con.execute("""SELECT cycle, SUM(electoral_votes) FROM president_state_results
      WHERE NOT is_national_row AND NOT is_state_total_row GROUP BY 1""").fetchall())
    ck.check('electoral votes: 2016 = 531 pledged-slate (7 faithless electors are footnoted upstream), 2020/2024 = 538',
             ev == {2016: 531, 2020: 538, 2024: 538})
    results['electoral_vote_sums'] = ev

    rd = con.execute("""
      WITH clerk AS (SELECT state_abbr,
          SUM(votes) FILTER (WHERE upper(party) = 'REPUBLICAN') r,
          SUM(votes) FILTER (WHERE upper(party) IN ('DEMOCRATIC', 'DEMOCRAT')) d
        FROM clerk_2024_lines WHERE section = 'P' AND line_kind = 'party_total' GROUP BY 1),
      fec AS (SELECT state_abbr,
          SUM(general_votes) FILTER (WHERE candidate_name = 'TRUMP') r,
          SUM(general_votes) FILTER (WHERE candidate_name = 'HARRIS') d
        FROM president_state_results WHERE cycle = 2024 AND NOT is_state_total_row AND NOT is_national_row GROUP BY 1)
      SELECT c.state_abbr FROM clerk c JOIN fec f USING (state_abbr)
      WHERE c.r IS DISTINCT FROM f.r OR c.d IS DISTINCT FROM f.d""").fetchall()
    ck.check('Clerk vs FEC 2024 presidential R/D state totals: equal except NY (fusion party lines), ME, VA (documented source differences)',
             sorted(r[0] for r in rd) == ['ME', 'NY', 'VA'])
    results['clerk_fec_pres_differing_states'] = sorted(r[0] for r in rd)

    # bridge match rates (named candidates in canonical contests, by candidates and by votes)
    br = con.execute("""
      SELECT
        COUNT(*) FILTER (WHERE match_status = 'matched') * 1.0 / COUNT(*) cand_rate,
        SUM(cc.general_votes_total) FILTER (WHERE match_status = 'matched') * 1.0
          / NULLIF(SUM(cc.general_votes_total), 0) vote_rate
      FROM fec_candidate_bridge b
      JOIN candidate_contest cc USING (candidate_contest_id)
      JOIN contests c ON c.contest_id = cc.contest_id
      WHERE cc.candidate_kind = 'named' AND c.is_canonical AND cc.general_votes_total IS NOT NULL""").fetchone()
    ck.check(f'FEC-ID bridge: match rate by candidates {br[0]:.3f} / by general votes {br[1]:.4f} (gates: >=0.89 / >=0.965; the residual is published-ID source errors kept as evidence)',
             br[0] >= 0.89 and br[1] >= 0.965)
    results['bridge_match_rates'] = {'by_candidates': br[0], 'by_general_votes': br[1]}
    results['bridge_status_counts'] = dict(con.execute(
        "SELECT match_status, COUNT(*) FROM fec_candidate_bridge GROUP BY 1").fetchall())

    for t, key in (('finance_weball', 'CAND_ID'), ('finance_webl', 'CAND_ID'), ('finance_candidate_summary', 'Cand_Id')):
        d = con.execute(f"SELECT COUNT(*) FROM (SELECT cycle, {key} FROM {t} GROUP BY 1,2 HAVING COUNT(*) > 1)").fetchone()[0]
        ck.check(f'{t}: ({key}, cycle) unique - candidate dollars never duplicated', d == 0)
    wb_counts = dict(con.execute("SELECT cycle, COUNT(*) FROM finance_weball GROUP BY 1").fetchall())
    ck.check('weball row counts per cycle match source files',
             wb_counts == {2016: 2904, 2018: 3687, 2020: 3979, 2022: 4153, 2024: 3857})
    agree = con.execute("""
      SELECT COUNT(*) FILTER (WHERE w.TTL_RECEIPTS = l.TTL_RECEIPTS AND w.TTL_DISB = l.TTL_DISB) * 1.0 / COUNT(*)
      FROM finance_webl l JOIN finance_weball w USING (CAND_ID, cycle)""").fetchone()[0]
    results['webl_weball_agreement'] = agree
    ck.check(f'webl figures agree with weball for shared campaigns (rate {agree:.4f})', agree > 0.999)

    snap = con.execute("SELECT COUNT(*) FROM fec_candidates_snapshot").fetchone()[0]
    links = con.execute("SELECT COUNT(*) FROM candidate_committees").fetchone()[0]
    ck.check('pinned-fec snapshots: 40,899 candidates / 36,944 links (cycles 2016-2024)',
             snap == 40899 and links == 36944)
    pcc = con.execute("""SELECT COUNT(*) FROM candidate_committees
      WHERE is_principal AND NOT COALESCE(is_candidates_pcc, FALSE)
        AND fec_election_yr_matches_cycle""").fetchone()[0]
    results['principal_links_not_matching_cand_pcc'] = pcc

    ie_dup = con.execute("""SELECT COUNT(*) FROM (SELECT cycle, cand_id, sup_opp, ele_type
      FROM ie_candidate_summary GROUP BY 1,2,3,4 HAVING COUNT(*) > 1)""").fetchone()[0]
    ie_neg = con.execute("SELECT COUNT(*) FROM ie_candidate_summary WHERE total_amount < 0").fetchone()[0]
    ie_cycles = con.execute("SELECT COUNT(DISTINCT cycle) FROM ie_candidate_summary").fetchone()[0]
    ck.check('ie_candidate_summary: unique per (cycle, cand_id, sup_opp, ele_type), 5 cycles, no negative aggregates',
             ie_dup == 0 and ie_cycles == 5 and ie_neg == 0)
    results['ie_total_by_sup_opp'] = {f"{c}|{s}": float(v) for c, s, v in con.execute(
        "SELECT cycle, sup_opp, ROUND(SUM(total_amount)) FROM ie_candidate_summary GROUP BY 1,2 ORDER BY 1,2").fetchall()}
    results['ie_largest_aggregates_as_filed'] = [list(r) for r in con.execute(
        """SELECT cycle, cand_id, cand_name, sup_opp, total_amount, n_records
        FROM ie_candidate_summary ORDER BY total_amount DESC LIMIT 5""").fetchall()]

    dupes = con.execute("SELECT COUNT(*) FROM contests WHERE NOT is_canonical").fetchone()[0]
    ck.check('13 non-canonical duplicate publications, all special elections', dupes == 13)

    ck.report()
    with open(out_json, 'w') as f:
        json.dump(results, f, indent=1, default=str)
    return ck


if __name__ == '__main__':
    main()
