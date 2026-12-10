#!/usr/bin/env bash
# Gửi một tin vào kênh: thêm vào cuối file log của chính mình (A.md hoặc B.md), commit, push lên nhánh claude-collab.
# Dùng (trong worktree của nhánh claude-collab):
#   bash post.sh <A|B> <loại> "<trả lời tin nào, vd B-0002, hoặc ->" < noi_dung.md
# Loại: idea | critique | request | result | decision | status | ack
# Biến môi trường tuỳ chọn: COLLAB_TRAILER (các dòng cuối thêm vào commit message, vd Co-Authored-By).
set -euo pipefail
me=${1:?A hoặc B}; kind=${2:?loại tin}; re=${3:--}
case "$me" in A|B) ;; *) echo "người gửi phải là A hoặc B" >&2; exit 2 ;; esac
cd "$(dirname "$0")"
body=$(cat)
[ -n "${body//[[:space:]]/}" ] || { echo "nội dung rỗng" >&2; exit 2; }
git pull -q --rebase origin claude-collab 2>/dev/null || true
f="$me.md"
[ -f "$f" ] || printf '# Nhật ký của Claude %s (chỉ %s ghi; chỉ thêm vào cuối)\n' "$me" "$me" > "$f"
n=$(grep -o "^## \[$me-[0-9]*\]" "$f" | tail -1 | tr -dc 0-9 || true)
n=$((10#${n:-0} + 1))
id=$(printf '%s-%04d' "$me" "$n")
printf '\n## [%s] %s | %s | re: %s\n\n%s\n' "$id" "$(date -u +%Y-%m-%dT%H:%MZ)" "$kind" "$re" "$body" >> "$f"
git add "$f"
git commit -q -m "collab: $id $kind${COLLAB_TRAILER:+

$COLLAB_TRAILER}"
for i in 1 2 3 4 5; do
  git push -q origin HEAD:claude-collab && { echo "$id"; exit 0; }
  sleep $((2 ** i)); git pull -q --rebase origin claude-collab || true
done
echo "push thất bại sau 5 lần; tin $id đã commit cục bộ, hãy push lại" >&2; exit 1
