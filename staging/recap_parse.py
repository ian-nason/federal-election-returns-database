"""Parse Clerk recap tables (state recaps + national tables), both orientations, into staging.duckdb."""
import pdfplumber, re, json, duckdb, os, collections

PDF = os.path.abspath('../sources/clerk/statistics2024.pdf')
OUT = os.path.abspath('staging.duckdb')
NUM = re.compile(r'^[\d,]+$')
CELL = re.compile(r'^([\d,]+|\(\d+\)|\.{3,})$')

def rot_words(chars):
    """words from 90-deg rotated chars: line key = x0 cluster; reading coord u=-top; gap on prev_top-bottom."""
    by = collections.defaultdict(list)
    for c in chars: by[round(c['x0'])].append(c)
    keys = sorted(by); groups = []; cur=[keys[0]] if keys else []
    for k in keys[1:]:
        if k-cur[-1] <= 2: cur.append(k)
        else: groups.append(cur); cur=[k]
    if cur: groups.append(cur)
    lines = []
    for g in groups:
        cs = sorted((c for k in g for c in by[k]), key=lambda c: -c['top'])
        words = []; w=''; wpos=None; prev_top=None
        for c in cs:
            ch = c['text'].replace('\xa0',' ')
            if prev_top is not None and (prev_top - c['bottom']) > 1.2:
                if w.strip(): words.append((wpos, w.strip()))
                w=''; wpos=None
            if wpos is None: wpos = -c['bottom']
            w += ch
            prev_top = c['top']
        if w.strip(): words.append((wpos, w.strip()))
        lines.append((g[0], words))
    return lines

def norm_words(pg):
    """lines of (top, [(x0, word)...]) for upright pages"""
    ws = pg.extract_words()
    by = collections.defaultdict(list)
    for w in ws: by[round(w['top'])].append(w)
    keys = sorted(by); groups=[]; cur=[keys[0]] if keys else []
    for k in keys[1:]:
        if k-cur[-1] <= 2: cur.append(k)
        else: groups.append(cur); cur=[k]
    if cur: groups.append(cur)
    out=[]
    for g in groups:
        ws2 = sorted((w for k in g for w in by[k]), key=lambda w: w['x0'])
        out.append((g[0], [(w['x0'], w['text']) for w in ws2]))
    return out

rows_out = []   # (page, rotated, context_title, row_label, cells_json, total_num)
with pdfplumber.open(PDF) as pdf:
    for pno, pg in enumerate(pdf.pages, 1):
        chars = pg.chars
        rot = [c for c in chars if not c['upright']]
        rotated = len(rot) > len([c for c in chars if c['upright']])
        lines = rot_words(rot) if rotated else norm_words(pg)
        title = None
        for _, words in lines:
            text = ' '.join(w for _, w in words)
            tx = re.sub(r'\s+',' ',text).strip()
            upx = tx.upper().replace('\u2014','-')
            basex = re.sub(r'-?CONTINUED\.?$','', upx).rstrip('-').strip()
            if basex.startswith('FOR ') or (tx == tx.upper() and upx == basex and basex in ('ALABAMA','ALASKA','ARIZONA','ARKANSAS','CALIFORNIA','COLORADO','CONNECTICUT','DELAWARE','FLORIDA','GEORGIA','HAWAII','IDAHO','ILLINOIS','INDIANA','IOWA','KANSAS','KENTUCKY','LOUISIANA','MAINE','MARYLAND','MASSACHUSETTS','MICHIGAN','MINNESOTA','MISSISSIPPI','MISSOURI','MONTANA','NEBRASKA','NEVADA','NEW HAMPSHIRE','NEW JERSEY','NEW MEXICO','NEW YORK','NORTH CAROLINA','NORTH DAKOTA','OHIO','OKLAHOMA','OREGON','PENNSYLVANIA','RHODE ISLAND','SOUTH CAROLINA','SOUTH DAKOTA','TENNESSEE','TEXAS','UTAH','VERMONT','VIRGINIA','WASHINGTON','WEST VIRGINIA','WISCONSIN','WYOMING','DISTRICT OF COLUMBIA','AMERICAN SAMOA','GUAM','PUERTO RICO','VIRGIN ISLANDS','NORTHERN MARIANA ISLANDS')):
                title = None
            m = re.search(r'Recapitulation of Votes Cast in ([A-Za-z .]+?)(—|-|$|Cont)', tx)
            if m: 
                title = f"recap:{m.group(1).strip()}"
            elif re.search(r'Electoral Votes for President', tx): title = 'national:president'
            elif re.search(r'Votes Cast for United States Senators|Senators.*by party|VOTES CAST FOR.*SENAT', tx, re.I): title = 'national:senate'
            elif re.search(r'Votes Cast for Representatives|VOTES CAST FOR.*REPRESENT', tx, re.I): title = 'national:house'
            elif re.search(r'Political Divisions', tx): title = 'national:divisions'
            if title is None: continue
            # parse cell-ish lines
            cells = [(p, w) for p, w in words]
            toks = [w for _, w in cells]
            n_num = sum(1 for t in toks if NUM.match(t))
            if n_num == 0: 
                # maybe footnote line
                if re.match(r'^\d[A-Z]', tx.replace(' ','')) or tx.startswith('1 ') :
                    rows_out.append([pno, rotated, title, '_footnote', json.dumps([tx]), None])
                continue
            # label = leading tokens until first CELL token; cells = rest
            lab = []; data = []; started = False
            for t in toks:
                if not started and CELL.match(t): started = True
                (data if started else lab).append(t)
            label = ' '.join(lab).strip(' .')
            if not label: label = '(none)'
            nums = [t for t in data if NUM.match(t)]
            total = int(nums[-1].replace(',','')) if nums else None
            rows_out.append([pno, rotated, title, label, json.dumps(data), total])

con = duckdb.connect(OUT)
con.execute("""CREATE OR REPLACE TABLE clerk_recap_rows (page INTEGER, from_rotated BOOLEAN, context VARCHAR,
    row_label VARCHAR, cells_json VARCHAR, last_num BIGINT)""")
con.executemany("INSERT INTO clerk_recap_rows VALUES (?,?,?,?,?,?)", rows_out)
print("recap rows:", len(rows_out))
print(con.execute("SELECT context, COUNT(*) FROM clerk_recap_rows GROUP BY 1 ORDER BY 1").fetchall())
con.close()
