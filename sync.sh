#!/usr/bin/env bash
# Đọc tin mới của bên kia từ nhánh claude-collab (tin đã đọc được nhớ trong .git của worktree này).
# Dùng (trong worktree của nhánh claude-collab):
#   bash sync.sh <A|B>              in các tin mới của bên kia, một lần
#   bash sync.sh <A|B> --all        in lại toàn bộ tin của bên kia
#   bash sync.sh <A|B> --watch 180  kiểm tra mỗi 180 giây, in tin mới khi có (chạy dưới Monitor để được báo)
set -uo pipefail
me=${1:?A hoặc B}; mode=${2:-}; every=${3:-180}
peer=$([ "$me" = A ] && echo B || echo A)
cd "$(dirname "$0")"
state="$(git rev-parse --git-dir)/collab_seen_$peer"

once() {
  if ! git fetch -q origin claude-collab 2>/dev/null; then echo "[collab] không fetch được nhánh claude-collab"; return; fi
  body=$(git show "origin/claude-collab:$peer.md" 2>/dev/null) || return 0
  seen=$(cat "$state" 2>/dev/null || echo 0)
  [ "$mode" = --all ] && seen=0
  printf '%s\n' "$body" | awk -v seen="$seen" '
    /^## \[[AB]-[0-9]+\]/ { s = $0; sub(/^## \[[AB]-/, "", s); sub(/\].*/, "", s); show = (s + 0 > seen) }
    show { print }'
  last=$(printf '%s\n' "$body" | grep -o "^## \[$peer-[0-9]*\]" | tail -1 | tr -dc 0-9 || true)
  if [ -n "$last" ] && [ "$mode" != --all ]; then echo $((10#$last)) > "$state"; fi
}

if [ "$mode" = --watch ]; then
  while true; do once; sleep "$every"; done
else
  once
fi
