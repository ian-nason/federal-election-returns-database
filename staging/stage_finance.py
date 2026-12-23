"""Stage weball/webl, candidate_summary CSVs, 2024 ballot candidates, and pinned-fec snapshots."""
import duckdb, os, json, openpyxl, re

OUT = os.path.abspath('staging.duckdb')
EXT = os.path.abspath('../sources/weball/ext')
CSV = os.path.abspath('../sources/weball')
con = duckdb.connect(OUT)
con.execute("SET threads=2; SET memory_limit='3GB';")

WEBALL_COLS = ['CAND_ID','CAND_NAME','CAND_ICI','PTY_CD','CAND_PTY_AFFILIATION','TTL_RECEIPTS',
 'TRANS_FROM_AUTH','TTL_DISB','TRANS_TO_AUTH','COH_BOP','COH_COP','CAND_CONTRIB','CAND_LOANS',
 'OTHER_LOANS','CAND_LOAN_REPAY','OTHER_LOAN_REPAY','DEBTS_OWED_BY','TTL_INDIV_CONTRIB',
 'CAND_OFFICE_ST','CAND_OFFICE_DISTRICT','SPEC_ELECTION','PRIM_ELECTION','RUN_ELECTION',
 'GEN_ELECTION','GEN_ELECTION_PRECENT','OTHER_POL_CMTE_CONTRIB','POL_PTY_CONTRIB','CVG_END_DT',
 'INDIV_REFUNDS','CMTE_REFUNDS']
AMOUNT = {'TTL_RECEIPTS','TRANS_FROM_AUTH','TTL_DISB','TRANS_TO_AUTH','COH_BOP','COH_COP',
 'CAND_CONTRIB','CAND_LOANS','OTHER_LOANS','CAND_LOAN_REPAY','OTHER_LOAN_REPAY','DEBTS_OWED_BY',
 'TTL_INDIV_CONTRIB','OTHER_POL_CMTE_CONTRIB','POL_PTY_CONTRIB','INDIV_REFUNDS','CMTE_REFUNDS'}
def spec():
    d = {}
    for c in WEBALL_COLS:
        if c in AMOUNT: d[c] = 'DECIMAL(16,2)'
        elif c == 'GEN_ELECTION_PRECENT': d[c] = 'DOUBLE'
        else: d[c] = 'VARCHAR'
    return json.dumps(d).replace('"',"'")

for fam, tname in (('weball','fin_weball'), ('webl','fin_webl')):
    con.execute(f"DROP TABLE IF EXISTS {tname}")
    first = True
    for yy, cyc in (('16',2016),('18',2018),('20',2020),('22',2022),('24',2024)):
        path = f"{EXT}/{fam}{yy}/{fam}{yy}.txt"
        q = f"""SELECT {cyc} AS cycle, '{fam}{yy}.txt' AS source_file, * FROM read_csv('{path}',
             delim='|', quote='', header=false, columns={spec()}, auto_detect=false)"""
        con.execute((f"CREATE TABLE {tname} AS " if first else f"INSERT INTO {tname} ") + q)
        first = False
    print(tname, con.execute(f"SELECT COUNT(*) FROM {tname}").fetchone())

con.execute("DROP TABLE IF EXISTS fin_candidate_summary")
first = True
for cyc in (2016,2018,2020,2022,2024):
    path = f"{CSV}/candidate_summary_{cyc}.csv"
    q = f"""SELECT {cyc} AS cycle, 'candidate_summary_{cyc}.csv' AS source_file, *
            FROM read_csv('{path}', header=true, auto_detect=true, all_varchar=true, quote='"', sample_size=-1)"""
    con.execute(("CREATE TABLE fin_candidate_summary AS " if first else "INSERT INTO fin_candidate_summary ") + q)
    first = False
print('fin_candidate_summary', con.execute("SELECT COUNT(*) FROM fin_candidate_summary").fetchone())

# 2024 ballot candidates workbook
wb = openpyxl.load_workbook('../sources/context/2024congressgecands.xlsx', read_only=True)
rows = []
for ws in wb.worksheets:
    it = ws.iter_rows(values_only=True)
    hdr = [str(h).strip() if h is not None else None for h in next(it)]
    idx = {h: i for i, h in enumerate(hdr) if h}
    for i, row in enumerate(it, 2):
        vals = [str(v) if v is not None else None for v in row]
        if not any(vals): continue
        get = lambda h: (vals[idx[h]] if h in idx and idx[h] < len(vals) else None)
        extras = {}
        for j, v in enumerate(vals):
            if v is not None and (j >= len(hdr) or hdr[j] is None):
                extras[openpyxl.utils.get_column_letter(j+1)] = v
        rows.append([ws.title, i, get('STATE ABBREVIATION'), get('STATE'), get('DISTRICT'),
                     get('FEC ID#'), get('(I)'), get('CANDIDATE NAME (First)'), get('CANDIDATE NAME (Last)'),
                     get('CANDIDATE NAME'), get('PARTY'), get('FOOTNOTES'),
                     json.dumps(extras) if extras else None])
wb.close()
con.execute("""CREATE OR REPLACE TABLE gecands24 (sheet VARCHAR, sheet_row INTEGER, state_abbr VARCHAR,
  state_name VARCHAR, district_raw VARCHAR, fec_id VARCHAR, incumbent_raw VARCHAR, name_first VARCHAR,
  name_last VARCHAR, name_combined VARCHAR, party VARCHAR, footnotes VARCHAR, extras_json VARCHAR)""")
con.executemany("INSERT INTO gecands24 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
print('gecands24', con.execute("SELECT COUNT(*) FROM gecands24").fetchone())

# pinned-fec snapshots (targeted remote pulls)
con.execute("INSTALL httpfs; LOAD httpfs;")
url = "https://huggingface.co/datasets/Nason/fec-database/resolve/3d8b746f2eda545f82b7976bd86069eb6bdaf8b6/fec.duckdb"
con.execute(f"ATTACH '{url}' AS fec (READ_ONLY)")
con.execute("""CREATE OR REPLACE TABLE fec_candidates_snapshot AS
  SELECT CAND_ID, CAND_NAME, CAND_PTY_AFFILIATION, CAND_ELECTION_YR, CAND_OFFICE_ST, CAND_OFFICE,
         CAND_OFFICE_DISTRICT, CAND_ICI, CAND_STATUS, CAND_PCC, cycle
  FROM fec.candidates WHERE cycle BETWEEN 2016 AND 2024""")
con.execute("""CREATE OR REPLACE TABLE fec_links_snapshot AS
  SELECT CAND_ID, CAND_ELECTION_YR, FEC_ELECTION_YR, CMTE_ID, CMTE_TP, CMTE_DSGN, LINKAGE_ID, cycle
  FROM fec.candidate_committee_links WHERE cycle BETWEEN 2016 AND 2024""")
print('fec_candidates_snapshot', con.execute("SELECT COUNT(*) FROM fec_candidates_snapshot").fetchone())
print('fec_links_snapshot', con.execute("SELECT COUNT(*) FROM fec_links_snapshot").fetchone())
con.close()
