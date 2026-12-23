"""Stage FEC results workbooks (2016-2022 + 2024 pres) into staging.duckdb, verbatim."""
import openpyxl, re, json, duckdb, os

SRC = os.path.abspath('../sources/fec_results')
OUT = os.path.abspath('staging.duckdb')

WB = {
 2016: 'federalelections2016.xlsx',
 2018: 'federalelections2018.xlsx',
 2020: 'federalelections2020.xlsx',
 2022: 'federalelections2022.xlsx',
}
HS_SHEETS = {
 2016: [('2016 US Senate Results by State','S','regular'),('2016 US House Results by State','H','regular')],
 2018: [('2018 US Senate Results by State','S','regular'),('2018 US House Results by State','H','regular'),('2019 NC 09 New Election','H','special_sheet')],
 2020: [('12. US Senate Results by State','S','regular'),('13. US House Results by State','H','regular'),('19. Special Elections 2019-2021','HS','special_sheet')],
 2022: [('7. US Senate Results by State','S','regular'),('8. US House Results by State','H','regular'),('11. Special Elections 2021-2023','HS','special_sheet')],
}
PRES_SHEETS = {2016: '2016 Pres General Results', 2020: '9. 2020 Pres General Results'}
PARTY_SHEETS = {2016:'2016 Party Labels',2018:'2018 Party Labels',2020:'14. 2020 Party Labels',2022:'9. 2022 Party Labels'}
PUB_SHEETS = {2016:'Publication Information',2018:'Publication Information',2020:'1. 2020 Publication Information',2022:'1. 2022 Publication Information'}
GE_SUMMARY = {2016:'Table 3. GEVotes for Pres, H, S',2018:'Table 1. GE Votes Cast',2020:'4. Table 3 GEVotefor Pres, H, S',2022:'2. Table 1 GE Vote for S & H'}

def norm(h):
    return re.sub(r'[^A-Z0-9]','', str(h).upper())

HS_MAP = [
 (r'^STATEABBREVIATION$','state_abbr'), (r'^STATE$','state_name'),
 (r'^D$|^DISTRICT$','district_raw'), (r'^FECID','fec_id_raw'),
 (r'^I$|INCUMBENTINDICATOR','incumbent_raw'),
 (r'^CANDIDATENAMEFIRST$','name_first'), (r'^CANDIDATENAMELAST$','name_last'),
 (r'^CANDIDATENAME$','name_combined'), (r'^TOTALVOTES$','total_votes_raw'),
 (r'^PARTY$','party_raw'), (r'^PRIMARYVOTES$','primary_votes_raw'), (r'^PRIMARY$','primary_pct_raw'),
 (r'^RUNOFFVOTES$','runoff_votes_raw'), (r'^RUNOFF$','runoff_pct_raw'),
 (r'^GENERALVOTES$','general_votes_raw'), (r'^GENERAL$','general_pct_raw'),
 (r'^GERUNOFFELECTIONVOTES','ge_runoff_votes_raw'), (r'^GERUNOFFELECTION(?!VOTES)','ge_runoff_pct_raw'),
 (r'^COMBINEDGEPARTYTOTALS','combined_votes_raw'), (r'^COMBINED(GEPARTY)?([A-Z]{2})*$','combined_pct_raw'),
 (r'^PEWINNERINDICATOR$|^SPECIALPE','pe_winner_raw'), (r'^GEWINNERINDICATOR$|^SPECIALGE','ge_winner_raw'),
 (r'^FOOTNOTES$','footnotes'), (r'^SPECIALELECTIONDATESANDFOOTNOTES$','special_dates_footnotes'),
 (r'^1STROUNDRCVVOTES$','rcv1_votes_raw'), (r'^1STROUNDRCV$','rcv1_pct_raw'),
 (r'^2NDROUNDRCVVOTES$','rcv2_votes_raw'), (r'^2NDROUNDRCV$','rcv2_pct_raw'),
 (r'^3RDROUNDRCVVOTES$','rcv3_votes_raw'), (r'^3RDROUNDRCV$','rcv3_pct_raw'),
 (r'^MEMBERWHOSEDEATH','vacancy_member'), (r'^ADDITIONALFOOTNOTES$','additional_footnotes'),
]
HS_COLS = [c for _,c in HS_MAP]

PRES_MAP = [
 (r'^FECID$','fec_id_raw'), (r'^STATE$','state_name'), (r'^STATEABBREVIATION$','state_abbr'),
 (r'^GENERALELECTIONDATE$','ge_date_raw'), (r'^FIRSTNAME$','name_first'), (r'^LASTNAME$','name_last'),
 (r'^LASTNAMEFIRST$','name_combined'), (r'^TOTALVOTES$','total_votes_raw'), (r'^PARTY$','party_raw'),
 (r'^GENERALRESULTS$','general_votes_raw'), (r'^GENERAL$','general_pct_raw'),
 (r'^TOTALVOTES#?$','total_votes_raw'), (r'^TOTALVOTES\d*$','total_votes_num_raw'),
 (r'^COMBINEDGEPARTYTOTALS','combined_votes_raw'), (r'^COMBINED$','combined_pct_raw'),
 (r'^WINNERINDICATOR$','winner_raw'), (r'^ELECTORALVOTES$','electoral_votes_raw'), (r'^FOOTNOTES$','footnotes'),
]
PRES_COLS = ['fec_id_raw','state_name','state_abbr','ge_date_raw','name_first','name_last','name_combined',
             'total_votes_raw','party_raw','general_votes_raw','general_pct_raw','total_votes_num_raw',
             'combined_votes_raw','combined_pct_raw','winner_raw','electoral_votes_raw','footnotes']

def cell_str(v):
    if v is None: return None
    if isinstance(v, float) and v.is_integer(): return str(int(v))
    return str(v)

def map_header(header_row, mapping, sheet):
    cols = {}
    for j, h in enumerate(header_row):
        if h is None: continue
        k = norm(h)
        if k in ('', '1'): continue
        if j == 0 and k == '1': continue
        hit = None
        for pat, name in mapping:
            if re.search(pat, k):
                hit = name; break
        if hit is None:
            raise SystemExit(f"UNMAPPED HEADER {h!r} (norm {k!r}) in {sheet}")
        if hit in cols.values() and hit != 'total_votes_raw':
            raise SystemExit(f"DUPLICATE MAP {hit} for {h!r} in {sheet}")
        cols[j] = hit
    return cols

con = duckdb.connect(OUT)
con.execute("SET threads=2; SET memory_limit='3GB';")

# ---------- House/Senate rows ----------
hs_rows = []
for cyc, sheets in HS_SHEETS.items():
    wb = openpyxl.load_workbook(os.path.join(SRC, WB[cyc]), read_only=True)
    for sheet, chamber, kind in sheets:
        ws = wb[sheet]
        it = ws.iter_rows(values_only=True)
        header = next(it)
        # pres-map special: none here
        cols = map_header(header, HS_MAP, f"{cyc}/{sheet}")
        ncols_hdr = len(header)
        for i, row in enumerate(it, 2):
            vals = {name: None for name in HS_COLS}
            extras = {}
            allnone = True
            for j, v in enumerate(row):
                if v is None: continue
                s = cell_str(v)
                if s is None or s == '': continue
                allnone = False
                if j == 0 and j not in cols:
                    continue  # ordinal col
                if j in cols:
                    vals[cols[j]] = s
                else:
                    extras[openpyxl.utils.get_column_letter(j+1)] = s
            if allnone: continue
            hs_rows.append([cyc, WB[cyc], sheet, chamber, kind, i] +
                           [vals[c] for c in HS_COLS] +
                           [json.dumps(extras, ensure_ascii=False) if extras else None])
    wb.close()

col_defs = ", ".join(f"{c} VARCHAR" for c in HS_COLS)
con.execute(f"CREATE OR REPLACE TABLE hs_rows (cycle INTEGER, workbook VARCHAR, sheet VARCHAR, chamber VARCHAR, sheet_kind VARCHAR, sheet_row INTEGER, {col_defs}, extras_json VARCHAR)")
con.executemany(f"INSERT INTO hs_rows VALUES ({','.join('?'*(6+len(HS_COLS)+1))})", hs_rows)
print("hs_rows:", len(hs_rows))

# ---------- Presidential GE rows 2016/2020 ----------
pres_rows = []
for cyc, sheet in PRES_SHEETS.items():
    wb = openpyxl.load_workbook(os.path.join(SRC, WB[cyc]), read_only=True)
    ws = wb[sheet]
    it = ws.iter_rows(values_only=True)
    header = next(it)
    cols = {}
    for j, h in enumerate(header):
        if h is None: continue
        k = norm(h)
        if k in ('','1'): continue
        name = None
        if k == 'FECID': name='fec_id_raw'
        elif k == 'STATE': name='state_name'
        elif k == 'STATEABBREVIATION': name='state_abbr'
        elif k == 'GENERALELECTIONDATE': name='ge_date_raw'
        elif k == 'FIRSTNAME': name='name_first'
        elif k == 'LASTNAME': name='name_last'
        elif k == 'LASTNAMEFIRST': name='name_combined'
        elif k == 'TOTALVOTES': name='total_votes_raw'
        elif k == 'PARTY': name='party_raw'
        elif k == 'GENERALRESULTS': name='general_votes_raw'
        elif k == 'GENERAL': name='general_pct_raw'
        elif k == 'TOTALVOTES#': name='total_votes_num_raw'
        elif k.startswith('COMBINEDGEPARTYTOTALS'): name='combined_votes_raw'
        elif k.startswith('COMBINED'): name='combined_pct_raw'
        elif k == 'WINNERINDICATOR': name='winner_raw'
        elif k == 'ELECTORALVOTES': name='electoral_votes_raw'
        elif k == 'FOOTNOTES': name='footnotes'
        else: raise SystemExit(f"UNMAPPED PRES HEADER {h!r} in {cyc}")
        cols[j] = name
    for i, row in enumerate(it, 2):
        vals = {c: None for c in PRES_COLS}
        extras = {}
        allnone = True
        for j, v in enumerate(row):
            if v is None: continue
            s = cell_str(v)
            if not s: continue
            allnone = False
            if j == 0 and j not in cols: continue
            if j in cols: vals[cols[j]] = s
            else: extras[openpyxl.utils.get_column_letter(j+1)] = s
        if allnone: continue
        pres_rows.append([cyc, WB[cyc], sheet, i] + [vals[c] for c in PRES_COLS] +
                         [json.dumps(extras, ensure_ascii=False) if extras else None])
    wb.close()
pcol_defs = ", ".join(f"{c} VARCHAR" for c in PRES_COLS)
con.execute(f"CREATE OR REPLACE TABLE pres_rows (cycle INTEGER, workbook VARCHAR, sheet VARCHAR, sheet_row INTEGER, {pcol_defs}, extras_json VARCHAR)")
con.executemany(f"INSERT INTO pres_rows VALUES ({','.join('?'*(4+len(PRES_COLS)+1))})", pres_rows)
print("pres_rows:", len(pres_rows))

# ---------- 2024 presidential wide sheet -> long cells with italics flag ----------
p24 = os.path.join(SRC, '2024presgeresults.xlsx')
wb = openpyxl.load_workbook(p24, read_only=False)  # need fonts
ws = wb['OFFICIAL 2024 PRES GE RESULTS']
hdr = [c.value for c in ws[1]]
cells = []
for i, row in enumerate(ws.iter_rows(min_row=2), 2):
    for j, c in enumerate(row):
        if c.value is None: continue
        s = cell_str(c.value)
        if not s: continue
        ital = bool(c.font and c.font.italic)
        col_label = cell_str(hdr[j]) if j < len(hdr) and hdr[j] is not None else None
        cells.append(['2024presgeresults.xlsx', 'OFFICIAL 2024 PRES GE RESULTS', i, j+1,
                      openpyxl.utils.get_column_letter(j+1), col_label, s, ital])
wb.close()
con.execute("CREATE OR REPLACE TABLE pres24_cells (workbook VARCHAR, sheet VARCHAR, sheet_row INTEGER, sheet_col INTEGER, col_letter VARCHAR, col_label VARCHAR, value VARCHAR, is_italic BOOLEAN)")
con.executemany("INSERT INTO pres24_cells VALUES (?,?,?,?,?,?,?,?)", cells)
print("pres24_cells:", len(cells))

# ---------- party labels ----------
plab = []
for cyc, sheet in PARTY_SHEETS.items():
    wb = openpyxl.load_workbook(os.path.join(SRC, WB[cyc]), read_only=True)
    ws = wb[sheet]
    for i, row in enumerate(ws.iter_rows(values_only=True), 1):
        vals = [cell_str(v) for v in row]
        for j in range(len(vals)-2):
            if vals[j+1] is not None and vals[j+1].strip() == '=' and vals[j] and vals[j+2]:
                plab.append([cyc, WB[cyc], sheet, i, vals[j].strip(), vals[j+2].strip()])
    wb.close()
con.execute("CREATE OR REPLACE TABLE party_labels_raw (cycle INTEGER, workbook VARCHAR, sheet VARCHAR, sheet_row INTEGER, abbreviation VARCHAR, label VARCHAR)")
con.executemany("INSERT INTO party_labels_raw VALUES (?,?,?,?,?,?)", plab)
print("party_labels_raw:", len(plab))

# ---------- publication info (verbatim text rows) ----------
pub = []
for cyc, sheet in PUB_SHEETS.items():
    wb = openpyxl.load_workbook(os.path.join(SRC, WB[cyc]), read_only=True)
    ws = wb[sheet]
    for i, row in enumerate(ws.iter_rows(values_only=True), 1):
        for j, v in enumerate(row):
            s = cell_str(v)
            if s: pub.append([cyc, WB[cyc], sheet, i, j+1, s])
    wb.close()
con.execute("CREATE OR REPLACE TABLE workbook_notes (cycle INTEGER, workbook VARCHAR, sheet VARCHAR, sheet_row INTEGER, sheet_col INTEGER, text VARCHAR)")
con.executemany("INSERT INTO workbook_notes VALUES (?,?,?,?,?,?)", pub)
print("workbook_notes:", len(pub))

# ---------- GE summary tabs (state totals) ----------
summ = []
for cyc, sheet in GE_SUMMARY.items():
    wb = openpyxl.load_workbook(os.path.join(WB and SRC, WB[cyc]), read_only=True)
    ws = wb[sheet]
    rows = [[cell_str(v) for v in r] for r in ws.iter_rows(values_only=True)]
    # find header row: first row whose first cell == 'State'
    hdr_i = next(i for i,r in enumerate(rows) if r and r[0] and r[0].strip()=='State')
    hdr = rows[hdr_i]
    for i in range(hdr_i+1, len(rows)):
        r = rows[i]
        if not r or not r[0]: continue
        st = r[0].strip()
        if len(st) > 2: break  # 'Total:' or notes
        for j in range(1, len(hdr)):
            if hdr[j] is None: continue
            label = hdr[j].strip()
            val = r[j] if j < len(r) else None
            summ.append([cyc, WB[cyc], sheet, i+1, st, label, val])
    # also capture total row
    for i in range(hdr_i+1, len(rows)):
        r = rows[i]
        if r and r[0] and r[0].strip().startswith('Total'):
            for j in range(1, len(hdr)):
                if hdr[j] is None: continue
                summ.append([cyc, WB[cyc], sheet, i+1, 'TOTAL', hdr[j].strip(), r[j] if j < len(r) else None])
            break
    wb.close()
con.execute("CREATE OR REPLACE TABLE ge_summary_raw (cycle INTEGER, workbook VARCHAR, sheet VARCHAR, sheet_row INTEGER, state_abbr VARCHAR, measure VARCHAR, value VARCHAR)")
con.executemany("INSERT INTO ge_summary_raw VALUES (?,?,?,?,?,?,?)", summ)
print("ge_summary_raw:", len(summ))

# ---------- 2016 presidential electoral votes (Table 2) ----------
wb = openpyxl.load_workbook(os.path.join(SRC, WB[2016]), read_only=True)
ws = wb['Table 2. Electoral &  Pop Vote']
ev_rows = []
hdr_seen = False
for i, row in enumerate(ws.iter_rows(values_only=True), 1):
    vals = [cell_str(v) for v in row]
    if not vals or vals[0] is None: continue
    st = vals[0].strip()
    if st == 'STATE': hdr_seen = True; continue
    if not hdr_seen or len(st) > 2: 
        if st.startswith('Total'):
            ev_rows.append([2016, 'Table 2. Electoral &  Pop Vote', i, 'TOTAL',
                            vals[1] if len(vals)>1 else None, vals[2] if len(vals)>2 else None])
        continue
    ev_rows.append([2016, 'Table 2. Electoral &  Pop Vote', i, st,
                    vals[1] if len(vals)>1 else None, vals[2] if len(vals)>2 else None])
wb.close()
con.execute("CREATE OR REPLACE TABLE pres16_ev (cycle INTEGER, sheet VARCHAR, sheet_row INTEGER, state_abbr VARCHAR, ev_trump_raw VARCHAR, ev_clinton_raw VARCHAR)")
con.executemany("INSERT INTO pres16_ev VALUES (?,?,?,?,?,?)", ev_rows)
print("pres16_ev:", len(ev_rows))

con.close()
print("staging done ->", OUT)
