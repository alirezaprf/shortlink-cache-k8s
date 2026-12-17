from urllib.parse import urlparse
import hashlib
import redis
from flask import Flask, request, jsonify, redirect
import socket
import requests
import os


app = Flask(__name__)


def fix_url(url):
    if not url or len(url) > 2048 or "\\" in url or any(
        c.isspace() or not c.isprintable() for c in url
    ):
        raise ValueError("Invalid URL")
    if "://" not in url:
        url = "https://" + url
    parsed_url = urlparse(url)
    if (parsed_url.scheme not in ("http", "https") or not parsed_url.hostname
            or parsed_url.username is not None or parsed_url.port == 0
            or parsed_url.netloc.endswith(":") or not parsed_url.netloc.isascii()):
        raise ValueError("Invalid URL")
    return url


ENDPOINT = os.getenv("ENDPOINT", "/short")
PORT = int(os.getenv("PORT", "5000"))
EXPIRE_TIME = int(os.getenv("EXPIRE_TIME", "300"))
REDIS_SERVER_NAME = os.getenv("REDIS_SERVER_NAME", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
API_KEY = os.getenv("API_KEY")
SHORTENER_URL = os.getenv("SHORTENER_URL")
PUBLIC_BASE = os.getenv("PUBLIC_BASE", "http://127.0.0.1:8081").rstrip("/")
if EXPIRE_TIME <= 0:
    raise ValueError("EXPIRE_TIME must be positive")

red = redis.Redis(host=REDIS_SERVER_NAME, port=REDIS_PORT, db=0,
                  socket_connect_timeout=2, socket_timeout=2)


def shorten(url):
    if not SHORTENER_URL:
        # The local provider holds its own mapping independently of the cache TTL.
        code = hashlib.sha256(url.encode()).hexdigest()[:12]
        key = "link:" + code
        if not red.set(key, url, nx=True) and red.get(key) != url.encode():
            raise ValueError("Short code collision")
        return f"{PUBLIC_BASE}/r/{code}"

    payload = {"destination": url}
    headers = {"accept": "application/json", "content-type": "application/json"}
    if API_KEY:
        headers["apikey"] = API_KEY
    response = requests.post(SHORTENER_URL, json=payload, headers=headers,
                             timeout=5, allow_redirects=False)
    response.raise_for_status()
    data = response.json()
    if not 200 <= response.status_code < 300 or not isinstance(data, dict):
        raise ValueError("Invalid provider response")
    short = data.get("shortUrl")
    if not isinstance(short, str) or not short.startswith(("http://", "https://")):
        raise ValueError("Missing short URL")
    return fix_url(short)


def get_short(url):
    provider = SHORTENER_URL or PUBLIC_BASE
    key = "cache:" + hashlib.sha256((provider + "\n" + url).encode()).hexdigest()
    value = red.get(key)
    cached = value is not None
    if cached:
        short = value.decode()
    else:
        short = shorten(url)
        red.set(name=key, value=short, ex=EXPIRE_TIME)

    return {
        "longUrl": url,
        "shortUrl": short,
        "isCached": cached,
        "hostname": socket.gethostname(),
    }


@app.route(ENDPOINT, methods=["POST"])
def endpoint():
    try:
        url = fix_url(request.form.get("url"))
    except ValueError:
        return jsonify(error="Expected an HTTP or HTTPS destination"), 400
    try:
        return jsonify(get_short(url))
    except (requests.RequestException, ValueError):
        return jsonify(error="Shortening provider failed"), 502


@app.get("/r/<code>")
def resolve(code):
    value = red.get("link:" + code)
    if value is None:
        return jsonify(error="Unknown code"), 404
    return redirect(value.decode(), code=307)


@app.get("/ready")
def ready():
    red.ping()
    return jsonify(ready=True)


@app.errorhandler(redis.RedisError)
def unavailable(error):
    return jsonify(error="Redis unavailable"), 503


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT)
