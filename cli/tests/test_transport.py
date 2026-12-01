import concurrent.futures
import io
import threading
import time

import httpx
import pytest

from ayla_cli.main import main
from ayla_cli.transport import AylaError, Client


def client(tmp_path, handle, host="https://ayla.test"):
    return Client(
        host,
        state_dir=tmp_path,
        http=httpx.Client(transport=httpx.MockTransport(handle)),
    )


def seed(c):
    c.signin("/auth/login/", {"username": "test", "password": "secret"})


def test_per_server_sessions_and_private_files(tmp_path):
    def handler(r):
        assert "Authorization" not in r.headers
        return httpx.Response(200, json={"access": "a", "refresh": "r"})

    a = client(tmp_path, handler)
    b = client(tmp_path, handler, host="https://elsewhere.test")
    seed(a)
    assert a.session.path.stat().st_mode & 0o777 == 0o600
    assert a.token() == "a"
    with pytest.raises(AylaError) as err:
        b.token()
    assert err.value.status == 401
    a.logout()
    assert not a.session.path.exists()


def test_concurrent_refresh_and_replay(tmp_path):
    simultaneous = threading.Barrier(2)
    refreshes = []

    def handler(r):
        if r.url.path.endswith("/auth/login/"):
            return httpx.Response(200, json={"access": "old", "refresh": "r0"})
        if r.url.path.endswith("/auth/refresh/"):
            refreshes.append(r.content)
            time.sleep(0.02)
            return httpx.Response(200, json={"access": "new", "refresh": "r1"})
        if r.headers["Authorization"] == "Bearer old":
            simultaneous.wait(timeout=3)
            return httpx.Response(401)
        assert r.headers["Authorization"] == "Bearer new"
        return httpx.Response(200, json={"ok": True})

    a, b = client(tmp_path, handler), client(tmp_path, handler)
    seed(a)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(c.request, "GET", "/me/") for c in (a, b)]
        assert all(f.result(timeout=4) == {"ok": True} for f in futures)
    assert len(refreshes) == 1
    assert a.session.read()["refresh"] == "r1"


def test_refresh_failure_and_account_switch(tmp_path):
    code = 502

    def handler(r):
        if r.url.path.endswith("/auth/login/"):
            return httpx.Response(200, json={"access": "a", "refresh": "r"})
        return httpx.Response(code if r.url.path.endswith("/auth/refresh/") else 401)

    a, b = client(tmp_path, handler), client(tmp_path, handler)
    seed(a)
    with pytest.raises(AylaError) as err:
        a.request("GET", "/me/")
    assert err.value.status == 502 and a.session.read() is not None
    seed(b)
    with pytest.raises(AylaError, match="切换"):
        a.request("POST", "/chat/")
    code = 401
    with pytest.raises(AylaError) as err:
        b.request("GET", "/me/")
    assert err.value.status == 401 and b.session.read() is None


def test_cli_login_never_prints_tokens_and_logout_is_local(
    tmp_path, monkeypatch, capsys
):
    def handler(r):
        assert r.url.path == "/api/v1/auth/login/"
        return httpx.Response(
            200, json={"access": "private-access", "refresh": "private-refresh"}
        )

    monkeypatch.setattr(
        "ayla_cli.main.Client", lambda *a, **kw: client(tmp_path, handler)
    )
    monkeypatch.setattr("sys.stdin", io.StringIO("secret\n"))
    assert main(["auth", "login", "sample", "--password-stdin"]) == 0
    assert main(["auth", "logout"]) == 0
    out = capsys.readouterr()
    assert "sample" in out.out and "private" not in out.out and "secret" not in out.out


def test_server_cannot_redirect_api_bearer_or_override_url(tmp_path):
    urls = []

    def handler(r):
        urls.append(str(r.url))
        if r.url.path.endswith("/auth/login/"):
            return httpx.Response(200, json={"access": "a", "refresh": "r"})
        return httpx.Response(302, headers={"Location": "https://other.test/"})

    a = client(tmp_path, handler)
    seed(a)
    with pytest.raises(AylaError) as err:
        a.request("GET", "/me/")
    assert err.value.status == 302 and not any("other.test" in u for u in urls)
    with pytest.raises(AylaError):
        a.request("GET", "//other.test/me")
