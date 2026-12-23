#!/usr/bin/env python3
"""Publish federal_election_returns.duckdb as an exact-identity release.

datapond-build >=0.1.6 ``publish_release``: reader checks with the released
Python and R duckdb clients run before upload; database + DICTIONARY.md +
release-manifest.json go in one commit, then the card pinned to that immutable
revision; every file is verified at the final revision by content identity.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import duckdb

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/home/inason/datapond-maintenance/datapond-build/src")

import datapond_build.publish as pub  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=REPO / "federal_election_returns.duckdb")
    ap.add_argument("--build-receipt", type=Path, default=REPO / "evidence/build-receipt.json")
    ap.add_argument("--manifest-out", type=Path, default=REPO / "evidence/release-manifest.json")
    ap.add_argument("--coverage", default="2016-11-08..2024-11-05 general elections "
                    "(5 cycles; finance summaries and IEs 2016-2024)")
    a = ap.parse_args()

    build = json.loads(a.build_receipt.read_text(encoding="utf-8"))
    if not isinstance(build, dict) or not build.get("built_at"):
        raise SystemExit(f"{a.build_receipt}: not a construction receipt with built_at")

    spec = pub.load_card_spec(REPO / "card.yaml")
    assert spec.viewer is False, "the dataset viewer must stay disabled"
    dataset_id = pub.resolve_dataset_id(spec)
    assert dataset_id == "federal-election-returns", dataset_id

    # source identities straight out of the artifact's own sources table
    con = duckdb.connect(str(a.db), read_only=True)
    src_rows = con.execute(
        "SELECT file_name, url, role, bytes, sha256 FROM sources ORDER BY file_name").fetchall()
    con.close()
    sources_manifest = {
        "note": ("Official FEC Federal Elections workbooks, the Clerk of the House 2024 "
                 "statistics PDF, FEC weball/webl/candidate-summary bulk files, and the "
                 "pinned Nason/fec-database revision for the candidate master, committee "
                 "links and independent expenditures. Each file's URL, byte size and "
                 "SHA-256 are pinned in the in-database sources table."),
        "files": [{"file_name": f, "url": u, "role": r, "bytes": b, "sha256": s}
                  for f, u, r, b, s in src_rows],
    }
    coverage = {"data_date_range": a.coverage, "last_rebuilt": build["built_at"][:10]}

    result = pub.publish_release(
        a.db, spec,
        dictionary_path=REPO / "DICTIONARY.md",
        dataset_id=dataset_id,
        sources=sources_manifest,
        coverage=coverage,
        build=build,
        changelog_path=REPO / "CHANGELOG.md",
        manifest_out=a.manifest_out,
        rscript="/home/inason/miniconda3/envs/datapond-r/bin/Rscript",
    )
    schema = result.manifest["schema"]
    assert schema["tables"] == 21, schema["tables"]
    assert sorted(result.manifest["schema"].get("views", [])) == [
        "v_candidate_finance", "v_contest_winners",
        "v_general_candidate_results", "v_house_state_party_cycle"], result.manifest["schema"].get("views")
    assert result.manifest["build"]["built_at"] == build["built_at"]

    print(f"RELEASE revision={result.revision} data_revision={result.data_revision}")
    print(f"tables={schema['tables']} total_rows={schema['total_rows']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
