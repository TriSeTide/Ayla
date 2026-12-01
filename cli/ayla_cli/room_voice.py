"""LiveKit call, with explicit ownership of Linux capture, playback and room membership."""

import asyncio
import json
import math
import os
import re
import sys
import uuid
import wave
from array import array
from contextlib import ExitStack
from pathlib import Path

from .room_media import checked_wait, emit, executable, media_process, race, room_events
from .transport import AylaError

RATE = 48000
FRAME_BYTES = RATE // 50 * 2  # 20 ms, mono signed 16-bit PCM
CONTROLS = "mute | unmute | gain 0..2 | volume USER_ID 0..1 | members | quit"


def _volume(text, ceiling):
    val = float(text)
    if not math.isfinite(val) or not 0 <= val <= ceiling:
        raise ValueError(f"音量必须在 0 至 {ceiling} 之间")
    return val


def _gain(data, volume):
    if volume == 1:
        return data
    if volume == 0:
        return bytes(len(data))
    samples = array("h")
    samples.frombytes(data)
    return array(
        "h", (max(-32768, min(32767, round(s * volume))) for s in samples)
    ).tobytes()


class VoiceCall:
    def __init__(self, rtc, args, client, config):
        self.rtc, self.args, self.client = rtc, args, client
        self.identity = config["identity"]
        self.root = f"/voice/channels/{args.channel}/"
        self.room = rtc.Room()
        self.socket = None
        self.capture_task = None
        self.playbacks = {}
        self.gain = 1.0
        self.volumes = {}
        self.publishing = False
        self.stopped = asyncio.Event()
        self.subscribed = asyncio.Event()
        self.failure = asyncio.get_running_loop().create_future()
        self.room.on("track_subscribed", self.on_track)
        self.room.on("track_unsubscribed", self.off_track)
        self.room.on("disconnected", self.on_disconnected)
        self.room.on("active_speakers_changed", self.on_speakers)
        self.closing = False

    def on_speakers(self, participants):
        emit({"type": "voice.speakers", "users": [p.identity for p in participants]})

    def on_disconnected(self, *_):
        if not self.closing and not self.failure.done():
            self.failure.set_result(AylaError("LiveKit 媒体连接已关闭"))

    def supervise(self, task):
        def done(fut):
            if not fut.cancelled():
                error = fut.exception()
                if error is not None and not self.failure.done():
                    self.failure.set_result(error)

        task.add_done_callback(done)
        return task

    def on_track(self, track, publication, participant):
        if (
            track.kind != self.rtc.TrackKind.KIND_AUDIO
            or publication.sid in self.playbacks
        ):
            return
        if self.args.no_play and not self.args.record_dir:
            return
        task = self.supervise(
            asyncio.create_task(self.receive_audio(track, participant.identity))
        )
        self.playbacks[publication.sid] = task
        task.add_done_callback(
            lambda t: (
                self.playbacks.pop(publication.sid, None)
                if self.playbacks.get(publication.sid) is t
                else None
            )
        )

    def off_track(self, _track, publication, _participant):
        task = self.playbacks.get(publication.sid)
        if task is not None:
            task.cancel()

    async def receive_audio(self, track, identity):
        stream = self.rtc.AudioStream(
            track, sample_rate=RATE, num_channels=1, capacity=100
        )
        try:
            with ExitStack() as files:
                recording = None
                if self.args.record_dir:
                    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", identity)[:64]
                    name = f"{safe_id}-{uuid.uuid4().hex}.wav"
                    handle = files.enter_context(
                        (Path(self.args.record_dir) / name).open("xb")
                    )
                    recording = files.enter_context(wave.open(handle, "wb"))
                    recording.setparams((1, 2, RATE, 0, "NONE", "not compressed"))

                async def drain(player):
                    async for event in stream:
                        data = bytes(event.frame.data)
                        if recording:
                            recording.writeframesraw(data)
                        if player:
                            player.stdin.write(
                                _gain(data, self.volumes.get(identity, 1.0))
                            )
                            await player.stdin.drain()

                if self.args.no_play:
                    await drain(None)
                else:
                    cmd = [
                        executable("ffplay"),
                        "-loglevel",
                        "error",
                        "-nodisp",
                        "-autoexit",
                        "-fflags",
                        "nobuffer",
                        "-probesize",
                        "32",
                        "-f",
                        "s16le",
                        "-ar",
                        str(RATE),
                        "-ch_layout",
                        "mono",
                        "-i",
                        "pipe:0",
                    ]
                    async with media_process(
                        cmd, stdin=asyncio.subprocess.PIPE
                    ) as proc:
                        await race(drain(proc), checked_wait(proc, "扬声器播放"))
        finally:
            await stream.aclose()

    async def report_mute(self):
        if self.socket:
            await self.socket.send(
                json.dumps(
                    {
                        "type": "voice.mute",
                        "channel_id": str(self.args.channel),
                        "muted": not self.publishing,
                    }
                )
            )

    async def capture(self, file_path=None):
        ffmpeg = executable("ffmpeg")
        capture = (
            ["-re", "-i", str(file_path)]
            if file_path
            else ["-f", "pulse", "-i", self.args.device]
        )
        cmd = [
            ffmpeg,
            "-nostdin",
            "-loglevel",
            "error",
            *capture,
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(RATE),
            "-f",
            "s16le",
            "pipe:1",
        ]
        source = self.rtc.AudioSource(RATE, 1)
        pub = None
        try:
            async with media_process(cmd, stdout=asyncio.subprocess.PIPE) as proc:
                track = self.rtc.LocalAudioTrack.create_audio_track(
                    "microphone", source
                )
                opts = self.rtc.TrackPublishOptions(
                    source=self.rtc.TrackSource.SOURCE_MICROPHONE
                )
                pub = await self.room.local_participant.publish_track(track, opts)
                received = False
                while True:
                    try:
                        data = await proc.stdout.readexactly(FRAME_BYTES)
                    except asyncio.IncompleteReadError as exc:
                        data = exc.partial
                    if data:
                        if not received:
                            received = self.publishing = True
                            await self.report_mute()
                        frame = self.rtc.AudioFrame(
                            _gain(data, self.gain), RATE, 1, len(data) // 2
                        )
                        await source.capture_frame(frame)
                    if len(data) < FRAME_BYTES:
                        break
                await checked_wait(proc, "音频采集")
                if not received:
                    raise AylaError("音频输入没有产生样本")
                await source.wait_for_playout()
                if file_path:
                    self.stopped.set()
                else:
                    raise AylaError("麦克风输入已断开")
        finally:
            self.publishing = False
            try:
                if pub:
                    await self.room.local_participant.unpublish_track(pub.sid)
            finally:
                await source.aclose()
            await self.report_mute()

    async def toggle(self, enabled):
        if self.capture_task:
            if enabled and not self.capture_task.done():
                return
            self.capture_task.cancel()
            await asyncio.gather(self.capture_task, return_exceptions=True)
            self.capture_task = None
        if enabled:
            self.capture_task = self.supervise(
                asyncio.create_task(self.capture(self.args.input))
            )

    async def controls(self):
        loop = asyncio.get_running_loop()
        reader = asyncio.StreamReader()
        transport, _ = await loop.connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader),
            os.fdopen(os.dup(sys.stdin.fileno()), "rb", buffering=0),
        )
        print(CONTROLS, file=sys.stderr)
        try:
            while line := await reader.readline():
                parts = line.decode(errors="replace").strip().split()
                try:
                    match parts:
                        case ["mute"]:
                            await self.toggle(False)
                        case ["unmute"]:
                            await self.toggle(True)
                        case ["gain", value]:
                            self.gain = _volume(value, 2.0)
                        case ["volume", user, value]:
                            self.volumes[user] = _volume(value, 1.0)
                        case ["members"]:
                            emit(
                                {
                                    "type": "voice.participants",
                                    "local": self.identity,
                                    "remote": list(self.room.remote_participants),
                                }
                            )
                        case ["quit"] | ["exit"]:
                            break
                        case _:
                            print(CONTROLS, file=sys.stderr)
                except ValueError as error:
                    print(str(error), file=sys.stderr)
        finally:
            transport.close()

    async def bind_socket(self, ws):
        # Subscribe only after joining. The server silently ignores non-members.
        await ws.send(
            json.dumps({"type": "subscribe", "channel_ids": [str(self.args.channel)]})
        )
        async with asyncio.timeout(10):
            while True:
                event = json.loads(await ws.recv())
                if event.get("type") == "voice.subscribed" and str(
                    event.get("data", {}).get("channel_id")
                ) == str(self.args.channel):
                    break
                await self.handle_event(event)
        self.socket = ws
        await self.report_mute()

    async def handle_event(self, event):
        data = event.get("data") or {}
        if (
            event["type"] == "voice.state"
            and str(data.get("user_id")) == self.identity
            and data.get("state") == "left"
        ):
            raise AylaError("当前账号已离开此语音房")
        if event["type"] == "error":
            raise AylaError("语音房拒绝操作：" + str(event.get("detail", "")))
        emit(event)

    def unbind_socket(self):
        self.socket = None

    async def membership_heartbeat(self):
        while True:
            await asyncio.sleep(40)
            await asyncio.to_thread(
                self.client.request, "POST", self.root + "heartbeat/"
            )

    async def connected(self, config):
        # Keep credentials in memory. Owner supplies the URL and admission token.
        try:
            await asyncio.wait_for(
                self.room.connect(config["url"], config["token"]), self.client.timeout
            )
        except (self.rtc.ConnectError, TimeoutError, OSError) as error:
            raise AylaError(f"LiveKit 媒体连接失败（{type(error).__name__}）") from None
        await self.subscribed.wait()
        if self.args.mic or self.args.input:
            await self.toggle(True)
        emit({"type": "voice.connected", "channel_id": self.args.channel})
        waiters = [self.stopped.wait()]
        if sys.stdin.isatty():
            waiters.append(self.controls())
        await race(*waiters)

    async def run(self, config):
        async def check_failure():
            raise await self.failure

        try:
            await race(
                self.connected(config),
                self.membership_heartbeat(),
                check_failure(),
                room_events(
                    self.client,
                    "/ws/voice/",
                    self.handle_event,
                    self.bind_socket,
                    self.unbind_socket,
                    self.subscribed,
                ),
            )
        finally:
            self.closing = True
            self.unbind_socket()
            await self.toggle(False)
            tasks = list(self.playbacks.values())
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await self.room.disconnect()


async def join_voice(args, client):
    try:
        from livekit import rtc
    except ImportError:
        raise AylaError(
            "语音通话需要可选依赖：请安装 ayla-cli[voice]（或 uv sync --extra voice）"
        ) from None
    if args.input:
        args.input = Path(args.input).resolve(strict=True)
        if not args.input.is_file():
            raise AylaError("请选择本地音频文件")
    if args.input or args.mic:
        executable("ffmpeg")
    if not args.no_play:
        executable("ffplay")
    if args.record_dir:
        Path(args.record_dir).mkdir(mode=0o700, parents=True, exist_ok=True)
    root = f"/voice/channels/{args.channel}/"
    # Finish an already submitted admission even if interrupted, then release its membership.
    admission = asyncio.create_task(
        asyncio.to_thread(client.request, "POST", root + "join/")
    )
    try:
        result = await asyncio.shield(admission)
        config = (result.get("media") or {}).get("livekit") or {}
        if not all(config.get(key) for key in ("url", "token", "identity")):
            raise AylaError("频道未提供 LiveKit 媒体凭据，无法建立通话")
        if not str(config["url"]).startswith(("ws://", "wss://")):
            raise AylaError("LiveKit 媒体地址无效")
        await VoiceCall(rtc, args, client, config).run(config)
    finally:
        if not admission.done():
            await asyncio.shield(admission)
        if not admission.cancelled() and admission.exception() is None:
            await asyncio.to_thread(client.request, "POST", root + "leave/")
