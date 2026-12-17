#!/usr/bin/env bash
# Run only in a fresh test cluster.
set -euo pipefail
[[ "$(kubectl config current-context)" == kind-demo ]]
kubectl apply -f k8s/
kubectl rollout status deploy/redis-deployment --timeout=180s
kubectl rollout status deploy/shortlink --timeout=180s
mapfile -t pods < <(kubectl get pods -l app=shortlink -o name)
[[ ${#pods[@]} -eq 2 ]]
for i in 0 1; do
  kubectl exec "${pods[$i]}" -- python -c '
import requests, sys, socket
r = requests.post("http://127.0.0.1:5000/short",
                  data={"url":"example.org/post"}, timeout=6)
r.raise_for_status()
print(r.json())
assert r.json()["hostname"] == socket.gethostname()
assert r.json()["isCached"] is bool(int(sys.argv[1]))
' "$i"
done
kubectl exec "${pods[0]}" -- python -c '
import requests
r = requests.post("http://app-service:5000/short",
                  data={"url":"example.org/post"}, timeout=6)
assert r.json()["isCached"] is True
'
