# Data Dictionary

Source: [FEC Election Results and Voting Information](https://www.fec.gov/introduction-campaign-finance/election-results-and-voting-information/), 
[Clerk of the U.S. House, Statistics of the Presidential and Congressional Election of November 5, 2024](https://clerk.house.gov/member_info/electionInfo/2024/statistics2024.pdf), 
FEC bulk candidate summary files (weball/webl/candidate_summary), and the pinned Datapond `fec` database for the ID bridge.

## ballot_candidates_2024

FEC list of 2024 general-election ballot candidates (2024congressgecands.xlsx) with FEC IDs. Ballot access context only - this source contains no results - and the ID bridge for Clerk-parsed 2024 candidates.

Rows: 1,604

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| sheet | VARCHAR | 0.0% | AK General Ballot 2024 |  |
| sheet_row | INTEGER | 0.0% | 10 |  |
| state_abbr | VARCHAR | 18.0% |   |  |
| state_name | VARCHAR | 18.0% |   |  |
| district_raw | VARCHAR | 20.8% |   |  |
| fec_id | VARCHAR | 27.2% | 	H2NY17071 |  |
| incumbent_raw | VARCHAR | 74.5% |   |  |
| name_first | VARCHAR | 21.4% |  Matthew |  |
| name_last | VARCHAR | 21.4% | Abolfazli |  |
| name_combined | VARCHAR | 21.0% | Abolfazli, Maryam |  |
| party | VARCHAR | 2.8% | * Party affiliation is not included on the ballot. |  |
| footnotes | VARCHAR | 100.0% |  |  |
| extras_json | VARCHAR | 100.0% |  |  |

## ballot_lines

One row per published result line of a contest: candidate party lines, fusion lines, combined-party total lines (is_combined_total_line), scattered/write-in groups, None of These Candidates, and the Clerk's pseudo lines (Blank, Void, Over/Under Votes, Continuing/Exhausted Ballots...). counts_toward_candidate_votes excludes combined-total lines and non-candidate ballot accounting lines so SUM() is safe within one stage. Vote columns are per stage (primary, primary runoff, general, general runoff, RCV rounds) and must never be added across stages or rounds.

Rows: 15,143

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| ballot_line_id | BIGINT | 0.0% | 1 | ballot_lines.ballot_line_id |
| result_row_id | BIGINT | 10.3% | 10 |  |
| contest_id | BIGINT | 0.0% | 1 | contests.contest_id |
| cycle | INTEGER | 0.0% | 2016 |  |
| office | VARCHAR | 0.0% | H |  |
| state_abbr | VARCHAR | 0.0% | AK |  |
| district_norm | VARCHAR | 0.0% | 00 |  |
| fec_id_raw | VARCHAR | 10.4% | 	H0AZ05193  |  |
| fec_id_clean | VARCHAR | 21.7% | H0AK00113 |  |
| incumbent_raw | VARCHAR | 87.6% |   |  |
| candidate_name | VARCHAR | 0.0% |  |  |
| name_first | VARCHAR | 18.7% |  Ashley |  |
| name_last | VARCHAR | 10.4% | Aadland |  |
| party_label | VARCHAR | 1.5% | AAP |  |
| line_kind | VARCHAR | 0.0% | ballot_accounting |  |
| primary_votes | BIGINT | 35.6% | 0 |  |
| primary_pct | DOUBLE | 35.6% | 0.0 |  |
| primary_runoff_votes | BIGINT | 98.7% | 10054 |  |
| primary_runoff_pct | DOUBLE | 98.7% | 0.24045840581193084 |  |
| general_votes | BIGINT | 44.9% | 1 |  |
| general_pct | DOUBLE | 55.2% | 0.0 |  |
| ge_runoff_votes | BIGINT | 99.7% | 10467 |  |
| ge_runoff_pct | DOUBLE | 99.7% | 0.2853400642691243 |  |
| combined_votes | BIGINT | 96.2% | 0 |  |
| combined_pct | DOUBLE | 96.3% | 0.009420283382608204 |  |
| rcv1_votes | BIGINT | 99.9% | 112101 |  |
| rcv1_pct | DOUBLE | 99.9% | 0.018893453620520882 |  |
| rcv2_votes | BIGINT | 99.9% | 0 |  |
| rcv2_pct | DOUBLE | 99.9% | 0.0 |  |
| rcv3_votes | BIGINT | 99.9% | 0 |  |
| rcv3_pct | DOUBLE | 99.9% | 0.0 |  |
| primary_votes_raw | VARCHAR | 26.8% |   |  |
| general_votes_raw | VARCHAR | 44.9% | # |  |
| pe_winner_raw | VARCHAR | 85.2% | # |  |
| ge_winner_raw | VARCHAR | 85.8% | ** |  |
| footnotes | VARCHAR | 90.9% |  *  A special general runoff election was held on November 27, 2018. |  |
| additional_footnotes | VARCHAR | 99.8% | **  Alaska utilized a Ranked Choice Voting (RCV) method for the special gener... |  |
| source_file | VARCHAR | 0.0% | federalelections2016.xlsx |  |
| source_sheet | VARCHAR | 10.3% | 11. Special Elections 2021-2023 |  |
| source_row | INTEGER | 10.3% | 10 |  |
| source_page | INTEGER | 89.7% | 10 |  |
| source_line | VARCHAR | 89.7% | 1. Allen Rodney Waters, Republican ............................................. |  |
| counts_toward_candidate_votes | BOOLEAN | 0.0% | false |  |
| counts_toward_ballots | BOOLEAN | 0.0% | false |  |

## candidate_committees

fec.candidate_committee_links (pinned fec database, revision 3d8b746f) for cycles 2016-2024 with designation decode: principal (P) vs authorized (A) and other designations kept distinct, plus per-row validity flags (linkage cycle vs stored cycle, agreement with the candidate's CAND_PCC).

Rows: 36,944

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| CAND_ID | VARCHAR | 0.0% | C00713602 | fec_candidates_snapshot.CAND_ID (with cycle) |
| CAND_ELECTION_YR | INTEGER | 0.0% | 1980 |  |
| FEC_ELECTION_YR | VARCHAR | 0.0% | 2016 |  |
| CMTE_ID | VARCHAR | 0.0% | C00000018 | the pinned fec database committees.CMTE_ID |
| CMTE_TP | VARCHAR | 0.0% | D |  |
| CMTE_DSGN | VARCHAR | 0.0% | A |  |
| LINKAGE_ID | VARCHAR | 0.0% | 201860 |  |
| cycle | INTEGER | 0.0% | 2016 |  |
| designation_label | VARCHAR | 0.0% | authorized by a candidate |  |
| is_principal | BOOLEAN | 0.0% | false |  |
| fec_election_yr_matches_cycle | BOOLEAN | 0.0% | true |  |
| is_candidates_pcc | BOOLEAN | 0.0% | false |  |

## candidate_contest

One row per candidate per contest with the resolved general-stage total: the published combined-party total where one exists, the single line value otherwise, or the sum of that candidate's party lines only for Clerk 2024 fusion candidates where no combined figure is published (total_method records which). Vote share uses contest candidate votes (candidate + scattered/write-in + None-of-these lines of the same stage; Blank/Void/Over/Under/Exhausted excluded) as the denominator; the winning stage is recorded and ranked-choice winners are never credited with summed rounds.

Rows: 14,353

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| candidate_contest_id | BIGINT | 0.0% | 1 | candidate_contest.candidate_contest_id |
| contest_id | BIGINT | 0.0% | 1 | contests.contest_id |
| cycle | INTEGER | 0.0% | 2016 |  |
| office | VARCHAR | 0.0% | H |  |
| state_abbr | VARCHAR | 0.0% | AK |  |
| district_norm | VARCHAR | 0.0% | 00 |  |
| candidate_name | VARCHAR | 0.0% |  |  |
| cand_key | VARCHAR | 0.0% | H0AK00113\|TUGATUK, RAY SEAN |  |
| fec_cand_id | VARCHAR | 21.3% | H0AK00113 | fec_candidates_snapshot.CAND_ID (with cycle) |
| fec_id_raw | VARCHAR | 10.1% | 	H0AZ05193  |  |
| candidate_kind | VARCHAR | 0.0% | named |  |
| is_incumbent_marked | BOOLEAN | 0.0% | false |  |
| party_labels | VARCHAR | 8.7% | AAP |  |
| party_label_any | VARCHAR | 8.7% | AAP |  |
| n_lines | BIGINT | 0.0% | 0 |  |
| n_general_lines | BIGINT | 0.0% | 0 |  |
| general_votes_total | HUGEINT | 45.0% | 0 |  |
| total_method | VARCHAR | 0.0% | published_combined |  |
| published_combined_votes | BIGINT | 98.5% | 0 |  |
| published_combined_pct | DOUBLE | 98.5% | 0.009420283382608204 |  |
| n_distinct_combined | BIGINT | 0.0% | 0 |  |
| sum_line_general_votes | HUGEINT | 45.0% | 1 |  |
| general_pct_published | DOUBLE | 55.0% | 0.0 |  |
| primary_votes_sum | HUGEINT | 33.4% | 1 |  |
| primary_votes_raw_any | VARCHAR | 26.1% |   |  |
| ge_runoff_votes | HUGEINT | 99.7% | 10467 |  |
| ge_runoff_pct | DOUBLE | 99.7% | 0.2853400642691243 |  |
| rcv1_votes | BIGINT | 99.9% | 112101 |  |
| rcv2_votes | BIGINT | 99.9% | 0 |  |
| rcv3_votes | BIGINT | 99.9% | 0 |  |
| pe_winner | BOOLEAN | 0.0% | false |  |
| ge_winner_flag | BOOLEAN | 0.0% | false |  |
| footnotes | VARCHAR | 90.6% |  *  A special general runoff election was held on November 27, 2018. |  |
| source_page_min | INTEGER | 90.0% | 10 |  |
| source_page_max | INTEGER | 90.0% | 10 |  |
| is_winner | BOOLEAN | 0.0% | false |  |
| winning_stage | VARCHAR | 83.1% | general |  |
| contest_candidate_votes | BIGINT | 0.1% | 1004956 |  |
| vote_share_general | DOUBLE | 45.0% | 0.0 |  |
| vote_share_runoff | DOUBLE | 99.7% | 0.2853400642691243 |  |

## clerk_2024_lines

Line-parsed candidate, party-line, fusion and pseudo (Blank/Scattering/Void/Under-Over Votes/Total...) entries from the Clerk of the House "Statistics of the Presidential and Congressional Election of November 5, 2024", with PDF page provenance and the verbatim source line. Maine district 2 House figures are the final ranked-choice totals as printed (with Continuing/Exhausted Ballots lines).

Rows: 1,909

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| line_id | BIGINT | 0.0% | 1 |  |
| page | INTEGER | 0.0% | 10 |  |
| from_rotated | BOOLEAN | 0.0% | false |  |
| state_abbr | VARCHAR | 0.0% | AK |  |
| section | VARCHAR | 0.0% | H |  |
| special_note | VARCHAR | 99.8% | For unexpired term ending January 3, 2025 |  |
| district_raw | VARCHAR | 2.1% | 1 |  |
| line_kind | VARCHAR | 0.0% | candidate |  |
| candidate | VARCHAR | 16.7% | A J “John” Peters |  |
| party | VARCHAR | 15.2% | All Of Us! |  |
| votes | BIGINT | 0.1% | 1 |  |
| votes_raw | VARCHAR | 0.0% | (1) |  |
| trail_marker | VARCHAR | 99.9% | fn:1 |  |
| source_line | VARCHAR | 0.0% | 1. Allen Rodney Waters, Republican ............................................. |  |

## clerk_2024_recap

Second, independent extraction from the same Clerk PDF: the per-state "Recapitulation of Votes Cast" tables (including rotated pages) and the national recap tables, as ordered cell lists per row. Used to verify the line parse; a wide recap prints in two column bands, so a row's total is the maximum last-cell across its bands.

Rows: 903

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| recap_row_id | BIGINT | 0.0% | 1 |  |
| page | INTEGER | 0.0% | 11 |  |
| from_rotated | BOOLEAN | 0.0% | false |  |
| context | VARCHAR | 0.0% | national:divisions |  |
| row_label | VARCHAR | 0.0% | (none) |  |
| cells_json | VARCHAR | 0.0% | ["...", "128,749", "198,835", "........................", "..................... |  |
| last_num | BIGINT | 0.6% | 1 |  |

## contest_totals

Official subtotal/total rows as published: FEC "Party Votes:", "District Votes:", "Total State Votes:" (and full/unexpired-term variants) with their stage columns, the special-sheet unlabeled subtotals, and the Clerk recap district/seat totals. Scope and provenance per row.

Rows: 5,716

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| source_kind | VARCHAR | 0.0% | clerk_recap |  |
| cycle | INTEGER | 0.0% | 2016 |  |
| source_file | VARCHAR | 0.0% | federalelections2016.xlsx |  |
| source_sheet | VARCHAR | 0.0% | 11. Special Elections 2021-2023 |  |
| source_row | INTEGER | 11.9% | 10 |  |
| source_page | INTEGER | 88.1% | 11 |  |
| state_abbr | VARCHAR | 11.9% | AK |  |
| district_norm | VARCHAR | 12.0% | 00 |  |
| term_type | VARCHAR | 99.1% | full |  |
| total_label | VARCHAR | 0.0% | 10th district |  |
| party_label | VARCHAR | 49.9% |   |  |
| primary_votes | BIGINT | 16.4% | 1 |  |
| primary_runoff_votes | BIGINT | 96.6% | 100672 |  |
| general_votes | BIGINT | 62.2% | 1001817 |  |
| ge_runoff_votes | BIGINT | 99.6% | 115421 |  |
| published_total | BIGINT | 88.2% | 1003 |  |

## contests

One row per published contest: office, cycle, state, district or Senate seat, regular vs special (unexpired term / new election), Senate class, election dates, boundary cycle and source sheet. Contests republished in more than one workbook sheet are all present; is_canonical marks one publication per real-world election (latest workbook, special-election sheet preferred).

Rows: 2,424

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| contest_id | BIGINT | 0.0% | 1 | contests.contest_id |
| election_key | VARCHAR | 0.0% | H\|AK\|00\|regular\|2016 |  |
| cycle | INTEGER | 0.0% | 2016 |  |
| office | VARCHAR | 0.0% | H |  |
| state_abbr | VARCHAR | 0.0% | AK |  |
| state_name | VARCHAR | 19.6% | Alabama |  |
| district_norm | VARCHAR | 0.0% | 00 |  |
| term_type | VARCHAR | 98.8% | full |  |
| is_special | BOOLEAN | 0.0% | false |  |
| special_kind | VARCHAR | 97.8% | new_election |  |
| senate_class | INTEGER | 92.6% | 1 |  |
| general_election_date | DATE | 0.0% | 2016-11-08 |  |
| ge_runoff_date | DATE | 99.3% | 2016-12-10 |  |
| special_ge_date | DATE | 98.5% | 2019-05-21 |  |
| special_ge_runoff_date | DATE | 99.6% | 2020-05-12 |  |
| boundary_census | VARCHAR | 0.0% | 2010 |  |
| has_ge_runoff | BOOLEAN | 0.0% | false |  |
| has_rcv | BOOLEAN | 0.0% | false |  |
| vacancy_member | VARCHAR | 98.5% | Alcee L. Hastings (D)- |  |
| special_dates_footnotes | VARCHAR | 98.4% | For unexpired term ending January 3, 2025 |  |
| workbook | VARCHAR | 0.0% | federalelections2016.xlsx |  |
| sheet | VARCHAR | 0.0% | 11. Special Elections 2021-2023 |  |
| sheet_kind | VARCHAR | 0.0% | clerk_pdf |  |
| source_kind | VARCHAR | 0.0% | clerk_pdf |  |
| n_lines | BIGINT | 0.0% | 1 |  |
| is_canonical | BOOLEAN | 0.0% | false |  |
| n_publications | BIGINT | 0.0% | 1 |  |

## fec_candidate_bridge

One row per candidate-contest linking result candidates to FEC candidate IDs: the ID printed in the results source (FEC workbooks), or the ballot-list match for Clerk 2024 candidates (contest plus name, method and both names recorded - a name alone never establishes a link), with validation against fec.candidates of the pinned fec database (office/state/district/cycle consistency). Unmatched and ambiguous candidates remain with status and evidence.

Rows: 14,353

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| candidate_contest_id | BIGINT | 0.0% | 1 | candidate_contest.candidate_contest_id |
| contest_id | BIGINT | 0.0% | 1 | contests.contest_id |
| cycle | INTEGER | 0.0% | 2016 |  |
| office | VARCHAR | 0.0% | H |  |
| state_abbr | VARCHAR | 0.0% | AK |  |
| district_norm | VARCHAR | 0.0% | 00 |  |
| candidate_name | VARCHAR | 0.0% |  |  |
| candidate_kind | VARCHAR | 0.0% | named |  |
| workbook_fec_id | VARCHAR | 21.3% | H0AK00113 |  |
| workbook_fec_id_raw | VARCHAR | 10.1% | 	H0AZ05193  |  |
| ballot_list_fec_id | VARCHAR | 92.0% | H0AL07086 |  |
| ballot_list_name | VARCHAR | 92.0% | Abolfazli, Maryam |  |
| ballot_list_party | VARCHAR | 92.0% | AF |  |
| n_candidates_matched | BIGINT | 92.0% | 1 |  |
| result_fec_id | VARCHAR | 13.3% | H0AK00113 | finance_weball.CAND_ID / finance_webl.CAND_ID / finance_candidate_summary.Cand_Id (with cycle) |
| id_source | VARCHAR | 0.0% | fec_ballot_list_contest_and_name |  |
| matched_cand_id | VARCHAR | 14.3% | H0AK00113 | fec_candidates_snapshot.CAND_ID (with cycle) |
| fec_cand_name | VARCHAR | 14.3% |  GONZALES, JOHN OLIVER DELOS REYES |  |
| fec_party | VARCHAR | 14.3% | (I) |  |
| fec_cand_election_yr | INTEGER | 14.3% | 1994 |  |
| fec_office | VARCHAR | 14.3% | H |  |
| fec_office_st | VARCHAR | 14.3% | AK |  |
| fec_office_district | VARCHAR | 15.1% | 00 |  |
| fec_pcc | VARCHAR | 31.6% | C00012229 |  |
| found_in_fec_candidates | BOOLEAN | 0.0% | false |  |
| matched_snapshot_cycle | INTEGER | 14.3% | 2016 |  |
| cycle_match_kind | VARCHAR | 14.3% | cand_election_yr_matches |  |
| last_name_consistent | BOOLEAN | 14.3% | false |  |
| office_consistent | BOOLEAN | 14.3% | false |  |
| state_consistent | BOOLEAN | 14.3% | false |  |
| district_consistent | BOOLEAN | 26.2% | false |  |
| match_status | VARCHAR | 0.0% | ambiguous_ballot_list_match |  |

## fec_candidates_snapshot

Identity columns of fec.candidates (pinned fec database, revision 3d8b746f) for cycles 2016-2024: CAND_ID, name, party, election year, office, state, district, incumbent/challenger/open, status, principal campaign committee. Street addresses are deliberately not carried.

Rows: 40,899

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| CAND_ID | VARCHAR | 0.0% | H0AK00097 | fec_candidates_snapshot.CAND_ID (with cycle) |
| CAND_NAME | VARCHAR | 0.0% |  ANGELA GLASS |  |
| CAND_PTY_AFFILIATION | VARCHAR | 0.1% | (I) |  |
| CAND_ELECTION_YR | INTEGER | 0.0% | 1980 |  |
| CAND_OFFICE_ST | VARCHAR | 0.0% | AK |  |
| CAND_OFFICE | VARCHAR | 0.0% | H |  |
| CAND_OFFICE_DISTRICT | VARCHAR | 1.1% | 00 |  |
| CAND_ICI | VARCHAR | 5.9% | C |  |
| CAND_STATUS | VARCHAR | 0.0% | C |  |
| CAND_PCC | VARCHAR | 19.0% | C00002592 |  |
| cycle | INTEGER | 0.0% | 2016 |  |

## finance_candidate_summary

FEC website per-cycle candidate summary export (candidate_summary_YYYY.csv), cycles 2016-2024: all published columns verbatim plus typed companions for coverage dates and headline amounts. Unlike weball it carries Coverage_Start_Date, itemized vs unitemized individual contributions and the full receipt/disbursement breakdown.

Rows: 23,386

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| cycle | INTEGER | 0.0% | 2016 |  |
| source_file | VARCHAR | 0.0% | candidate_summary_2016.csv |  |
| Link_Image | VARCHAR | 0.0% | https://www.fec.gov/data/candidate/H0AK00105/?cycle=2020 |  |
| Cand_Name | VARCHAR | 0.0% |  ANGELA GLASS |  |
| Cand_Id | VARCHAR | 0.0% | H0AK00105 | fec_candidates_snapshot.CAND_ID (with cycle) |
| Cand_Office | VARCHAR | 0.0% | H |  |
| Cand_Office_St | VARCHAR | 0.0% | AK |  |
| Cand_Office_Dist | VARCHAR | 1.5% | 00 |  |
| Cand_Party_Affiliation | VARCHAR | 0.1% | (I) |  |
| Cand_Incumbent_Challenger_Open_Seat | VARCHAR | 0.2% | CHALLENGER |  |
| Total_Receipt | VARCHAR | 0.0% | .6 |  |
| Total_Disbursement | VARCHAR | 0.0% | -1457.83 |  |
| Cash_On_Hand_COP | VARCHAR | 0.2% | -.01 |  |
| Debt_Owed_By_Committee | VARCHAR | 0.8% | -.5 |  |
| Coverage_End_Date | VARCHAR | 49.5% | 01/01/2016 |  |
| Cand_City | VARCHAR | 0.0% |  , |  |
| Cand_State | VARCHAR | 0.7% | AK |  |
| Cand_Zip | VARCHAR | 1.0% |  65656 |  |
| Individual_Itemized_Contribution | VARCHAR | 0.0% | -27873.23 |  |
| Individual_Unitemized_Contribution | VARCHAR | 0.0% | -179 |  |
| Individual_Contribution | VARCHAR | 0.0% | -15664.67 |  |
| Other_Committee_Contribution | VARCHAR | 0.0% | .06 |  |
| Party_Committee_Contribution | VARCHAR | 0.0% | -2500 |  |
| Cand_Contribution | VARCHAR | 0.0% | .03 |  |
| Total_Contribution | VARCHAR | 0.0% | 0 |  |
| Transfer_From_Other_Auth_Committee | VARCHAR | 0.0% | .5 |  |
| Cand_Loan | VARCHAR | 0.0% | -50000 |  |
| Other_Loan | VARCHAR | 0.0% | .5 |  |
| Total_Loan | VARCHAR | 0.0% | -5480 |  |
| Offsets_To_Operating_Expenditure | VARCHAR | 0.0% | -10 |  |
| Offsets_To_Fundraising | VARCHAR | 0.0% | 0 |  |
| Offsets_To_Leagal_Accounting | VARCHAR | 0.0% | 0 |  |
| Other_Receipts | VARCHAR | 0.0% | -102313.04 |  |
| Operating_Expenditure | VARCHAR | 0.0% | -1458 |  |
| Exempt_Legal_Accounting_Disbursement | VARCHAR | 0.0% | 0 |  |
| Fundraising_Disbursement | VARCHAR | 0.0% | .2 |  |
| Transfer_To_Other_Auth_Committee | VARCHAR | 0.0% | -4000 |  |
| Cand_Loan_Repayment | VARCHAR | 0.0% | .58 |  |
| Other_Loan_Repayment | VARCHAR | 0.0% | .06 |  |
| Total_Loan_Repayment | VARCHAR | 0.0% | .1 |  |
| Individual_Refund | VARCHAR | 0.0% | -1035 |  |
| Party_Committee_Refund | VARCHAR | 0.0% | -100 |  |
| Other_Committee_Refund | VARCHAR | 0.0% | -100 |  |
| Total_Contribution_Refund | VARCHAR | 0.0% | -1035 |  |
| Other_Disbursements | VARCHAR | 0.0% | -11.48 |  |
| Net_Contribution | VARCHAR | 0.0% | -.4 |  |
| Net_Operating_Expenditure | VARCHAR | 0.0% | -115 |  |
| Cash_On_Hand_BOP | VARCHAR | 0.2% | -.49 |  |
| Debt_Owe_To_Committee | VARCHAR | 1.0% | 0 |  |
| Coverage_Start_Date | VARCHAR | 49.5% | 01/01/2015 |  |
| coverage_start_dt | DATE | 49.5% | 2007-02-27 |  |
| coverage_end_dt | DATE | 49.5% | 2015-02-01 |  |
| total_receipt_amt | DECIMAL(16,2) | 0.0% | 0.00 |  |
| total_disbursement_amt | DECIMAL(16,2) | 0.0% | -1457.83 |  |
| cash_on_hand_cop_amt | DECIMAL(16,2) | 0.2% | -0.01 |  |
| debt_owed_by_committee_amt | DECIMAL(16,2) | 0.8% | -0.50 |  |
| individual_itemized_amt | DECIMAL(16,2) | 0.0% | -27873.23 |  |
| individual_unitemized_amt | DECIMAL(16,2) | 0.0% | -179.00 |  |

## finance_weball

FEC "All candidates" bulk summary file (weball), cycles 2016-2024, all 30 published fields under their documented names, one row per campaign per cycle. Figures are cycle-to-date through CVG_END_DT as filed (amendments included at retrieval time, 2026-12-22). Itemized detail tables are not a substitute for these totals, and these totals are not pre-vote information when CVG_END_DT is after election day.

Rows: 18,580

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| cycle | INTEGER | 0.0% | 2016 |  |
| source_file | VARCHAR | 0.0% | weball16.txt |  |
| CAND_ID | VARCHAR | 0.0% | H0AK00097 | fec_candidates_snapshot.CAND_ID (with cycle) |
| CAND_NAME | VARCHAR | 0.0% |  ANGELA GLASS |  |
| CAND_ICI | VARCHAR | 2.1% | C |  |
| PTY_CD | VARCHAR | 0.0% | 1 |  |
| CAND_PTY_AFFILIATION | VARCHAR | 0.0% | (I) |  |
| TTL_RECEIPTS | DECIMAL(16,2) | 0.0% | -0.12 |  |
| TRANS_FROM_AUTH | DECIMAL(16,2) | 0.0% | -600000.00 |  |
| TTL_DISB | DECIMAL(16,2) | 0.0% | -12685.64 |  |
| TRANS_TO_AUTH | DECIMAL(16,2) | 0.0% | -4000.00 |  |
| COH_BOP | DECIMAL(16,2) | 0.0% | -0.49 |  |
| COH_COP | DECIMAL(16,2) | 0.0% | -0.01 |  |
| CAND_CONTRIB | DECIMAL(16,2) | 0.0% | 0.00 |  |
| CAND_LOANS | DECIMAL(16,2) | 0.0% | -1000.00 |  |
| OTHER_LOANS | DECIMAL(16,2) | 0.0% | -3700.00 |  |
| CAND_LOAN_REPAY | DECIMAL(16,2) | 0.0% | 0.00 |  |
| OTHER_LOAN_REPAY | DECIMAL(16,2) | 0.0% | 0.00 |  |
| DEBTS_OWED_BY | DECIMAL(16,2) | 0.0% | -0.50 |  |
| TTL_INDIV_CONTRIB | DECIMAL(16,2) | 0.0% | -0.12 |  |
| CAND_OFFICE_ST | VARCHAR | 0.0% | 00 |  |
| CAND_OFFICE_DISTRICT | VARCHAR | 0.2% | 00 |  |
| SPEC_ELECTION | VARCHAR | 100.0% |  |  |
| PRIM_ELECTION | VARCHAR | 100.0% |  |  |
| RUN_ELECTION | VARCHAR | 100.0% |  |  |
| GEN_ELECTION | VARCHAR | 100.0% |  |  |
| GEN_ELECTION_PRECENT | DOUBLE | 100.0% |  |  |
| OTHER_POL_CMTE_CONTRIB | DECIMAL(16,2) | 0.0% | -2000.00 |  |
| POL_PTY_CONTRIB | DECIMAL(16,2) | 0.0% | -11150.25 |  |
| CVG_END_DT | VARCHAR | 0.0% | 01/01/2015 |  |
| INDIV_REFUNDS | DECIMAL(16,2) | 0.0% | -1.00 |  |
| CMTE_REFUNDS | DECIMAL(16,2) | 0.0% | -100.00 |  |
| cvg_end_date | DATE | 0.0% | 2015-01-01 |  |

## finance_webl

FEC "Current campaigns" House/Senate bulk summary file (webl), cycles 2016-2024, same 30-field layout as weball, limited to campaigns for that cycle's election.

Rows: 12,442

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| cycle | INTEGER | 0.0% | 2016 |  |
| source_file | VARCHAR | 0.0% | webl16.txt |  |
| CAND_ID | VARCHAR | 0.0% | H0AL01055 | fec_candidates_snapshot.CAND_ID (with cycle) |
| CAND_NAME | VARCHAR | 0.0% |  ANGELA GLASS |  |
| CAND_ICI | VARCHAR | 1.0% | C |  |
| PTY_CD | VARCHAR | 0.0% | 1 |  |
| CAND_PTY_AFFILIATION | VARCHAR | 0.0% | (I) |  |
| TTL_RECEIPTS | DECIMAL(16,2) | 0.0% | -0.76 |  |
| TRANS_FROM_AUTH | DECIMAL(16,2) | 0.0% | 0.00 |  |
| TTL_DISB | DECIMAL(16,2) | 0.0% | -12685.64 |  |
| TRANS_TO_AUTH | DECIMAL(16,2) | 0.0% | -4000.00 |  |
| COH_BOP | DECIMAL(16,2) | 0.0% | -0.49 |  |
| COH_COP | DECIMAL(16,2) | 0.0% | -0.01 |  |
| CAND_CONTRIB | DECIMAL(16,2) | 0.0% | 0.00 |  |
| CAND_LOANS | DECIMAL(16,2) | 0.0% | -50000.00 |  |
| OTHER_LOANS | DECIMAL(16,2) | 0.0% | 0.00 |  |
| CAND_LOAN_REPAY | DECIMAL(16,2) | 0.0% | 0.00 |  |
| OTHER_LOAN_REPAY | DECIMAL(16,2) | 0.0% | 0.00 |  |
| DEBTS_OWED_BY | DECIMAL(16,2) | 0.0% | -0.50 |  |
| TTL_INDIV_CONTRIB | DECIMAL(16,2) | 0.0% | -1262849.95 |  |
| CAND_OFFICE_ST | VARCHAR | 0.0% | 00 |  |
| CAND_OFFICE_DISTRICT | VARCHAR | 0.3% | 00 |  |
| SPEC_ELECTION | VARCHAR | 100.0% |  |  |
| PRIM_ELECTION | VARCHAR | 100.0% |  |  |
| RUN_ELECTION | VARCHAR | 100.0% |  |  |
| GEN_ELECTION | VARCHAR | 100.0% |  |  |
| GEN_ELECTION_PRECENT | DOUBLE | 100.0% |  |  |
| OTHER_POL_CMTE_CONTRIB | DECIMAL(16,2) | 0.0% | -35815.35 |  |
| POL_PTY_CONTRIB | DECIMAL(16,2) | 0.0% | -11150.25 |  |
| CVG_END_DT | VARCHAR | 0.0% | 01/01/2016 |  |
| INDIV_REFUNDS | DECIMAL(16,2) | 0.0% | -1035.00 |  |
| CMTE_REFUNDS | DECIMAL(16,2) | 0.0% | -100.00 |  |
| cvg_end_date | DATE | 0.0% | 2015-02-01 |  |

## ge_summary_official

State-level official summary-tab values from the FEC workbooks (general-election votes cast for President/Senate/House per state and the national totals). These published state totals include general-election-runoff votes; the build reconciles against them.

Rows: 566

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| cycle | INTEGER | 0.0% | 2016 |  |
| workbook | VARCHAR | 0.0% | federalelections2016.xlsx |  |
| sheet | VARCHAR | 0.0% | 2. Table 1 GE Vote for S & H |  |
| sheet_row | INTEGER | 0.0% | 10 |  |
| state_abbr | VARCHAR | 0.0% | AK |  |
| measure | VARCHAR | 0.0% | Presidential Vote |  |
| value_raw | VARCHAR | 17.1% | 1001817 |  |
| value | BIGINT | 17.1% | 1001817 |  |

## house_senate_results

Verbatim rows of the official FEC "Federal Elections" workbook House/Senate results sheets, 2016-2022, including the special-election sheets (2019-2021, 2021-2023, and the 2019 NC-09 new election). One row per sheet row with workbook/sheet/row provenance, raw cell text, typed vote/percent companions and a row classification. Special elections republished in two workbooks appear under both (see is_canonical on contests).

Rows: 20,423

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| result_row_id | BIGINT | 0.0% | 1 |  |
| cycle | INTEGER | 0.0% | 2016 |  |
| workbook | VARCHAR | 0.0% | federalelections2016.xlsx |  |
| sheet | VARCHAR | 0.0% | 11. Special Elections 2021-2023 |  |
| chamber | VARCHAR | 0.0% | H |  |
| sheet_kind | VARCHAR | 0.0% | regular |  |
| sheet_row | INTEGER | 0.0% | 10 |  |
| state_abbr | VARCHAR | 1.8% | * These candidates were nominated by special caucus/convention, in accordance... |  |
| state_abbr_norm | VARCHAR | 1.8% | * These candidates were nominated by special caucus/convention, in accordance... |  |
| state_name | VARCHAR | 1.8% | Alabama |  |
| district_raw | VARCHAR | 6.1% |   |  |
| district_norm | VARCHAR | 6.2% | 00 |  |
| party_norm | VARCHAR | 19.5% | AAP |  |
| term_type | VARCHAR | 98.4% | full |  |
| fec_id_raw | VARCHAR | 0.8% | 	H0AZ05193  |  |
| fec_id_clean | VARCHAR | 41.9% | H0AK00113 |  |
| incumbent_raw | VARCHAR | 90.8% |   |  |
| name_first | VARCHAR | 39.7% |   |  |
| name_last | VARCHAR | 33.5% |   |  |
| name_combined | VARCHAR | 31.3% |   |  |
| total_votes_raw | VARCHAR | 75.3% | District Votes: |  |
| party_raw | VARCHAR | 19.5% |   |  |
| is_combined_total_line | BOOLEAN | 0.0% | false |  |
| primary_votes_raw | VARCHAR | 22.3% |   |  |
| primary_votes | BIGINT | 28.8% | 0 |  |
| primary_pct | DOUBLE | 52.3% | 0.0 |  |
| runoff_votes_raw | VARCHAR | 98.1% | 10054 |  |
| primary_runoff_votes | BIGINT | 98.1% | 10054 |  |
| primary_runoff_pct | DOUBLE | 99.1% | 0.24045840581193084 |  |
| general_votes_raw | VARCHAR | 56.2% |              |  |
| general_votes | BIGINT | 56.2% | 1 |  |
| general_pct | DOUBLE | 66.8% | 0.0 |  |
| ge_runoff_votes_raw | VARCHAR | 99.7% | 10467 |  |
| ge_runoff_votes | BIGINT | 99.7% | 10467 |  |
| ge_runoff_pct | DOUBLE | 99.8% | 0.2853400642691243 |  |
| combined_votes_raw | VARCHAR | 97.2% | 0 |  |
| combined_votes | BIGINT | 97.2% | 0 |  |
| combined_pct | DOUBLE | 97.2% | 0.009420283382608204 |  |
| pe_winner_raw | VARCHAR | 89.1% | # |  |
| ge_winner_raw | VARCHAR | 89.4% | ** |  |
| footnotes | VARCHAR | 92.5% |  *  A special general runoff election was held on November 27, 2018. |  |
| rcv1_votes_raw | VARCHAR | 99.9% | 112101 |  |
| rcv1_votes | BIGINT | 99.9% | 112101 |  |
| rcv1_pct | DOUBLE | 100.0% | 0.018893453620520882 |  |
| rcv2_votes_raw | VARCHAR | 99.9% | 0 |  |
| rcv2_votes | BIGINT | 99.9% | 0 |  |
| rcv2_pct | DOUBLE | 100.0% | 0.0 |  |
| rcv3_votes_raw | VARCHAR | 99.9% | 0 |  |
| rcv3_votes | BIGINT | 99.9% | 0 |  |
| rcv3_pct | DOUBLE | 100.0% | 0.0 |  |
| vacancy_member | VARCHAR | 97.1% | Alcee L. Hastings (D)- |  |
| special_dates_footnotes | VARCHAR | 98.5% | # Al Gross finished third in the special primary election, but withdrew on Ju... |  |
| additional_footnotes | VARCHAR | 99.9% | **  Alaska utilized a Ranked Choice Voting (RCV) method for the special gener... |  |
| extras_json | VARCHAR | 100.0% |  |  |
| row_kind | VARCHAR | 0.0% | ballot_line |  |
| term_type_effective | VARCHAR | 98.4% | full |  |

## ie_candidate_summary

Independent expenditures (outside spending) aggregated per candidate, cycle, support/oppose flag and election type, from the itemized IE records in the pinned fec database. Filings superseded by a later amendment are removed before aggregation so amended spending is counted once. IE dollars are spending BY OTHER committees about a candidate; they are never part of, and must never be added to, the candidate committee receipts or disbursements in the finance_* tables. Support and oppose rows must never be netted or summed together. Amounts are as filed: the FEC bulk file contains a few facially erroneous filings (multi-billion-dollar self-reported F5 records, visible here as aggregates with tiny n_records and impossible totals, e.g. cand_id H2NY05118 in 2022); they are kept verbatim and never repaired, so bound or inspect outliers before summing across candidates.

Rows: 5,933

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| cycle | INTEGER | 0.0% | 2016 |  |
| cand_id | VARCHAR | 1.2% | H0AL01055 |  |
| sup_opp | VARCHAR | 0.0% |  |  |
| sup_opp_label | VARCHAR | 0.0% |  |  |
| ele_type | VARCHAR | 0.1% | 2 |  |
| cand_name | VARCHAR | 0.0% | ,  |  |
| n_records | BIGINT | 0.0% | 1 |  |
| total_amount | DOUBLE | 0.0% | 0.0 |  |
| n_spending_committees | BIGINT | 0.0% | 1 |  |
| first_exp_date | DATE | 8.5% | 2015-01-03 |  |
| last_exp_date | DATE | 8.5% | 2015-01-28 |  |

## party_labels

The per-cycle "Guide to Party Labels" sheets of the FEC workbooks: ballot label abbreviation to name, 2016-2022. The label may not represent a party organization.

Rows: 347

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| cycle | INTEGER | 0.0% | 2016 |  |
| workbook | VARCHAR | 0.0% | federalelections2016.xlsx |  |
| sheet | VARCHAR | 0.0% | 14. 2020 Party Labels |  |
| sheet_row | INTEGER | 0.0% | 10 |  |
| abbreviation | VARCHAR | 0.0% | AAP |  |
| label | VARCHAR | 0.0% | Alaskan Independence |  |

## president_2024_cells

Byte-faithful cell-level copy of the FEC OFFICIAL 2024 PRES GE RESULTS sheet (value, row, column, header label, italic flag). The italic flag is the source's own marker for write-in votes.

Rows: 704

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| cell_id | BIGINT | 0.0% | 1 |  |
| workbook | VARCHAR | 0.0% | 2024presgeresults.xlsx |  |
| sheet | VARCHAR | 0.0% | OFFICIAL 2024 PRES GE RESULTS |  |
| sheet_row | INTEGER | 0.0% | 10 |  |
| sheet_col | INTEGER | 0.0% | 1 |  |
| col_letter | VARCHAR | 0.0% | A |  |
| col_label | VARCHAR | 0.0% | AYYADURAI |  |
| value | VARCHAR | 0.0% | *Source:  |  |
| is_italic | BOOLEAN | 0.0% | false |  |

## president_state_results

Official FEC presidential general-election results by state and candidate for 2016, 2020 and 2024 (2024 from the separate FEC OFFICIAL 2024 PRES GE RESULTS workbook, reshaped from its state-by-candidate matrix; write-in vote cells are italic in that source and carried as is_writein_votes). Combined-party totals (NY fusion) are separate columns, never added to constituent lines.

Rows: 2,067

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| pres_result_id | BIGINT | 0.0% | 1 |  |
| cycle | INTEGER | 0.0% | 2016 |  |
| source_file | VARCHAR | 0.0% | 2024presgeresults.xlsx |  |
| source_sheet | VARCHAR | 0.0% | 2016 Pres General Results |  |
| source_row | INTEGER | 0.0% | 10 |  |
| state_abbr | VARCHAR | 0.0% | AK |  |
| state_name | VARCHAR | 24.2% | Alabama |  |
| fec_id_raw | VARCHAR | 24.3% | P00003392 |  |
| fec_cand_id | VARCHAR | 45.9% | P00003392 | fec_candidates_snapshot.CAND_ID (with cycle) |
| candidate_name | VARCHAR | 10.1% | "Christ," Jesus  |  |
| name_first | VARCHAR | 34.6% | "Rocky" Roque |  |
| name_last | VARCHAR | 10.1% | "Christ" |  |
| party_label | VARCHAR | 26.9% | ADP |  |
| general_votes | BIGINT | 10.3% | 1 |  |
| general_pct | DOUBLE | 31.9% | 0.00010042778232714823 |  |
| combined_party_votes | BIGINT | 99.7% | 3251997 |  |
| combined_party_pct | DOUBLE | 99.7% | 0.37739926407075614 |  |
| winner_raw | VARCHAR | 92.3% | W |  |
| electoral_votes | BIGINT | 89.7% | 1 |  |
| footnotes | VARCHAR | 99.8% | *  Maine distributes its electoral votes proportionally.  3 votes were cast f... |  |
| is_writein_votes | BOOLEAN | 0.0% | false |  |
| is_state_total_row | BOOLEAN | 0.0% | false |  |
| state_total_votes | BIGINT | 92.4% | 10893752 |  |
| ge_date_raw | VARCHAR | 0.0% | 11/05/2024 |  |
| is_national_row | BOOLEAN | 0.0% | false |  |

## sources

Every input file of this build: URL, SHA-256, bytes, retrieval timestamp (UTC) and role. The two FEC bulk data-dictionary text files are byte-identical upstream (same SHA-256).

Rows: 27

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| file_name | VARCHAR | 0.0% | 2024congressgecands.xlsx |  |
| url | VARCHAR | 0.0% | https://clerk.house.gov/member_info/electionInfo/2024/statistics2024.pdf |  |
| role | VARCHAR | 0.0% | bridge-source |  |
| bytes | BIGINT | 3.7% | 11645 |  |
| sha256 | VARCHAR | 3.7% | 1ec124d762ca3e7c14ab056b2929ef63af6aebbc757c62e531b90b55f01c15b5 |  |
| retrieved_utc | TIMESTAMP | 0.0% | 2026-12-22 19:00:00 |  |

## workbook_notes

Verbatim publication-information sheets of the four FEC workbooks (methodology, sourcing and compilation notes).

Rows: 192

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| cycle | INTEGER | 0.0% | 2016 |  |
| workbook | VARCHAR | 0.0% | federalelections2016.xlsx |  |
| sheet | VARCHAR | 0.0% | 1. 2020 Publication Information |  |
| sheet_row | INTEGER | 0.0% | 1 |  |
| sheet_col | INTEGER | 0.0% | 1 |  |
| text | VARCHAR | 0.0% | "2016 General Election Votes Cast by Party" and  |  |
