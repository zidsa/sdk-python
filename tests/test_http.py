"""Tests for the retry behaviour of the HTTP client."""

import httpx
import pytest

from zid.auth import Auth
from zid.exceptions import ZidConnectionError, ZidServerError
from zid.http import HTTPClient, RetryConfig

RETRY = RetryConfig(max_retries=2, base_delay=0, jitter=False)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("zid.http.time.sleep", lambda seconds: None)


def make_client(responses, retry=RETRY):
    """Build a client whose requests are answered in order from `responses`.

    Each item is an httpx.Response or an exception to raise. The client has
    a `calls` list with the method of every request it received.
    """
    calls = []
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    client = HTTPClient(auth=Auth(authorization="token"), retry=retry)
    client._client = httpx.Client(
        base_url="https://api.zid.sa", transport=httpx.MockTransport(handler)
    )
    client.calls = calls
    return client


def error(status=503):
    return httpx.Response(status, json={"message": "unavailable"})


def ok():
    return httpx.Response(200, json={"ok": True})


class TestServerErrors:
    @pytest.mark.parametrize("method", ["GET", "HEAD", "OPTIONS", "PUT", "DELETE"])
    def test_idempotent_methods_are_retried(self, method):
        client = make_client([error(), ok()])
        client.request(method, "/v1/things")
        assert client.calls == [method, method]

    @pytest.mark.parametrize("method", ["POST", "PATCH"])
    @pytest.mark.parametrize("status", [500, 502, 503, 504])
    def test_post_and_patch_are_not_retried(self, method, status):
        client = make_client([error(status), ok()])
        with pytest.raises(ZidServerError):
            client.request(method, "/v1/things", json={"a": 1})
        assert client.calls == [method]

    def test_get_gives_up_after_max_retries(self):
        client = make_client([error(), error(), error()])
        with pytest.raises(ZidServerError):
            client.get("/v1/things")
        assert client.calls == ["GET", "GET", "GET"]

    def test_method_name_case_does_not_matter(self):
        client = make_client([error(), ok()])
        client.request("get", "/v1/things")
        assert client.calls == ["GET", "GET"]


class TestConnectionErrors:
    @pytest.mark.parametrize(
        "exc",
        [httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout],
    )
    def test_post_is_retried_when_the_request_never_left(self, exc):
        client = make_client([exc("failed"), ok()])
        assert client.post("/v1/things", json={"a": 1}) == {"ok": True}
        assert client.calls == ["POST", "POST"]

    @pytest.mark.parametrize(
        "exc",
        [httpx.ReadTimeout, httpx.ReadError, httpx.RemoteProtocolError, httpx.WriteTimeout],
    )
    def test_post_is_not_retried_when_the_server_may_have_got_it(self, exc):
        client = make_client([exc("failed"), ok()])
        with pytest.raises(ZidConnectionError):
            client.post("/v1/things", json={"a": 1})
        assert client.calls == ["POST"]

    def test_get_is_retried_after_a_read_timeout(self):
        client = make_client([httpx.ReadTimeout("slow"), ok()])
        assert client.get("/v1/things") == {"ok": True}
        assert client.calls == ["GET", "GET"]


class TestRateLimit:
    def test_post_is_retried_after_429(self):
        # The server rejected the request without processing it.
        limited = httpx.Response(429, headers={"Retry-After": "1"}, json={"message": "slow"})
        client = make_client([limited, ok()])
        assert client.post("/v1/things", json={"a": 1}) == {"ok": True}
        assert client.calls == ["POST", "POST"]


class TestRetryMethods:
    def test_default_methods(self):
        assert RetryConfig().retry_methods == {"GET", "HEAD", "OPTIONS", "PUT", "DELETE"}

    def test_post_can_be_added(self):
        retry = RetryConfig(
            max_retries=2,
            base_delay=0,
            jitter=False,
            retry_methods=frozenset({"GET", "POST"}),
        )
        client = make_client([error(), ok()], retry=retry)
        assert client.post("/v1/things", json={"a": 1}) == {"ok": True}
        assert client.calls == ["POST", "POST"]

    def test_get_can_be_removed(self):
        retry = RetryConfig(max_retries=2, base_delay=0, jitter=False, retry_methods=frozenset())
        client = make_client([error(), ok()], retry=retry)
        with pytest.raises(ZidServerError):
            client.get("/v1/things")
        assert client.calls == ["GET"]
