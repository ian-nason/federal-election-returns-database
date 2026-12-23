"""Parse Clerk statistics2024.pdf candidate lines + recap tables into staging.duckdb."""
import pdfplumber, re, json, duckdb, os, collections

PDF = os.path.abspath('../sources/clerk/statistics2024.pdf')
OUT = os.path.abspath('staging.duckdb')

STATES = {
 'ALABAMA':'AL','ALASKA':'AK','ARIZONA':'AZ','ARKANSAS':'AR','CALIFORNIA':'CA','COLORADO':'CO',
 'CONNECTICUT':'CT','DELAWARE':'DE','FLORIDA':'FL','GEORGIA':'GA','HAWAII':'HI','IDAHO':'ID',
 'ILLINOIS':'IL','INDIANA':'IN','IOWA':'IA','KANSAS':'KS','KENTUCKY':'KY','LOUISIANA':'LA',
 'MAINE':'ME','MARYLAND':'MD','MASSACHUSETTS':'MA','MICHIGAN':'MI','MINNESOTA':'MN','MISSISSIPPI':'MS',
 'MISSOURI':'MO','MONTANA':'MT','NEBRASKA':'NE','NEVADA':'NV','NEW HAMPSHIRE':'NH','NEW JERSEY':'NJ',
 'NEW MEXICO':'NM','NEW YORK':'NY','NORTH CAROLINA':'NC','NORTH DAKOTA':'ND','OHIO':'OH','OKLAHOMA':'OK',
 'OREGON':'OR','PENNSYLVANIA':'PA','RHODE ISLAND':'RI','SOUTH CAROLINA':'SC','SOUTH DAKOTA':'SD',
 'TENNESSEE':'TN','TEXAS':'TX','UTAH':'UT','VERMONT':'VT','VIRGINIA':'VA','WASHINGTON':'WA',
 'WEST VIRGINIA':'WV','WISCONSIN':'WI','WYOMING':'WY','DISTRICT OF COLUMBIA':'DC','AMERICAN SAMOA':'AS',
 'GUAM':'GU','NORTHERN MARIANA ISLANDS':'MP','PUERTO RICO':'PR','VIRGIN ISLANDS':'VI',
 'U.S. VIRGIN ISLANDS':'VI','COMMONWEALTH OF THE NORTHERN MARIANA ISLANDS':'MP',
}
SECTIONS = {
 'FOR PRESIDENTIAL ELECTORS':'P', 'FOR UNITED STATES SENATOR':'S',
 'FOR UNITED STATES REPRESENTATIVE':'H', 'FOR DELEGATE':'H', 'FOR RESIDENT COMMISSIONER':'H',
}
PSEUDO = {'BLANK','BLANKS','SCATTERING','SCATTERED','VOID','WRITE-IN','OTHER WRITE-INS','OTHERS',
 'CONTINUING BALLOTS','EXHAUSTED BALLOTS','UNDER VOTES','OVER VOTES','OVERVOTES','UNDERVOTES','INVALID',
 'NONE OF THESE CANDIDATES','TOTAL','TOTAL VOTES','BLANK AND VOID','NOT DESIGNATED','BLANK VOTES','VOID VOTES','ALL OTHERS','MISCELLANEOUS'}

VOTE_RE = re.compile(r'^(?:(\d{1,2})\.\s+)?(.*?)\s*\.{2,}\s*(?:([\d,]+)|\((\d+)\))\s*(\S{0,3})$')

def run():
    results = []    # candidate/pseudo lines
    recap_words = []  # per recap page: words for later table parse
    unparsed = []
    state = None; section = None; special = None; district = None
    in_recap = False
    last_entry_idx = None
    with pdfplumber.open(PDF) as pdf:
        for pno, pg in enumerate(pdf.pages, 1):
            # rotated pages: reconstruct lines from chars
            chars = pg.chars
            rot = [c for c in chars if not c['upright']]
            upr = [c for c in chars if c['upright']]
            if len(rot) > len(upr):
                recap_words.append(pno)
                continue
            t = pg.extract_text(layout=False) or ''
            text_lines = t.split('\n')
            rotated = False
            i = 0
            pending = None  # wrapped line buffer
            for raw in text_lines:
                ln = raw.strip()
                if not ln: continue
                up = ln.upper().replace('\u2014','-')
                nospace = re.sub(r'[^A-Z]','', up)
                if nospace.startswith('ELECTORALVOTESFORPRESIDENT') or nospace.startswith('POLITICALDIVISIONS'):
                    section = None; in_recap = True
                    continue
                base = re.sub(r'-?CONTINUED\.?$','', up).rstrip('-').strip()
                # page number line
                if re.fullmatch(r'\d{1,3}', ln): continue
                # state header
                if base in STATES:
                    state = STATES[base]; in_recap = False
                    if not up.endswith('CONTINUED'):
                        section = None; special = None; district = None
                    pending = None
                    continue
                if base.startswith('RECAPITULATION OF'):
                    in_recap = True; pending = None
                    continue
                # section header
                sec_hit = None
                for s in SECTIONS:
                    if base == s or base.startswith(s):
                        sec_hit = s; break
                if sec_hit and 'RECAPITULATION' not in base:
                    section = SECTIONS[sec_hit]; in_recap = False
                    if not up.endswith('CONTINUED'):
                        special = None
                        district = None if section == 'H' else 'SEAT'
                    pending = None
                    continue
                m_term = re.fullmatch(r'\((For [^)]*term[^)]*)\)', ln)
                if m_term:
                    txt = m_term.group(1)
                    special = txt if 'unexpired' in txt.lower() else None
                    pending = None; continue
                if in_recap:
                    continue  # recap parsed from words separately
                if section is None:
                    # title page / front matter
                    continue
                if base in ('AT LARGE','AT-LARGE'):
                    district = 'AT LARGE'; pending = None; continue
                work = (pending + ' ' + ln) if pending else ln
                m = VOTE_RE.match(work)
                if not m:
                    # maybe wrapped: hold
                    if pending:
                        unparsed.append((pno, state, section, work)); pending = None
                    else:
                        pending = work
                    continue
                pending = None
                dnum, label, votes, fnref, trail = m.group(1), m.group(2).strip(), m.group(3), m.group(4), m.group(5).strip()
                if dnum: district = dnum
                lab_up = re.sub(r'\s+',' ', label.upper()).strip(' .')
                kind = 'candidate'; cand = None; party = None
                if lab_up in PSEUDO or (lab_up.startswith('WRITE-IN') and ',' not in label):
                    kind = 'pseudo'; party = None; cand = label
                elif ',' in label:
                    cand, party = label.rsplit(',', 1)
                    cand, party = cand.strip(), party.strip()
                else:
                    if section == 'P':
                        kind = 'party_total'; party = label
                    else:
                        kind = 'fusion_line'; party = label
                results.append([pno, rotated, state, section, special, district, kind, cand, party,
                                int(votes.replace(',','')) if votes else None, votes if votes else f'({fnref})',
                                (trail or None) if not fnref else (('fn:'+fnref) + (' '+trail if trail else '')), raw.strip()])
            # collect words for recap parsing
            if any('Recapitulation of' in (l or '') for l in text_lines) or rotated:
                recap_words.append(pno)
    return results, unparsed, recap_words

def rot_lines(rot):
    """Rebuild text lines from 90-degree rotated chars: line = x0 cluster, order = -top."""
    by_line = collections.defaultdict(list)
    for c in rot:
        by_line[round(c['x0'])].append(c)
    # merge adjacent x keys within 2pt
    keys = sorted(by_line)
    merged = []
    cur = [keys[0]]
    for k in keys[1:]:
        if k - cur[-1] <= 2: cur.append(k)
        else: merged.append(cur); cur = [k]
    merged.append(cur)
    out = []
    for grp in merged:
        chars = [c for k in grp for c in by_line[k]]
        chars.sort(key=lambda c: -c['top'])
        s = ''
        prev = None
        for c in chars:
            if prev is not None:
                gap = prev - c['bottom'] if False else (prev - c['top'])
            s += c['text']
            prev = c['top']
        out.append((grp[0], s))
    return out

if __name__ == '__main__':
    res, unp, rw = run()
    print("entries:", len(res), "unparsed:", len(unp), "recap pages:", len(rw))
    kinds = collections.Counter(r[6] for r in res)
    print(kinds)
    print("sample unparsed:")
    for u in unp[:25]: print("  ", u)
    con = duckdb.connect(OUT)
    con.execute("""CREATE OR REPLACE TABLE clerk_lines (page INTEGER, from_rotated BOOLEAN, state_abbr VARCHAR,
        section VARCHAR, special_note VARCHAR, district_raw VARCHAR, line_kind VARCHAR, candidate VARCHAR,
        party VARCHAR, votes BIGINT, votes_raw VARCHAR, trail_marker VARCHAR, source_line VARCHAR)""")
    con.executemany("INSERT INTO clerk_lines VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", res)
    con.close()
