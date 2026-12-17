# Shortlink Cache

Two Flask replicas share a Redis cache. Submit a long URL to one pod and the second pod can return the same short link without calling the shortening provider again.

<p>
  <img src="docs/icons/python.svg" width="19" height="19" alt=""> Python &nbsp;&nbsp;
  <img src="docs/icons/flask.svg" width="19" height="19" alt=""> Flask &nbsp;&nbsp;
  <img src="docs/icons/redis.svg" width="19" height="19" alt=""> Redis &nbsp;&nbsp;
  <img src="docs/icons/docker.svg" width="19" height="19" alt=""> Docker &nbsp;&nbsp;
  <img src="docs/icons/kubernetes.svg" width="19" height="19" alt=""> Kubernetes
</p>

[Design notes](docs/design.md) · [Kubernetes walkthrough](docs/design.md#run-on-kind) · [CI checks](https://github.com/alirezaprf/shortlink-cache-k8s/actions/workflows/checks.yml)

## Two pods, one cache entry

The response includes the serving hostname and the cache result. The [Kubernetes test](tests/kind.sh) sends one request to each pod directly, so a load balancer choosing the same pod twice cannot explain the hit.

| Request | Served by | `isCached` | Provider calls |
| --- | --- | --- | --- |
| First submission | Pod A | `false` | 1 |
| Same URL before expiry | Pod B | `true` | 0 |
| Same URL after expiry | Either pod | `false` | 1 |

```mermaid
flowchart LR
    C["POST /short"] --> S["Kubernetes Service"]
    S --> A["Flask A"]
    S --> B["Flask B"]
    A <-->|Read or fill| R[("Redis")]
    B <-->|Read or fill| R
    A -->|Miss| P["Shortening provider"]
    B -->|Miss| P
    classDef store fill:#feeceb,stroke:#bf6b62,color:#73271a
    classDef app fill:#e8f0fd,stroke:#6382ad,color:#1a3e68
    class R store
    class A,B app
```

## Try it locally

From the repository root, start the **single-replica** Compose demo. The built-in provider makes usable local links without a third-party account.

```sh
docker compose up --build --wait
curl -sS -d "url=example.org/post" http://127.0.0.1:8081/short
curl -sS -d "url=https://example.org/post" http://127.0.0.1:8081/short
```

Use `curl.exe` in Windows PowerShell. Starting with an empty cache, the second request hits the first entry because the service adds HTTPS to the bare hostname. For destinations with query parameters, use `--data-urlencode` instead of `-d`.

```json
{
  "longUrl": "https://example.org/post",
  "shortUrl": "http://127.0.0.1:8081/r/53db375c90f9",
  "isCached": true,
  "hostname": "example-pod-b"
}
```

The hostname above is illustrative. Inspect the redirect without following it.

```sh
curl -sS -D - -o /dev/null http://127.0.0.1:8081/r/53db375c90f9
```

Expect `307` with `Location: https://example.org/post`. Stop with `docker compose down`. Redis data persists in the named volume.

## What expires?

The **creation cache** lasts 300 seconds by default. The **local redirect mapping** stays in Redis independently. When the creation cache expires, the old link still works and the next submission calls the provider again. The [Compose test](tests/compose.sh) shortens the TTL of a test entry, waits for expiry and verifies both behaviors.

This project explores caching during **link creation**. [Shortier](https://github.com/alirezaprf/shortier) covers the other end of the workflow, resolving existing codes and filtering traffic for visit analytics.

## Test and explore

- [Flask handlers and Redis operations](app/shortener.py)
- [Deployments, Services and volume claim](k8s/)
- [Test the cache across replicas](docs/design.md#run-on-kind)

Run the unit tests from a Python 3.11 virtual environment.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The demo accepts arbitrary HTTP and HTTPS destinations and has no authentication. Keep it local and use synthetic URLs. Redis stores destinations in plain text.

## Project history

I built this project for the **Cloud Computing course at Amirkabir University of Technology**.

The three archive commits cover **April 18–May 10, 2023**. They reconstruct selected coursework files from ZIP modification times. The original implementation called an external shortening API, cached its response and reported the pod hostname. Its two-replica deployment and Redis volume claim are retained.

The December 2026 edition adds a local provider, URL validation, readiness checks, Compose and automated tests. Credentials, machine-specific volume paths and assignment documents were excluded before import.

[MIT license](LICENSE) · [Icon credits](docs/icons/README.md)
