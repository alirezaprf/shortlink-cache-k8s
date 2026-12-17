from unittest.mock import Mock

import pytest
import redis
import shortener as service


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(service, "SHORTENER_URL", None)
    monkeypatch.setattr(service, "red", Mock())
    service.red.get.return_value = None
    return service.app.test_client()


def test_miss_then_hit(client):
    first = client.post("/short", data={"url": "example.org/path"}).json
    assert first["isCached"] is False
    assert first["longUrl"] == "https://example.org/path"
    assert service.red.set.call_args.kwargs["ex"] == 300
    service.red.get.return_value = first["shortUrl"].encode()
    second = client.post("/short", data={"url": first["longUrl"]}).json
    assert second == {**first, "isCached": True}
    assert service.red.set.call_count == 2  # mapping and cache fill, no TTL refresh


@pytest.mark.parametrize("target", ["", "ftp://example.org", "https://", "https://[",
                                    "https://user@example.org", "a b", "a\\b", "http://a:70000"])
def test_invalid_destination(client, target):
    assert client.post("/short", data={"url": target}).status_code == 400
    service.red.get.assert_not_called()


def test_redirect(client):
    assert client.get("/r/missing").status_code == 404
    service.red.get.return_value = b"https://example.org/"
    response = client.get("/r/demo")
    assert response.status_code == 307
    assert response.location == "https://example.org/"


def test_bad_provider_result_not_cached(client, monkeypatch):
    monkeypatch.setattr(service, "SHORTENER_URL", "https://provider.invalid/")
    reply = Mock(status_code=200)
    reply.json.return_value = {}
    monkeypatch.setattr(service.requests, "post", Mock(return_value=reply))
    assert client.post("/short", data={"url": "example.org"}).status_code == 502
    service.red.set.assert_not_called()


def test_store_down(client):
    service.red.get.side_effect = redis.ConnectionError()
    assert client.post("/short", data={"url": "example.org"}).status_code == 503
