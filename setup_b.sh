#!/usr/bin/env bash
# Dựng hạ tầng thí nghiệm cho Claude B trong container cloud của B (xem SETUP_B.md). Chạy từ thư mục gốc của repo
# harness-optim, trên nhánh làm việc của B (tạo từ claude-2/b4-v4-improve). Không đụng tới bí mật: mật khẩu 9router
# sinh ngẫu nhiên vào /root/.collab/9r_pass (ngoài repo), key 9router ghi vào .env (gitignored) ở bước codex_login.sh.
#   bash ../collab/setup_b.sh [base|aw|bcp|tb2|all]      (mặc định: base aw bcp; tb2 nặng, chạy riêng)
set -uo pipefail
REPO="$(pwd)"; WHAT="${1:-default}"
[ -f "$REPO/baselines/b4_comp.py" ] || { echo "chạy từ thư mục gốc của repo harness-optim" >&2; exit 2; }
mkdir -p /root/.collab && chmod 700 /root/.collab
step() { echo; echo "=== $* ==="; }

base() {
  step "Java 21 (pyserini cần) và công cụ"
  command -v java >/dev/null || { apt-get update -q && apt-get install -y -q openjdk-21-jdk-headless; }
  step "9router (cổng LLM cục bộ, 127.0.0.1:20128)"
  command -v 9router >/dev/null || npm i -g 9router
  [ -s /root/.collab/9r_pass ] || { head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' > /root/.collab/9r_pass; chmod 600 /root/.collab/9r_pass; }
  if ! curl -s -m 3 -o /dev/null 127.0.0.1:20128/; then
    (cd /tmp; INITIAL_PASSWORD=$(cat /root/.collab/9r_pass) setsid nohup 9router -H 127.0.0.1 -p 20128 -n --skip-update \
      > /root/9router.log 2>&1 < /dev/null &)
    for i in $(seq 1 40); do curl -s -m 2 -o /dev/null 127.0.0.1:20128/ && break; sleep 1; done
  fi
  curl -s -m 3 -o /dev/null -w "9router: HTTP %{http_code}\n" 127.0.0.1:20128/
  step "Python cho test offline"
  python3 -m pip install -q pytest requests 2>/dev/null || true
  (cd "$REPO" && python3 -m pytest -q tests/ 2>&1 | tail -2)
}

aw() { step "AppWorld (venv /root/aw-venv, dữ liệu /root/appworld_root)"; bash "$REPO/scripts/linux_setup_bench.sh" aw; }
bcp() { step "BrowseComp-Plus (venv /root/bcp-venv, chỉ mục BM25, tập con cục bộ gitignored)"; bash "$REPO/scripts/linux_setup_bench.sh" bcp; }

tb2() {
  step "Docker trong container (containerd + dockerd)"
  command -v dockerd >/dev/null || { apt-get update -q && apt-get install -y -q docker.io; }
  if ! pgrep -x containerd >/dev/null; then
    rm -f /run/containerd/containerd.sock
    (setsid nohup containerd > /tmp/containerd.log 2>&1 < /dev/null &); sleep 5
  fi
  if ! docker info >/dev/null 2>&1; then
    rm -f /var/run/docker.pid
    (setsid nohup dockerd > /tmp/dockerd.log 2>&1 < /dev/null &)
    for i in $(seq 1 60); do docker info >/dev/null 2>&1 && break; sleep 1; done
  fi
  docker info >/dev/null 2>&1 && echo "docker: OK" || echo "docker: KHÔNG chạy (xem /tmp/dockerd.log)"
  step "Bộ task Terminal-Bench 2.0 (định dạng Harbor) vào data/tb2/terminal-bench"
  T="$REPO/data/tb2/terminal-bench"
  if [ ! -d "$T" ] || [ "$(ls "$T" | wc -l)" -lt 80 ]; then
    mkdir -p "$REPO/data/tb2"
    git clone -q --depth 1 https://github.com/laude-institute/terminal-bench-2.git "$T" || echo "clone thất bại: tìm nguồn khác, xem SETUP_B.md"
  fi
  python3 - "$REPO" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1]); s = json.loads((root / "benchmarks/terminal_bench2/splits.json").read_text())
have = {p.name for p in (root / "data/tb2/terminal-bench").iterdir() if (p / "task.toml").exists()} if (root / "data/tb2/terminal-bench").exists() else set()
need = {t for k in ("train", "val", "test", "train2", "test2") for t in s.get(k, [])}
print(f"TB2: {len(have)} task có task.toml; thiếu {len(need - have)} trong {len(need)} task của protocol tb2mid")
PY
}

case "$WHAT" in
  default) base; aw; bcp ;;
  all) base; aw; bcp; tb2 ;;
  base|aw|bcp|tb2) "$WHAT" ;;
  *) echo "dùng: setup_b.sh [base|aw|bcp|tb2|all]" >&2; exit 2 ;;
esac
echo; echo "Bước tiếp theo: bash ../collab/codex_login.sh start   (đăng nhập Codex, cần người dùng bấm link)"
