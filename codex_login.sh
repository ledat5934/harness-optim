#!/usr/bin/env bash
# Nối một tài khoản ChatGPT (Codex) vào 9router cục bộ và ghi .env cho repo. Không in bí mật ra màn hình.
#   bash ../collab/codex_login.sh start                 in link đăng nhập: gửi link này cho NGƯỜI DÙNG
#   bash ../collab/codex_login.sh finish '<callback>'   người dùng dán lại URL http://localhost:1455/auth/callback?code=...
#   bash ../collab/codex_login.sh env                   tạo key 9router và ghi .env (gitignored) ở thư mục hiện tại
#   bash ../collab/codex_login.sh test                  gọi thử model của dự án
# Chạy từ thư mục gốc của repo harness-optim. Trạng thái tạm (cookie, verifier) nằm ở /root/.collab, quyền 600.
set -euo pipefail
S=/root/.collab; mkdir -p $S; chmod 700 $S
G=127.0.0.1:20128
login() {
  python3 -c "import json;print(json.dumps({'password': open('$S/9r_pass').read().strip()}))" |
    curl -s -m 10 -c $S/jar.txt -H 'content-type: application/json' -d @- $G/api/auth/login > /dev/null
  chmod 600 $S/jar.txt
}
case "${1:-}" in
  start)
    login
    curl -s -m 10 -b $S/jar.txt "$G/api/oauth/codex/authorize?redirect_uri=http%3A%2F%2Flocalhost%3A1455%2Fauth%2Fcallback" > $S/auth.json
    chmod 600 $S/auth.json
    python3 - <<'PY'
import json
d = json.load(open("/root/.collab/auth.json"))
url = d.get("authUrl") or d.get("url") or d.get("auth_url")
print("Gửi link này cho người dùng; họ đăng nhập ChatGPT rồi dán lại URL http://localhost:1455/auth/callback?... (trang báo lỗi là bình thường):")
print(url if url else f"không thấy link trong trả lời; các khoá: {sorted(d)}")
PY
    ;;
  finish)
    cb=${2:?dán URL callback}
    login
    python3 - "$cb" > $S/ex.json <<'PY'
import json, sys
from urllib.parse import urlparse, parse_qs
q = parse_qs(urlparse(sys.argv[1]).query)
a = json.load(open("/root/.collab/auth.json"))
print(json.dumps({"code": q["code"][0], "redirectUri": a.get("redirectUri") or "http://localhost:1455/auth/callback",
                  "codeVerifier": a.get("codeVerifier"), "state": q.get("state", [a.get("state")])[0]}))
PY
    chmod 600 $S/ex.json
    curl -s -m 30 -b $S/jar.txt -H 'content-type: application/json' -d @$S/ex.json $G/api/oauth/codex/exchange |
      python3 -c "import json,sys; d=json.load(sys.stdin); print('exchange:', 'OK' if not d.get('error') else d.get('error'))"
    rm -f $S/ex.json $S/auth.json
    ;;
  env)
    login
    [ -f .env ] && grep -q '^OPENROUTER_API_KEY=' .env && { echo ".env đã có key; không ghi đè"; exit 0; }
    git check-ignore -q .env || { echo ".env KHÔNG được gitignore: dừng" >&2; exit 1; }
    curl -s -m 10 -b $S/jar.txt -H 'content-type: application/json' -d '{"name":"harness-b"}' $G/api/keys > $S/key.json
    chmod 600 $S/key.json
    python3 - <<'PY'
import json
d = json.load(open("/root/.collab/key.json"))
k = d.get("key") or d.get("apiKey") or (d.get("data") or {}).get("key")
k = k.get("key") if isinstance(k, dict) else k
assert isinstance(k, str) and k, f"không thấy key trong trả lời (các khoá: {sorted(d)})"
with open(".env", "a", encoding="utf-8") as f:
    f.write(f"OPENROUTER_BASE_URL=http://127.0.0.1:20128/v1\nOPENROUTER_API_KEY={k}\nLLM_MODEL=cx/gpt-6-luna-low\nMAX_USD=50\n")
print(".env: đã ghi 4 biến (không in key)")
PY
    rm -f $S/key.json
    ;;
  test)
    set -a; . ./.env; set +a
    PYTHONPATH=$PWD python3 -c "
import llm; c = llm.LLM(); r = c.chat([{'role': 'user', 'content': 'Reply with the single word: ok'}], tag='smoke')
print('model:', c.model, '| reply:', (r.content or '').strip()[:20])"
    ;;
  *) echo "dùng: codex_login.sh start | finish '<callback-url>' | env | test" >&2; exit 2 ;;
esac
