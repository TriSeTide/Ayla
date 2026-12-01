"""Ayla REST and WebSocket clients, with per-server, process-safe token rotation."""

import asyncio
import base64
import fcntl
import hashlib
import json
import os
import tempfile
import time
import uuid
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import httpx
from websockets.asyncio.client import connect


class AylaError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def _endpoint(value, schemes):
    parts = urlsplit(value)
    if (
        parts.scheme not in schemes
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
    ):
        raise AylaError("服务器地址须包含协议和主机，不可包含凭据、查询参数或片段")
    return value.rstrip("/")


class Session:
    """A private token pair per server. Lock also covers the refresh HTTP exchange."""

    def __init__(self, base_url, directory=None):
        root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
        self.directory = Path(directory) if directory else root / "ayla"
        key = hashlib.sha256(base_url.encode()).hexdigest()
        self.path = self.directory / (key + ".json")
        self.lock_path = self.path.with_suffix(".lock")

    @contextmanager
    def locked(self):
        self.directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "r+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def read(self):
        try:
            with self.path.open(encoding="utf-8") as source:
                pair = json.load(source)
        except FileNotFoundError:
            return None
        except (UnicodeError, ValueError) as exc:
            raise AylaError(
                "本地登录记录损坏，可运行 auth logout 清除后重新登录"
            ) from exc
        if not isinstance(pair, dict) or not all(
            isinstance(pair.get(k), str) and pair[k]
            for k in ("access", "refresh", "session")
        ):
            raise AylaError("本地登录记录不完整，请重新登录")
        return pair

    def write(self, pair):
        with tempfile.NamedTemporaryFile(
            dir=self.directory, delete=False, mode="w", encoding="utf-8"
        ) as tmp:
            name = Path(tmp.name)
            try:
                json.dump(pair, tmp)
                tmp.flush()
                os.fsync(tmp.fileno())
                tmp.close()
                name.replace(self.path)
            finally:
                name.unlink(missing_ok=True)


def _expires_soon(access):
    # This hint avoids starting long-lived sockets with an expired token.
    # Authorization is always decided by the server.
    try:
        segment = access.split(".")[1]
        payload = base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))
        return float(json.loads(payload)["exp"]) <= time.time() + 20
    except (ValueError, TypeError, KeyError, IndexError):
        return False


def _result(response):
    if not response.is_success:
        try:
            detail = response.json()
        except ValueError:
            detail = response.reason_phrase
        if isinstance(detail, dict):
            detail = detail.get("detail") or detail
        if not isinstance(detail, str):
            detail = json.dumps(detail, ensure_ascii=False)
        raise AylaError(f"HTTP {response.status_code} · {detail}", response.status_code)
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError as exc:
        raise AylaError("服务器返回的内容不是有效 JSON，请检查 Ayla 地址") from exc


class Client:
    def __init__(self, base_url, *, state_dir=None, timeout=30, ws_url=None, http=None):
        self.base_url = _endpoint(base_url, {"http", "https"})
        self.ws_url = (
            _endpoint(ws_url, {"ws", "wss"}) if ws_url else "ws" + self.base_url[4:]
        )
        self.session = Session(self.base_url, state_dir)
        self.http = http if http is not None else httpx.Client(timeout=timeout)
        self.timeout = timeout
        self._active_session = None

    def url(self, path):
        if not path.startswith("/") or path.startswith("//"):
            raise AylaError("API 路径必须相对于当前服务器")
        return self.base_url + "/api/v1" + path

    def public(self, method, path, **kwargs):
        return _result(self.http.request(method, self.url(path), **kwargs))

    def signin(self, path, payload):
        with self.session.locked():
            result = self.public("POST", path, json=payload)
            if not isinstance(result, dict) or not all(
                isinstance(result.get(k), str) and result[k]
                for k in ("access", "refresh")
            ):
                raise AylaError("登录响应缺少令牌")
            session_id = uuid.uuid4().hex
            self.session.write(
                {
                    "access": result["access"],
                    "refresh": result["refresh"],
                    "session": session_id,
                }
            )
            self._active_session = session_id
        return result.get("user")

    def logout(self):
        with self.session.locked():
            self.session.path.unlink(missing_ok=True)
            self._active_session = None

    def _renew(self, rejected):
        with self.session.locked():
            pair = self.session.read()
            if not pair or pair["session"] != rejected["session"]:
                raise AylaError("登录会话已切换或退出，请重新执行命令")
            if rejected["access"] != pair["access"]:
                return pair
            try:
                result = self.public(
                    "POST", "/auth/refresh/", json={"refresh": pair["refresh"]}
                )
            except AylaError as exc:
                if exc.status == 401:
                    self.session.path.unlink(missing_ok=True)
                    raise AylaError("登录已过期，请重新运行 auth login", 401) from exc
                raise
            if (
                not isinstance(result, dict)
                or not isinstance(result.get("access"), str)
                or not result["access"]
            ):
                raise AylaError("续期响应缺少 access")
            pair["access"] = result["access"]
            pair["refresh"] = result.get("refresh") or pair["refresh"]
            self.session.write(pair)
            return pair

    def _credentials(self):
        pair = self.session.read()
        if not pair:
            raise AylaError("请先运行 ayla auth login 用户名", 401)
        if self._active_session is not None and self._active_session != pair["session"]:
            raise AylaError("登录会话已切换，请重新启动该命令")
        self._active_session = pair["session"]
        return self._renew(pair) if _expires_soon(pair["access"]) else pair

    def token(self):
        return self._credentials()["access"]

    def _authorized(self, method, path, headers=None, **kwargs):
        url = self.url(path)
        pair = self._credentials()
        auth_headers = dict(headers or {})
        auth_headers["Authorization"] = "Bearer " + pair["access"]
        response = self.http.request(method, url, headers=auth_headers, **kwargs)
        if response.status_code == 401:
            auth_headers["Authorization"] = "Bearer " + self._renew(pair)["access"]
            response = self.http.request(method, url, headers=auth_headers, **kwargs)
        return _result(response)

    def request(self, method, path, *, params=None, json=None):
        return self._authorized(method, path, params=params, json=json)

    def binary(self, method, path, *, data, content_type):
        return self._authorized(
            method, path, content=data, headers={"Content-Type": content_type}
        )

    def close(self):
        self.http.close()


@asynccontextmanager
async def socket_session(client, path, *, query=None):
    """Use the same JWT query handshake as Web; never expose the signed URL in diagnostics."""
    if not path.startswith("/ws/") or "?" in path or "#" in path:
        raise AylaError("无效的 WebSocket 路径")
    token = await asyncio.to_thread(client.token)
    args = dict(query or {}, token=token)
    address = client.ws_url + path + "?" + urlencode(args)
    async with connect(address, open_timeout=client.timeout, close_timeout=5) as socket:
        yield socket
