"""Stage a compact independent-expenditure aggregate from the pinned fec database.

Itemized IE records, cycles 2016-2024. Filings superseded by a later amendment
(their file_num appears as another row's prev_file_num in the same cycle) are
removed before aggregating, so amended spending is counted once. Support (S) and
oppose (O) stay separate and are never combined with authorized campaign spending.
"""
import duckdb

PINNED_FEC = ('https://huggingface.co/datasets/Nason/fec-database/resolve/'
              '3d8b746f2eda545f82b7976bd86069eb6bdaf8b6/fec.duckdb')
con = duckdb.connect('staging.duckdb')
con.execute("INSTALL httpfs; LOAD httpfs")
con.execute(f"ATTACH '{PINNED_FEC}' AS fec (READ_ONLY)")
con.execute("""
CREATE OR REPLACE TABLE ie_cand_cycle AS
WITH ie AS (
  SELECT * FROM fec.independent_expenditures WHERE cycle BETWEEN 2016 AND 2024
),
superseded AS (
  SELECT DISTINCT cycle, prev_file_num AS file_num FROM ie
  WHERE prev_file_num IS NOT NULL AND TRIM(prev_file_num) NOT IN ('', '0')
),
live AS (
  SELECT ie.* FROM ie LEFT JOIN superseded s USING (cycle, file_num)
  WHERE s.file_num IS NULL
)
SELECT cycle, cand_id, upper(COALESCE(sup_opp, '')) AS sup_opp, ele_type,
       any_value(cand_name) AS cand_name,
       COUNT(*) AS n_records,
       SUM(exp_amo) AS total_amount,
       COUNT(DISTINCT spe_id) AS n_spending_committees,
       MIN(exp_date) AS first_exp_date,
       MAX(exp_date) AS last_exp_date
FROM live
GROUP BY 1, 2, 3, 4
""")
print('ie_cand_cycle:', con.execute('SELECT COUNT(*) FROM ie_cand_cycle').fetchone()[0])
con.close()
