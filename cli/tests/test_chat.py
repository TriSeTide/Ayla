import argparse
import asyncio
import json
import shutil
import subprocess
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import urlsplit

import pytest
from websockets.asyncio.server import serve

from ayla_cli import chat, chat_draft, chat_media, chat_watch
from ayla_cli.transport import AylaError, Client


@pytest.fixture
def command():
    root = argparse.ArgumentParser()
    chat.register(root.add_subparsers(required=True))

    def invoke(client, *argv):
        args = root.parse_args(argv)
        return args.run(args, client)

    return invoke


def test_ordered_segments_replies_and_subgroup(command):
    client = Mock()
    command(
        client,
        "chat",
        "mixed",
        "4",
        "--text",
        "看",
        "--image",
        "m",
        "--mention",
        "u",
        "--text",
        "怎么样",
        "--key",
        "key",
        "--subgroup",
        "2",
        "--reply-to",
        "8",
    )
    client.request.assert_called_once_with(
        "POST",
        "/chat/conversations/4/messages/",
        json={
            "type": "mixed",
            "content": "",
            "idempotency_key": "key",
            "reply_to": 8,
            "subgroup_id": 2,
            "segments": [
                {"type": "text", "text": "看"},
                {"type": "image", "media_id": "m"},
                {"type": "mention", "user_id": "u"},
                {"type": "text", "text": "怎么样"},
            ],
        },
    )


def test_share_and_selective_read(command):
    client = Mock()
    client.request.return_value = {"id": 21, "title": "Web 标题", "body": "原正文"}
    command(
        client,
        "chat",
        "share",
        "7",
        "post",
        "21",
        "新作",
        "--extra",
        '{"group_id":"4"}',
        "--key",
        "k",
    )
    body = client.request.call_args.kwargs["json"]
    assert body["share_payload"] == {
        "share_type": "post",
        "target_id": "21",
        "title": "新作",
        "extra": {"group_id": "4"},
        "subtitle": "原正文",
        "cover": None,
    }
    command(client, "chat", "read", "7", "--message", "3", "--exact")
    client.request.assert_called_with(
        "POST", "/chat/conversations/7/messages/3/read/", json={"exact": True}
    )
    with pytest.raises(ValueError):
        command(client, "chat", "read", "7", "--exact")


def test_emoji_page(command):
    client = Mock()
    command(client, "emoji", "search", "花", "--cursor", "opaque", "--before-id", "9")
    client.request.assert_called_with(
        "POST",
        "/emoji/search/",
        params={
            "pagination": "cursor",
            "limit": 30,
            "cursor": "opaque",
            "before_id": "9",
        },
        json={"keyword": "花"},
    )


@contextmanager
def object_fixture(proxy):
    seen = []
    saved = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send_data(self, status, raw=b"", content_type="application/json"):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def dispatch(self):
            path = urlsplit(self.path).path
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            seen.append((self.command, path, self.headers.get("Authorization")))
            signed = "https://internal.invalid/bucket/id?mock-signature=demo"
            if path.startswith("/minio/") and not proxy:
                return self.send_data(404)
            if self.command == "POST" and path.endswith("/uploads"):
                answer = {"upload_id": "u1", "presigned_url": signed, "max_bytes": None}
            elif self.command == "PUT":
                saved["body"] = body
                return self.send_data(200, b"")
            elif path.endswith(":complete"):
                answer = {"media_id": "m1", "descriptor": {"kind": "file"}}
            elif path.endswith("/messages/"):
                saved["message"] = json.loads(body)
                answer = {"id": "17", "seq": 1, **saved["message"]}
            elif path.endswith(":sign"):
                answer = {"url": signed}
            elif self.command == "GET":
                return self.send_data(200, saved["body"], "application/octet-stream")
            else:
                return self.send_data(400)
            self.send_data(200, json.dumps(answer).encode())

        do_GET = do_POST = do_PUT = dispatch

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", seen, saved
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("proxy", [True, False])
def test_media_roundtrip_through_http(command, tmp_path, proxy):
    original = tmp_path / "样例.bin"
    output = tmp_path / "saved.bin"
    original.write_bytes(bytes(range(256)) * 1024)
    with object_fixture(proxy) as (origin, requests, saved):
        client = Client(origin, state_dir=tmp_path / "account")
        with client.session.locked():
            client.session.write(
                {"access": "dummy", "refresh": "dummy", "session": "test"}
            )
        try:
            sent = command(
                client, "chat", "attach", "9", "--file", str(original), "--key", "once"
            )
            assert sent["id"] == "17"
            assert saved["message"] == {
                "media_id": "m1",
                "content": "样例.bin",
                "type": "file",
                "idempotency_key": "once",
            }
            report = command(client, "media", "download", "m1", str(output))
            assert report["size"] == original.stat().st_size
            assert output.read_bytes() == original.read_bytes()
            assert all(
                auth == ("Bearer dummy" if path.startswith("/api/") else None)
                for _, path, auth in requests
            )
            with pytest.raises(ValueError, match="already exists"):
                command(client, "media", "download", "m1", str(output))
        finally:
            client.close()


def test_cancel_failed_put_does_not_send(command, tmp_path):
    source = tmp_path / "picture.png"
    source.write_bytes(b"fixture")
    client = Mock(base_url="https://ayla.example")
    client.request.return_value = {
        "upload_id": "u",
        "presigned_url": "https://store/bucket/k",
    }
    client.http.put.return_value.is_success = False
    client.http.put.return_value.status_code = 403
    with pytest.raises(ValueError, match="403"):
        command(client, "chat", "attach", "1", "--file", str(source))
    assert [c.args[:2] for c in client.request.call_args_list] == [
        ("POST", "/media/uploads"),
        ("DELETE", "/media/uploads/u"),
    ]


def test_expired_original_signs_thumbnail_only(command, capsys):
    client = Mock(base_url="https://ayla.example")
    client.request.side_effect = [
        AylaError("original_expired", 410),
        {"url": "https://internal/b/k%20f?sig=xyz"},
    ]
    url, kind = chat_media._signed(client, "id", "original")
    assert url == "https://ayla.example/minio/b/k%20f?sig=xyz"
    assert kind == "thumb"
    assert "thumbnail" in capsys.readouterr().err
    client.request.assert_called_with(
        "POST", "/media/id:sign", json={"variant": "thumb"}
    )


def test_socket_resume_from_actual_cursor_and_continue_truncated_batch(capsys):
    handshakes = []

    async def server(ws):
        assert ws.request.path == "/ws/chat/?token=fixture"
        handshakes.append(json.loads(await ws.recv()))
        await ws.send(
            json.dumps(
                {"type": "message.new", "data": {"conversation_id": "7", "seq": 3}}
            )
        )
        await ws.send(
            json.dumps(
                {
                    "type": "history.sync",
                    "data": {"conversation_id": "7", "last_seq": 4},
                }
            )
        )
        handshakes.append(json.loads(await ws.recv()))
        await ws.send(
            json.dumps(
                {"type": "message.poke", "data": {"conversation_id": "7", "seq": 4}}
            )
        )
        await ws.send(
            json.dumps(
                {
                    "type": "history.sync",
                    "data": {"conversation_id": "7", "last_seq": 4},
                }
            )
        )
        await ws.wait_closed()

    async def run():
        async with serve(server, "127.0.0.1", 0) as socket:
            port = socket.sockets[0].getsockname()[1]
            client = Mock(ws_url=f"ws://127.0.0.1:{port}", timeout=1)
            client.token.return_value = "fixture"
            args = SimpleNamespace(
                conversation=[7], after=2, all=False, retries=0, count=3
            )
            await asyncio.wait_for(chat_watch._watch(args, client, False), 5)

    asyncio.run(run())
    assert [msg["last_message_seq"] for msg in handshakes] == [2, 3]
    assert [
        json.loads(line)["type"] for line in capsys.readouterr().out.splitlines()
    ] == ["message.new", "message.poke", "history.sync"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg unavailable")
def test_video_poster_and_voice_file_with_software_devices(tmp_path):
    """Exercise the same codec and pipes without a physical camera/microphone."""
    video = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=96x64:d=0.4",
            "-c:v",
            "mpeg4",
            str(video),
        ],
        check=True,
    )
    poster_client = Mock()
    chat_media._make_poster(poster_client, "fixture", video)
    args, kwargs = poster_client.binary.call_args
    assert args == ("POST", "/media/fixture:poster")
    assert kwargs["content_type"] == "image/jpeg" and kwargs["data"].startswith(
        bytes.fromhex("ffd8")
    )

    voice = tmp_path / "recording.ogg"
    chat_media.record(
        SimpleNamespace(
            input_format="lavfi", device="sine=frequency=440", seconds=0.2, output=voice
        ),
        None,
    )
    assert voice.read_bytes().startswith(b"OggS")


def test_jump_to_reply_refuses_to_substitute_nearest_message(command):
    client = Mock()
    client.request.return_value = [{"seq": 12, "content": "original"}]
    assert command(client, "chat", "message", "5", "12")["content"] == "original"
    client.request.assert_called_with(
        "GET", "/chat/conversations/5/messages/", params={"before_seq": 13, "limit": 1}
    )
    with pytest.raises(ValueError, match="no message"):
        command(client, "chat", "message", "5", "13")


@pytest.mark.parametrize(
    "kind,endpoint,obj,title,subtitle,cover,extra",
    [
        (
            "group",
            "/chat/conversations/12/public-summary/",
            {
                "title": "同好",
                "member_count": 5,
                "join_policy": "application",
                "avatar": "/a",
            },
            "同好",
            "5 人",
            "/a",
            {"member_count": 5, "join_policy": "application"},
        ),
        (
            "voice",
            "/voice/channels/12/",
            {"name": "", "room_name": "语音", "member_count": 3, "group": "2"},
            "语音",
            "3 人",
            None,
            {"group_id": "2"},
        ),
        (
            "post",
            "/posts/12/",
            {
                "title": "画",
                "body": "一 二 三",
                "images": [{"media": {"thumbnail": "/art"}}],
            },
            "画",
            "一 二 三",
            "/art",
            None,
        ),
        (
            "user",
            "/users/12/",
            {"username": "星", "avatar": "https://elsewhere"},
            "星",
            None,
            None,
            None,
        ),
        (
            "live",
            "/live/channels/12/",
            {"title": "直播", "owner_nickname": "主播", "stream_key": "private"},
            "直播",
            "主播",
            None,
            None,
        ),
        (
            "boardgame",
            "/boardgame/rooms/12/",
            {"name": "桌游", "game_type": "dice", "group": "3"},
            "桌游",
            "dice",
            None,
            {"group_id": "3", "game_type": "dice"},
        ),
    ],
)
def test_share_resolves_only_public_preview_fields(
    command, kind, endpoint, obj, title, subtitle, cover, extra
):
    client = Mock()
    client.request.side_effect = [{"id": 12, **obj}, {"id": "receipt"}]
    command(client, "chat", "share", "5", kind, "12")
    lookup, send = client.request.call_args_list
    assert lookup.args == ("GET", endpoint)
    assert send.kwargs["json"]["share_payload"] == {
        "share_type": kind,
        "target_id": "12",
        "title": title,
        "subtitle": subtitle,
        "cover": cover,
        "extra": extra,
    }


def test_share_denied_does_not_send(command):
    client = Mock()
    client.request.side_effect = AylaError("forbidden", 403)
    with pytest.raises(AylaError):
        command(client, "chat", "share", "5", "post", "77")
    assert client.request.call_count == 1


def test_private_draft_retry_isolation_and_discard(command, tmp_path):
    client = Mock(base_url="https://ayla.test")
    client.session.directory = tmp_path
    actor = "user1"
    receipts = []
    keys = []

    def handle(method, path, **options):
        if path == "/me/":
            return {"id": actor}
        assert method == "POST" and path == "/chat/conversations/3/messages/"
        keys.append(options["json"]["idempotency_key"])
        if not receipts:
            raise AylaError("unknown delivery")
        return receipts.pop(0)

    client.request.side_effect = handle
    dest = ["3", "--subgroup", "8"]
    saved = command(
        client,
        "chat",
        "compose",
        *dest,
        "--text",
        "你好",
        "--mention",
        "2",
        "--reply-to",
        "9",
    )
    assert saved["payload"] == {
        "type": "mixed",
        "content": "",
        "reply_to": 9,
        "subgroup_id": 8,
        "segments": [
            {"type": "text", "text": "你好"},
            {"type": "mention", "user_id": "2"},
        ],
    }
    for path in (tmp_path / "drafts").iterdir():
        assert path.stat().st_mode & 0o077 == 0
    actor = "user2"
    with pytest.raises(ValueError, match="no saved"):
        command(client, "chat", "draft", "show", *dest)
    actor = "user1"
    for other in (["4", "--subgroup", "8"], ["3"], ["3", "--subgroup", "9"]):
        with pytest.raises(ValueError, match="no saved"):
            command(client, "chat", "draft", "show", *other)
    cmd = ["chat", "draft", "send", *dest]
    with pytest.raises(AylaError, match="unknown delivery"):
        command(client, *cmd)
    assert command(client, "chat", "draft", "show", *dest) == saved
    receipts.append({"id": "delivered"})
    assert command(client, *cmd) == {"id": "delivered"}
    assert keys == [saved["key"], saved["key"]]
    with pytest.raises(ValueError, match="no saved"):
        command(client, "chat", "draft", "show", *dest)
    command(client, "chat", "draft", "save", *dest, "--text", "later")
    assert command(client, "chat", "draft", "discard", *dest) == {"discarded": True}


def test_draft_concurrent_editor_cannot_overwrite_or_discard(
    command, tmp_path, monkeypatch
):
    client = Mock(base_url="https://instance")
    client.session.directory = tmp_path
    client.request.return_value = {"id": "user"}
    inbox = tmp_path / "input.txt"
    inbox.write_text("first", encoding="utf-8")
    command(client, "chat", "draft", "save", "1", "--text-file", str(inbox))
    with chat_draft._locked_path(client, 1, None):
        for op in ("discard", "send"):
            with pytest.raises(ValueError, match="open in another"):
                command(client, "chat", "draft", op, "1")
    editor = tmp_path / "editor.py"
    editor.write_text(
        "import sys; from pathlib import Path; p=Path(sys.argv[1]); p.write_text(p.read_text()+' edited')"
    )
    monkeypatch.setenv("VISUAL", f"python3 {editor}")
    result = command(client, "chat", "compose", "1")
    assert result["payload"]["content"] == "first edited"
    client.base_url = "https://another-instance"
    with pytest.raises(ValueError, match="no saved"):
        command(client, "chat", "draft", "show", "1")
