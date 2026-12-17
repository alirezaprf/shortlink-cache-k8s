# Shortening across replicas

[Back to Shortlink Cache](../README.md)

A cache entry answers “Have we recently shortened this destination?” A redirect mapping answers “Where does this code point?” They have different lifetimes even when they share a Redis instance.

## Request sequence

```mermaid
sequenceDiagram
    participant C as Client
    participant A as Flask A
    participant R as Redis
    participant B as Flask B
    C->>A: POST /short
    A->>R: GET creation key
    R-->>A: Miss
    A->>A: Derive local code
    A->>R: SET link mapping if absent
    A->>R: SET creation key with 300 s expiry
    A-->>C: Short URL, cache miss
    C->>B: POST /short for the same URL
    B->>R: GET creation key
    R-->>B: Short URL
    B-->>C: Same URL, cache hit
    Note over A,B: Creation key expires
    C->>B: GET /r/code
    B->>R: GET link mapping
    B-->>C: 307 with original destination
```

## Keys and consistency

| Redis key | Value | Expiry |
| --- | --- | --- |
| `cache:<digest>` | Short URL returned by the selected provider | `EXPIRE_TIME` seconds from the most recent fill |
| `link:<code>` | Original normalized URL from the local provider | No automatic expiry |

The creation key hashes the provider URL or public base, a newline and the normalized destination with SHA-256. A hit uses one Redis read. A single `GET` avoids a gap between checking whether the entry exists and fetching it. Reads do not renew the TTL.

The local provider takes the first 12 hexadecimal characters of the destination digest. It inserts the mapping with `SET NX`. If a mapping already exists, it must point to the same destination. A collision fails the operation instead of overwriting an older link. Short codes are predictable and provide no access control.

Two simultaneous cold requests can both miss. The local provider returns the same code for the same input. An external provider could receive duplicate requests or return different links. The cache has no distributed lock or request coalescing. A single Redis instance is also a shared failure point despite the two application replicas.

## Configuration

| Variable | Default | Behavior |
| --- | --- | --- |
| `ENDPOINT` | `/short` | Accepts a POST form field named `url` |
| `REDIS_SERVER_NAME`, `REDIS_PORT` | `localhost`, `6379` | Compose and Kubernetes supply the service hostname |
| `EXPIRE_TIME` | `300` | Positive cache lifetime in seconds |
| `PUBLIC_BASE` | `http://127.0.0.1:8081` | Base for local short links |
| `SHORTENER_URL` | Unset | An optional trusted provider that accepts `{"destination":"…"}` and returns `{"shortUrl":"…"}` |
| `API_KEY` | Unset | Optional provider credential supplied at runtime through the `apikey` header |

When the external provider is enabled, it receives the destination and owns the returned redirect. Keep credentials outside the image and ConfigMap. Unit tests use a stub for malformed provider responses. The integration checks run the local provider only.

## HTTP behavior

| Response | Meaning |
| --- | --- |
| `200` | Link returned, or Redis answered the `/ready` probe |
| `307` | Local code resolves to the saved destination |
| `400` | Destination rejected by the URL parser |
| `404` | Unknown local code |
| `502` | Provider failure, malformed response or conflicting code |
| `503` | Redis unavailable |

The service checks URL structure. It does not evaluate the destination's reputation. Production use would require abuse controls, retention limits, authentication and a plan for Redis recovery. The persistent volume uses append-only logging and offers no automatic failover.

## Run on kind

Use Docker, kind and kubectl. These Bash commands create a fresh disposable cluster named `demo`. Pick a different name if that cluster already exists.

```bash
kind create cluster --name demo
docker build -t shortlink-cache-k8s:local -f app/dockerfile app
kind load docker-image shortlink-cache-k8s:local --name demo
kubectl --context kind-demo apply -f k8s/
kubectl --context kind-demo rollout status deployment/shortlink --timeout=180s
kubectl --context kind-demo get pods,svc,pvc
kubectl --context kind-demo port-forward svc/app-service 8081:5000
```

In a second terminal, repeat the [README requests](../README.md#try-it-locally). A single port-forward can stay attached to one pod. To verify a shared cache, run `bash tests/kind.sh` on a fresh `kind-demo` cluster after loading the image and before submitting any requests. The check explicitly selects each pod and verifies its hostname, then confirms the service responds too.

Stop the port forward and run `kind delete cluster --name demo` to remove the disposable cluster and its storage.
