#!/usr/bin/env bash
set -euo pipefail
api=http://127.0.0.1:8081
shorten() { curl -fsS -d 'url=example.org/post' "$api/short"; }
first=$(shorten)
second=$(shorten)
printf '%s\n' "$first" "$second"
link=$(python3 - "$first" "$second" <<'PY'
import json, sys
a, b = map(json.loads, sys.argv[1:])
assert a["isCached"] is False and b["isCached"] is True
assert a["shortUrl"] == b["shortUrl"]
assert a["shortUrl"].startswith("http://127.0.0.1:8081/r/")
print(a["shortUrl"])
PY
)
cache() { docker compose exec -T redis redis-cli --raw "$@"; }
key=$(cache KEYS 'cache:*')
ttl=$(cache TTL "$key")
(( ttl > 0 && ttl <= 300 ))
cache EXPIRE "$key" 1
sleep 2
[[ "$(curl -sS -o /dev/null -w '%{http_code} %{redirect_url}' "$link")" == '307 https://example.org/post' ]]
shorten | python3 -c 'import json, sys; assert json.load(sys.stdin)["isCached"] is False'
