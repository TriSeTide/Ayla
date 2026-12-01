"""RTC acceptance with a private loopback LiveKit instance, never the deployment."""

import argparse
import asyncio
import json
import os
import secrets
import socket
import subprocess
import wave
from array import array
from contextlib import ExitStack
from unittest.mock import Mock

import pytest
from websockets.asyncio.server import serve

from ayla_cli.room_voice import _gain, join_voice
from ayla_cli.rooms import register
from ayla_cli.transport import AylaError


def join_args(*options):
    parser = argparse.ArgumentParser()
    register(parser.add_subparsers(required=True))
    return parser.parse_args(["voice", "join", "7", "--no-play", *options])


def test_gain_changes_audio_and_clamps():
    pcm = array("h", [-32000, 1000, 30000]).tobytes()
    assert list(array("h", _gain(pcm, 2))) == [-32768, 2000, 32767]
    assert _gain(pcm, 0) == bytes(6)


def test_missing_media_compensates_membership():
    pytest.importorskip("livekit.rtc")
    client = Mock()
    client.request.return_value = {"joined": True, "media": {"livekit": None}}
    with pytest.raises(AylaError, match="凭据"):
        asyncio.run(join_voice(join_args(), client))
    assert [call.args for call in client.request.call_args_list] == [
        ("POST", "/voice/channels/7/join/"),
        ("POST", "/voice/channels/7/leave/"),
    ]


@pytest.mark.skipif(
    not os.environ.get("AYLA_TEST_LIVEKIT_SERVER_BIN"),
    reason="set AYLA_TEST_LIVEKIT_SERVER_BIN to an isolated LiveKit server executable",
)
def test_two_party_voice_file_to_wav(tmp_path):
    pytest.importorskip("livekit.rtc")
    api = pytest.importorskip("livekit.api")
    # Allocate independent fixture ports; keys exist only for the life of this test.
    with ExitStack() as sockets:
        ports = []
        for sock_type in (socket.SOCK_STREAM, socket.SOCK_STREAM, socket.SOCK_DGRAM):
            sock = sockets.enter_context(socket.socket(socket.AF_INET, sock_type))
            sock.bind(("127.0.0.1", 0))
            ports.append(sock.getsockname()[1])
    api_key, secret = "ayla-cli-test", secrets.token_hex(32)
    config = {
        "port": ports[0],
        "bind_addresses": ["127.0.0.1"],
        "keys": {api_key: secret},
        "rtc": {
            "tcp_port": ports[1],
            "udp_port": ports[2],
            "node_ip": "127.0.0.1",
            "use_external_ip": False,
            "enable_loopback_candidate": True,
            "interfaces": {"includes": ["lo"]},
        },
    }
    conf = tmp_path / "livekit.json"
    conf.write_text(json.dumps(config))
    sample = tmp_path / "input.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=493.9:duration=2",
            str(sample),
        ],
        check=True,
    )

    class LocalVoiceClient:
        timeout = 12

        def __init__(self, user, ws_port):
            self.user = user
            self.ws_url = f"ws://127.0.0.1:{ws_port}"
            self.calls = []

        def token(self):
            return self.user

        def request(self, method, path):
            assert method == "POST" and path.startswith("/voice/channels/7/")
            self.calls.append(path.split("/")[-2])
            if self.calls[-1] == "join":
                grants = api.VideoGrants(
                    room_join=True, room="fixture", can_publish=True, can_subscribe=True
                )
                jwt = (
                    api.AccessToken(api_key, secret)
                    .with_identity(self.user)
                    .with_grants(grants)
                    .to_jwt()
                )
                return {
                    "media": {
                        "livekit": {
                            "identity": self.user,
                            "token": jwt,
                            "url": f"ws://127.0.0.1:{ports[0]}",
                        }
                    }
                }
            return {"ok": True}

    async def scenario():
        instance = await asyncio.create_subprocess_exec(
            os.environ["AYLA_TEST_LIVEKIT_SERVER_BIN"],
            "--config",
            str(conf),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            for _ in range(150):
                try:
                    _, writer = await asyncio.open_connection("127.0.0.1", ports[0])
                except OSError:
                    if instance.returncode is not None:
                        pytest.fail("isolated LiveKit server failed to start")
                    await asyncio.sleep(0.05)
                else:
                    writer.close()
                    await writer.wait_closed()
                    break
            registered = asyncio.Event()
            observed = []

            async def signals(ws):
                assert (json.loads(await ws.recv()))["channel_ids"] == ["7"]
                await ws.send(
                    json.dumps(
                        {"type": "voice.subscribed", "data": {"channel_id": "7"}}
                    )
                )
                if ws.request.path.endswith("listener"):
                    registered.set()
                async for raw in ws:
                    event = json.loads(raw)
                    if event["type"] == "voice.mute":
                        observed.append((ws.request.path, event["muted"]))

            async with serve(signals, "127.0.0.1", 0) as server:
                ws_port = server.sockets[0].getsockname()[1]
                listener = LocalVoiceClient("listener", ws_port)
                speaker = LocalVoiceClient("speaker", ws_port)
                receiver = asyncio.create_task(
                    join_voice(
                        join_args("--record-dir", str(tmp_path / "incoming")), listener
                    )
                )
                try:
                    await asyncio.wait_for(registered.wait(), 8)
                    await asyncio.sleep(0.5)
                    await asyncio.wait_for(
                        join_voice(join_args("--input", str(sample)), speaker), 20
                    )
                    await asyncio.sleep(0.25)
                finally:
                    receiver.cancel()
                    (result,) = await asyncio.gather(receiver, return_exceptions=True)
                    assert isinstance(result, asyncio.CancelledError), repr(result)
                assert speaker.calls == listener.calls == ["join", "leave"]
                assert any(
                    path.endswith("speaker") and not mute for path, mute in observed
                )
        finally:
            if instance.returncode is None:
                instance.terminate()
                try:
                    await asyncio.wait_for(instance.wait(), 5)
                except TimeoutError:
                    instance.kill()
                    await instance.wait()

    asyncio.run(scenario())
    (recorded,) = list((tmp_path / "incoming").glob("*.wav"))
    with wave.open(str(recorded), "rb") as received:
        assert received.getframerate() == 48000
        assert received.getnframes() > 12000
        assert max(array("h", received.readframes(received.getnframes()))) > 100
