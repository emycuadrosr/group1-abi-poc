#!/bin/bash
# A7 DGX check: authority gate tests + replay on the DGX, against commit 2580cdf.
# Copies the unchanged files from the A6 checkout (915bf67), adds the A7 files, verifies
# every file by sha256 against 2580cdf, then runs the tests and the replay.
set -e
SRC=~/abi8000/group1-abi-poc
WORK=~/abi8000/a7_dgx_check
PY=/opt/sps-ai-lab/venv-train/bin/python
HERE="$(cd "$(dirname "$0")" && pwd)"
rm -rf "$WORK"; mkdir -p "$WORK"/{src,tests,data,runs}
for f in src/__init__.py src/parser.py src/data_guard.py tests/__init__.py data/dev_sample_81.csv \
         runs/20261002T213121Z_baseline.jsonl runs/20261002T232853Z_baseline.jsonl; do
  cp "$SRC/$f" "$WORK/$f"; done
cp -r "$HERE"/src "$HERE"/tests "$HERE"/runs "$WORK"/
cd "$WORK"
echo "== integrity vs 2580cdf"; sha256sum -c "$HERE/MANIFEST_2580cdf.sha256"
echo "== host: $(hostname) | $(date -u +%Y-%m-%dT%H:%M:%SZ) | $($PY --version 2>&1)"
echo "== unit tests"; $PY -m unittest tests.test_authority_gate -v 2>&1 | tail -18
echo "== replay"; $PY -m src.replay_authority_gate | tee replay_dgx.txt
echo "== replay identical to committed output?"; diff -q replay_dgx.txt "$HERE/expected_replay.txt" && echo "IDENTICAL"
