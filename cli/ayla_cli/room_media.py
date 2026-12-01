"""Foreground ownership of live media processes and Ayla room event sockets."""

import asyncio
import json
import os
import shutil
import signal
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from websockets.exceptions import ConnectionClosed

from .transport import AylaError, socket_session


def run_room(coro):
    async def main():
        loop = asyncio.get_running_loop()
        current = asyncio.current_task()
        loop.add_signal_handler(signal.SIGTERM, current.cancel)
        try:
            await coro
        finally:
            loop.remove_signal_handler(signal.SIGTERM)

    try:
        asyncio.run(main())
    except asyncio.CancelledError:
        raise KeyboardInterrupt from None


def emit(event):
    print(json.dumps(event, ensure_ascii=False), flush=True)


async def race(*awaitables):
    """Return when one foreground component completes; cancel and reap the others."""
    tasks = [asyncio.ensure_future(item) for item in awaitables]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def executable(name):
    path = shutil.which(name)
    if not path:
        raise AylaError(f"找不到 {name}，请安装 Linux FFmpeg 工具包")
    return path


@asynccontextmanager
async def media_process(argv, **options):
    # FFmpeg diagnostics include stream keys embedded in URLs; do not echo its command line.
    process = await asyncio.create_subprocess_exec(
        *argv, stderr=options.pop("stderr", asyncio.subprocess.DEVNULL), **options
    )
    try:
        yield process
    finally:
        if process.returncode is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(process.wait(), timeout=4)
            except TimeoutError:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await process.wait()


async def checked_wait(process, label):
    code = await process.wait()
    if code:
        raise AylaError(f"{label} 退出（状态 {code}），请检查媒体格式、设备或流地址")


async def _pings(socket):
    while True:
        await asyncio.sleep(30)
        await socket.send(json.dumps({"type": "ping", "ts": int(time.time() * 1000)}))


async def room_events(client, path, handle, connect=None, disconnect=None, ready=None):
    """Maintain application-level presence and resubscribe after bounded network retries."""
    for attempt in range(5):
        try:
            async with socket_session(client, path) as socket:
                if connect:
                    await connect(socket)
                if ready:
                    ready.set()

                async def receive():
                    async for raw in socket:
                        event = json.loads(raw)
                        if event.get("type") == "error":
                            raise AylaError(
                                "房间服务拒绝操作：" + str(event.get("detail", ""))
                            )
                        if event.get("type") != "pong":
                            await handle(event)
                    raise AylaError("房间事件连接已关闭")

                await race(receive(), _pings(socket))
        except (ConnectionClosed, OSError, TimeoutError) as error:
            close = getattr(error, "rcvd", None)
            code = getattr(close, "code", None)
            if code in (4401, 4403, 4404) or attempt == 4:
                raise AylaError(
                    f"房间事件连接中断（{code or type(error).__name__}）"
                ) from None
        finally:
            if disconnect:
                disconnect()
        print(
            "房间连接中断，正在重新订阅；断线期间的事件可用 history 补读。",
            file=sys.stderr,
        )
        await asyncio.sleep(2**attempt)


def media_url(base, raw, schemes):
    if not isinstance(raw, str) or not raw:
        raise AylaError("服务端没有提供所需媒体地址")
    value = urljoin(base.rstrip("/") + "/", raw)
    parsed = urlsplit(value)
    if (
        parsed.scheme not in schemes
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise AylaError("服务端返回的媒体地址无效")
    return value


_NETWORK_PROTOCOLS = ["-protocol_whitelist", "http,https,tcp,tls,crypto"]


async def _has_packets(source, network=False):
    cmd = [
        executable("ffprobe"),
        "-v",
        "error",
        "-analyzeduration",
        "1000000",
        "-probesize",
        "1048576",
        "-read_intervals",
        "%+#1",
        "-show_entries",
        "packet=stream_index",
        "-of",
        "csv=p=0",
    ]
    if network:
        cmd.extend(_NETWORK_PROTOCOLS)
    else:
        cmd.extend(["-protocol_whitelist", "file"])
    async with media_process(
        [*cmd, str(source)], stdout=asyncio.subprocess.PIPE
    ) as proc:
        output, _ = await proc.communicate()
        return proc.returncode == 0 and bool(output.strip())


async def _wait_hls(url, seconds):
    # SRS can report an active RTMP publisher before the first HLS segment exists.
    try:
        async with asyncio.timeout(seconds):
            while not await _has_packets(url, network=True):
                await asyncio.sleep(0.5)
    except TimeoutError:
        raise AylaError(f"HLS 在 {seconds} 秒内没有提供可读取的媒体分片") from None


async def _record(url, target):
    # Stage alongside target. Publish only a playable capture, never replace another writer.
    with tempfile.TemporaryDirectory(prefix=".ayla-live-", dir=target.parent) as temp:
        stage = Path(temp) / ("recording" + target.suffix)
        program = [
            executable("ffmpeg"),
            "-nostdin",
            "-n",
            "-loglevel",
            "error",
            *_NETWORK_PROTOCOLS,
            "-i",
            url,
            "-c",
            "copy",
            str(stage),
        ]
        cancelled = False
        try:
            async with media_process(program) as proc:
                await checked_wait(proc, "直播录制")
        except asyncio.CancelledError:
            # SIGTERM gives FFmpeg the chance to close the container on Ctrl-C.
            cancelled = True
        if stage.is_file() and await _has_packets(stage):
            os.link(stage, target)
        elif not cancelled:
            raise AylaError("录制结果没有可读取的音视频数据")
        if cancelled:
            raise asyncio.CancelledError


async def watch_live(args, client):
    root = f"/live/channels/{args.channel}/"
    descriptor = await asyncio.to_thread(client.request, "GET", root)
    url = None
    target = None
    if not args.events_only:
        url = media_url(
            client.base_url, descriptor.get(args.format + "_url"), {"https", "http"}
        )
        executable("ffmpeg" if args.output else "ffplay")
        if args.format == "hls" or args.output:
            executable("ffprobe")
        if args.output:
            target = Path(args.output).expanduser().absolute()
            if target.exists() or target.is_symlink():
                raise AylaError("输出文件已存在，请指定新的文件")
            if target.suffix.lower() not in {
                ".mkv",
                ".mka",
                ".mp4",
                ".m4a",
                ".mov",
                ".ts",
                ".flv",
                ".webm",
                ".avi",
                ".aac",
                ".mp3",
                ".ogg",
                ".opus",
            }:
                raise AylaError("请指定单文件媒体容器，例如 .mkv、.mp4 或 .ts")
    ready = asyncio.Event()

    async def handle(event):
        emit(event)

    async def play():
        await ready.wait()
        last_status = None
        while True:
            state = await asyncio.to_thread(client.request, "GET", root + "status/")
            current = state.get("status")
            if current not in {"idle", "degraded", "live"}:
                raise AylaError("直播状态响应无效")
            if current != last_status:
                emit({"type": "live.status", **state})
                last_status = current
            if current == "live":
                break
            if current == "degraded":
                print("SRS 状态暂时不可查询，正在直接连接媒体流。", file=sys.stderr)
                break
            await asyncio.sleep(10)
        if args.format == "hls":
            await _wait_hls(url, args.startup_timeout)
        if target is not None:
            await _record(url, target)
        else:
            program = [
                executable("ffplay"),
                "-hide_banner",
                "-loglevel",
                "error",
                "-autoexit",
                *_NETWORK_PROTOCOLS,
                url,
            ]
            async with media_process(program) as process:
                await checked_wait(process, "直播播放器")

    events = room_events(client, f"/ws/live/{args.channel}/", handle, ready=ready)
    if url:
        await race(events, play())
    else:
        await events


async def push_live(args, client):
    source = Path(args.file).resolve(strict=True)
    if not source.is_file():
        raise AylaError("请选择本地媒体文件")
    ffmpeg = executable("ffmpeg")
    room = await asyncio.to_thread(
        client.request, "GET", f"/live/channels/{args.channel}/"
    )
    if not room.get("is_owner") or not room.get("rtmp_url"):
        raise AylaError("仅频道所有者可以推流")
    url = media_url(client.base_url, room["rtmp_url"], {"rtmp", "rtmps"})
    cmd = [
        ffmpeg,
        "-nostdin",
        "-loglevel",
        "error",
        "-re",
        "-i",
        str(source),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-force_key_frames",
        "expr:gte(t,n_forced*1)",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-f",
        "flv",
        url,
    ]
    async with media_process(cmd) as process:
        await checked_wait(process, "FFmpeg 推流")
