from urllib.parse import urlparse
import redis
from flask import Flask, request, jsonify
import socket
import requests
import os


app = Flask(__name__)


def fix_url(url):
    parsed_url = urlparse(url)
    if not parsed_url.scheme:
        url = 'https://' + url

    return url


ENDPOINT = os.getenv("ENDPOINT")
PORT = os.getenv("PORT")
EXPIRE_TIME = os.getenv("EXPIRE_TIME")
REDIS_SERVER_NAME = os.getenv("REDIS_SERVER_NAME")
REDIS_PORT = os.getenv("REDIS_PORT")
API_KEY = os.getenv("API_KEY")


red = redis.Redis(host=REDIS_SERVER_NAME, port=REDIS_PORT, db=0)

red.ping()
print('Connected to ' , REDIS_SERVER_NAME)

def shorten(url):
    api = os.environ["SHORTENER_URL"]

    payload = {"destination": f"{url}"}
    headers = {
        "accept": "application/json",
        "content-type": "application/json",
        "apikey": API_KEY,
    }

    response = requests.post(api, json=payload, headers=headers)
    return response.json()["shortUrl"]


def get_short(url):
    if red.exists(url):
        short = red.get(url)
        short = short.decode()
        cached = True
    else:
        short = shorten(url)
        cached = False
        red.set(name=url, value=short, ex=EXPIRE_TIME)

    return {
        "longUrl": url,
        "shortUrl": short,
        "isCached": cached,
        "hostname": socket.gethostname(),
    }


@app.route(ENDPOINT, methods=['POST'])
def endpoint():
    url = request.form.get("url")
    url = fix_url(url)

    return jsonify(get_short(url))


if __name__ == '__main__':
    app.run(host="0.0.0.0",port=PORT)
    red.ping()
    red.set(name = 'start' , value= 1)
