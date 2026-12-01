"""CLI-to-Web contracts and Linux streaming tests using only loopback fixtures."""

import argparse
import asyncio
import json
import shutil
import socket
import subprocess
import threading
from contextlib import asynccontextmanager, contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from itertools import pairwise
from unittest.mock import Mock

import pytest
from websockets.asyncio.server import serve

from ayla_cli import room_media, rooms
from ayla_cli.room_media import push_live, watch_live
from ayla_cli.transport import AylaError


def args(*argv):
    parser = argparse.ArgumentParser()
    rooms.register(parser.add_subparsers(required=True))
    return parser.parse_args(argv)


@pytest.mark.parametrize(
    ("argv", "expected", "kw"),
    [
        (
            ["live", "list", "--friends", "--only-live"],
            ("GET", "/live/channels/"),
            {"params": {"limit": 20, "friends": "1", "only_live": "1"}},
        ),
        (
            [
                "voice",
                "create",
                "music",
                "--group",
                "2",
                "--allowed-group",
                "2",
                "--visibility",
                "group",
            ],
            ("POST", "/voice/channels/"),
            {
                "json": {
                    "name": "music",
                    "group": "2",
                    "visibility": "group",
                    "allowed_group_ids": ["2"],
                }
            },
        ),
        (
            [
                "voice",
                "create",
                "music",
                "--group",
                "2",
                "--allowed-group",
                "3",
                "--visibility",
                "friends",
            ],
            ("POST", "/voice/channels/"),
            {
                "json": {
                    "name": "music",
                    "group": "2",
                    "visibility": "friends",
                    "allowed_group_ids": ["2", "3"],
                }
            },
        ),
        (
            [
                "live",
                "create",
                "show",
                "--group",
                "2",
                "--visibility",
                "public",
                "--clear-groups",
            ],
            ("POST", "/live/channels/"),
            {
                "json": {
                    "title": "show",
                    "group": "2",
                    "visibility": "public",
                    "allowed_group_ids": [],
                }
            },
        ),
        (
            ["voice", "history", "3", "--before-id", "1"],
            ("GET", "/voice/channels/3/messages/"),
            {"params": {"pagination": "cursor", "limit": 50, "before_id": "1"}},
        ),
        (
            ["voice", "kick", "3", "member"],
            ("POST", "/voice/channels/3/members/member/action/"),
            {"json": {"action": "kick"}},
        ),
        (
            ["live", "send", "3", "hi", "--media-id", "fixture"],
            ("POST", "/live/channels/3/danmaku/"),
            {"json": {"content": "hi", "media_id": "fixture"}},
        ),
        (
            ["live", "create", "private", "--allowed-group", "2"],
            ("POST", "/live/channels/"),
            {
                "json": {
                    "title": "private",
                    "allowed_group_ids": ["2"],
                    "visibility": "group",
                }
            },
        ),
        (
            ["voice", "update", "7", "private", "--allowed-group", "2"],
            ("PATCH", "/voice/channels/7/"),
            {
                "json": {
                    "name": "private",
                    "allowed_group_ids": ["2"],
                    "visibility": "group",
                }
            },
        ),
        (["live", "start", "3"], ("POST", "/live/channels/3:start/"), {}),
    ],
)
def test_rest_contract(argv, expected, kw):
    cli = args(*argv)
    client = Mock()
    client.request.return_value = {}
    cli.run(cli, client)
    client.request.assert_called_once_with(*expected, **kw)


def test_credentials_require_explicit_addresses():
    channel = {
        "id": 8,
        "stream_key": "fixture",
        "rtmp_url": "rtmp://test/fixture",
        "hls_url": "https://test/fixture.m3u8",
        "flv_url": "https://test/fixture.flv",
    }
    client = Mock()
    client.request.return_value = {"results": [channel]}
    assert args("live", "list").run(args("live", "list"), client) == {
        "results": [{"id": 8}]
    }
    client.request.return_value = channel
    parsed = args("live", "addresses", "8")
    assert parsed.run(parsed, client)["stream_key"] == "fixture"


class LocalClient:
    timeout = 8

    def __init__(self, descriptor, ws_port):
        self.descriptor = descriptor
        self.ws_url = f"ws://127.0.0.1:{ws_port}"
        self.base_url = "http://127.0.0.1"

    def token(self):
        return "fixture"

    def request(self, method, path):
        if (method, path) == ("GET", "/live/channels/2/status/"):
            return {"status": "live", "source": "srs"}
        assert (method, path) == ("GET", "/live/channels/2/")
        return self.descriptor


class QuietFiles(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


@contextmanager
def media_files(directory, handler=QuietFiles):
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(handler, directory=directory)
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


needs_ffmpeg = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="FFmpeg suite required",
)


@needs_ffmpeg
def test_real_hls_to_file_and_viewer_disconnect(tmp_path):
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1",
            "-c:a",
            "aac",
            "-f",
            "hls",
            str(tmp_path / "stream.m3u8"),
        ],
        check=True,
    )
    out = tmp_path / "received.mkv"

    class WarmingHls(QuietFiles):
        misses = 0

        def do_GET(self):
            if self.path.endswith("m3u8") and WarmingHls.misses == 0:
                WarmingHls.misses += 1
                self.send_error(404)
                return
            return super().do_GET()

    with media_files(tmp_path, WarmingHls) as origin:

        async def scenario():
            departures = []

            async def events(ws):
                assert ws.request.path == "/ws/live/2/?token=fixture"
                await ws.send(json.dumps({"type": "viewers", "count": 1}))
                await ws.wait_closed()
                departures.append(1)

            async with serve(events, "127.0.0.1", 0) as server:
                client = LocalClient(
                    {"hls_url": origin + "/stream.m3u8"},
                    server.sockets[0].getsockname()[1],
                )
                await asyncio.wait_for(
                    watch_live(
                        args("live", "watch", "2", "--output", str(out)), client
                    ),
                    12,
                )
            assert departures == [1]

        asyncio.run(scenario())
    subprocess.run(["ffprobe", "-loglevel", "error", str(out)], check=True)
    assert out.stat().st_size > 1000
    assert WarmingHls.misses == 1


@needs_ffmpeg
def test_real_rtmp_file_push(tmp_path):
    with socket.socket() as port_check:
        port_check.bind(("127.0.0.1", 0))
        port = port_check.getsockname()[1]
    url = f"rtmp://127.0.0.1:{port}/live/fixture"
    source, received = tmp_path / "colour.mp4", tmp_path / "received.flv"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=160x90:rate=12:duration=2.4",
            "-threads",
            "1",
            "-c:v",
            "libx264",
            str(source),
        ],
        check=True,
    )

    async def scenario():
        sink = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "quiet",
            "-listen",
            "1",
            "-i",
            url,
            "-c",
            "copy",
            str(received),
        )
        try:
            # Inspect the Linux listener without consuming its single RTMP handshake.
            def listening():
                with open("/proc/net/tcp") as table:
                    return any(
                        row.split()[1].endswith(f":{port:04X}")
                        and row.split()[3] == "0A"
                        for row in table.readlines()[1:]
                    )

            for _ in range(100):
                if await asyncio.to_thread(listening):
                    break
                await asyncio.sleep(0.02)
            client = LocalClient({"is_owner": True, "rtmp_url": url}, port)
            await asyncio.wait_for(
                push_live(args("live", "push", "2", str(source)), client), 12
            )
            assert await asyncio.wait_for(sink.wait(), 8) == 0
        finally:
            if sink.returncode is None:
                sink.kill()
                await sink.wait()

    asyncio.run(scenario())
    frames = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "packet=pts_time,flags",
            "-of",
            "json",
            str(received),
        ],
        text=True,
    )
    keyframes = [
        float(p["pts_time"]) for p in json.loads(frames)["packets"] if "K" in p["flags"]
    ]
    assert len(keyframes) >= 3
    assert max(b - a for a, b in pairwise(keyframes)) <= 1.01


@needs_ffmpeg
def test_hls_missing_and_existing_output_are_preserved(tmp_path):
    out = tmp_path / "received.mkv"
    with media_files(tmp_path) as origin:

        async def scenario():
            async def events(ws):
                await ws.wait_closed()

            async with serve(events, "127.0.0.1", 0) as server:
                client = LocalClient(
                    {"hls_url": origin + "/not-ready.m3u8"},
                    server.sockets[0].getsockname()[1],
                )
                cli = args(
                    "live", "watch", "2", "--output", str(out), "--startup-timeout", "1"
                )
                with pytest.raises(AylaError, match="HLS"):
                    await asyncio.wait_for(watch_live(cli, client), 6)
                assert not out.exists()
                out.write_bytes(b"user-owned")
                with pytest.raises(AylaError, match="已存在"):
                    await watch_live(cli, client)
                assert out.read_bytes() == b"user-owned"

        asyncio.run(scenario())
    assert list(tmp_path.iterdir()) == [out]


@needs_ffmpeg
@pytest.mark.parametrize("competitor", [True, False])
def test_recording_interrupted_after_data(tmp_path, monkeypatch, competitor):
    # Exercise Ctrl-C publication and a concurrent creator after FFmpeg opened its stage.
    source = tmp_path / "source.mka"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=0.3",
            "-c:a",
            "aac",
            str(source),
        ],
        check=True,
    )
    dest = tmp_path / "selected.mka"
    real_process = room_media.media_process

    async def scenario():
        ready = asyncio.Event()

        class PausedCapture:
            async def wait(self):
                ready.set()
                await asyncio.Event().wait()

        @asynccontextmanager
        async def staged(argv, **kwargs):
            if argv[0].endswith("ffmpeg"):
                shutil.copyfile(source, argv[-1])
                yield PausedCapture()
            else:
                async with real_process(argv, **kwargs) as proc:
                    yield proc

        monkeypatch.setattr(room_media, "media_process", staged)
        task = asyncio.create_task(room_media._record("http://127.0.0.1/example", dest))
        await asyncio.wait_for(ready.wait(), 3)
        assert not dest.exists()
        if competitor:
            dest.write_bytes(b"existing")
        task.cancel()
        with pytest.raises(FileExistsError if competitor else asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    assert dest.read_bytes() == (b"existing" if competitor else source.read_bytes())
    assert sorted(tmp_path.iterdir()) == sorted([source, dest])
