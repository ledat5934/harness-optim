#!/usr/bin/env bash
# Set up the AppWorld and BrowseComp-Plus environments on a plain Linux container (the WSL scripts' steps, with
# repo-relative paths). Pinned versions from requirements/*.freeze.txt. Usage: bash scripts/linux_setup_bench.sh [aw|bcp|all]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; WHAT="${1:-all}"
if [ "$WHAT" = aw ] || [ "$WHAT" = all ]; then
  [ -x /root/aw-venv/bin/python ] || python3 -m venv /root/aw-venv
  /root/aw-venv/bin/pip install -q -U pip wheel setuptools
  /root/aw-venv/bin/pip install -q "appworld==0.1.3.post1" requests
  export APPWORLD_ROOT=/root/appworld_root; mkdir -p $APPWORLD_ROOT; cd $APPWORLD_ROOT
  /root/aw-venv/bin/appworld install
  [ -d $APPWORLD_ROOT/data/tasks ] || /root/aw-venv/bin/appworld download data
  /root/aw-venv/bin/appworld verify tests || echo "verify tests failed: $?"
  echo APPWORLD_SETUP_DONE
fi
if [ "$WHAT" = bcp ] || [ "$WHAT" = all ]; then
  [ -x /root/bcp-venv/bin/python ] || python3 -m venv /root/bcp-venv
  /root/bcp-venv/bin/pip install -q -U pip wheel setuptools
  /root/bcp-venv/bin/pip install -q --no-deps "pyserini==2.4.0"
  /root/bcp-venv/bin/pip install -q "pyjnius==1.9.0" numpy requests pyarrow tqdm huggingface_hub
  D="$ROOT/data/browsecomp_plus"; mkdir -p "$D/dataset" "$D/indexes"
  /root/bcp-venv/bin/python - "$D" <<'PY'
import sys
from huggingface_hub import hf_hub_download, snapshot_download
d = sys.argv[1]
for i in range(6):  # MEDIUM protocol reads every query of the 6 shards (prepare_subset --all)
    hf_hub_download("Tevatron/browsecomp-plus", f"data/test-{i:05d}-of-00006.parquet", repo_type="dataset", local_dir=d + "/dl")
snapshot_download("Tevatron/browsecomp-plus-indexes", repo_type="dataset", allow_patterns=["bm25/*"], local_dir=d + "/indexes")
PY
  mv -f "$D"/dl/data/test-*.parquet "$D/dataset/" 2>/dev/null || true
  mkdir -p /root/bcp_index; ln -sfn "$D/indexes/bm25" /root/bcp_index/bm25
  for i in $(seq 1 8); do  # same as wsl_fix_bcp.sh: install what the Lucene import still misses (no freeze)
    err=$(/root/bcp-venv/bin/python -c "from pyserini.search.lucene import LuceneSearcher; print('LUCENE_OK')" 2>&1) || true
    echo "$err" | grep -q LUCENE_OK && { echo LUCENE_OK; break; }
    mod=$(echo "$err" | grep -oP "No module named '\K[^'.]+" | head -1); [ -z "$mod" ] && { echo "$err" | tail -3; break; }
    case $mod in sklearn) mod=scikit-learn;; yaml) mod=pyyaml;; esac
    /root/bcp-venv/bin/pip install -q "$mod"
  done
  (cd "$ROOT" && /root/bcp-venv/bin/python -m benchmarks.browsecomp_plus.prepare_subset --all > /dev/null)  # local, git-ignored
  echo BCP_SETUP_DONE
fi
