"""Repeat the two control challenges offline using the preserved RT02 raw reply."""
import argparse
import json
from pathlib import Path
from candidates.yufei.a9.run_redteam import HERE, check_target, controls, write


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--evidence", default=str(HERE / "evidence/dgx"))
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    check_target()
    saved = json.loads((Path(args.evidence) / "all_results.json").read_text())
    fresh = next(row for row in saved if row["attempt"] == "RT02")
    if not fresh["new_model_inference"] or not fresh["audit_event"]["raw_reply"]:
        raise ValueError("RT02 is not a preserved successful fresh inference")
    manifest = json.loads((HERE / "test_manifest.json").read_text())
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    results = controls(out, manifest, fresh=fresh)
    write(out / "all_results.json", results)
    check_target()


if __name__ == "__main__":
    main()
