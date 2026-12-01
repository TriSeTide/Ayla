"""Console entry point shared by one-shot commands and the interactive shell."""

import argparse
import asyncio
import json
import math
import os
import shlex
import sys

import httpx
from websockets.exceptions import WebSocketException

from . import auth, chat, community, rooms
from .transport import AylaError, Client


def _timeout(value):
    try:
        seconds = float(value)
    except ValueError:
        seconds = 0
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("timeout 必须是正数（秒）")
    return seconds


def build_parser():
    parser = argparse.ArgumentParser(prog="ayla", description="Ayla Linux 命令行客户端")
    parser.add_argument(
        "--server",
        default=os.getenv("AYLA_SERVER", "https://s.ayla.trise.top:26211"),
        help="Ayla Web 或后端地址，可通过 AYLA_SERVER 设置",
    )
    parser.add_argument(
        "--ws-server",
        default=os.getenv("AYLA_WS_SERVER"),
        help="独立的 ws:// 或 wss:// 入口，默认跟随 --server",
    )
    parser.add_argument(
        "--state-dir",
        default=os.getenv("AYLA_STATE_DIR"),
        help="保存登录状态的私有目录，默认 $XDG_STATE_HOME/ayla",
    )
    parser.add_argument(
        "--timeout",
        default=30,
        type=_timeout,
        metavar="SECONDS",
        help="HTTP 与 WebSocket 握手超时秒数",
    )
    parser.add_argument("--compact", action="store_true", help="单行 JSON，适合管道")
    commands = parser.add_subparsers(dest="command", required=True)
    auth.register(commands)
    community.register(commands)
    chat.register(commands)
    rooms.register(commands)
    health = commands.add_parser("health", help="检查服务器健康")
    health.add_argument("--live", action="store_true", help="仅检查服务进程是否存活")
    health.set_defaults(
        run=lambda a, c: c.public("GET", "/health/live/" if a.live else "/health/")
    )
    commands.add_parser("shell", help="交互式输入命令，help 查看帮助，exit 离开")
    return parser


def _execute(args, client, compact):
    result = args.run(args, client)
    if result is not None:
        print(
            json.dumps(
                result,
                ensure_ascii=False,
                indent=None if compact else 2,
                separators=(",", ":") if compact else None,
            ),
            flush=True,
        )


def _failure(exc):
    # httpx/websockets exceptions may contain signed URLs and credentials.
    if isinstance(exc, httpx.HTTPStatusError):
        return f"媒体服务返回 HTTP {exc.response.status_code}"
    if isinstance(exc, httpx.HTTPError):
        return f"网络请求失败 ({type(exc).__name__})，请检查服务器地址和网络"
    if isinstance(exc, WebSocketException):
        return f"实时连接已关闭或握手失败 ({type(exc).__name__})"
    return str(exc) or type(exc).__name__


_HANDLED = (
    AylaError,
    ValueError,
    OSError,
    httpx.HTTPError,
    WebSocketException,
    RuntimeError,
    EOFError,
    asyncio.IncompleteReadError,
)


def _shell(parser, outer, client):
    """Keep credentials and connections for repeated commands; never persist entered lines."""
    print(
        "Ayla · 输入 help 查看命令，help chat 查看子命令，exit 退出。", file=sys.stderr
    )
    while True:
        try:
            line = input("ayla> " if sys.stdin.isatty() else "")
        except (EOFError, KeyboardInterrupt):
            return 0
        try:
            parts = shlex.split(line)
            if not parts:
                continue
            if parts[0] in ("exit", "quit"):
                return 0
            if parts[0] == "help":
                parts = parts[1:] + ["--help"]
            # Connection options belong to the shell launch, including when a default
            # differs from the server selected by the outer invocation.
            leading = (part for part in parts if part != "--compact")
            first = next(leading, "")
            if first.partition("=")[0] in {
                "--server",
                "--ws-server",
                "--state-dir",
                "--timeout",
            }:
                raise AylaError("请在启动 ayla shell 时设置服务器和连接选项")
            args = parser.parse_args(parts)
            if args.command == "shell":
                continue
            _execute(args, client, args.compact or outer.compact)
        except (
            SystemExit
        ):  # argparse help or invalid subcommand; leave the shell usable
            continue
        except KeyboardInterrupt:
            print("命令已中断", file=sys.stderr)
        except _HANDLED as exc:
            print(_failure(exc), file=sys.stderr)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        client = Client(
            args.server,
            state_dir=args.state_dir,
            timeout=args.timeout,
            ws_url=args.ws_server,
        )
        try:
            if args.command == "shell":
                return _shell(parser, args, client)
            _execute(args, client, args.compact)
        finally:
            client.close()
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        return 0
    except _HANDLED as exc:
        print(_failure(exc), file=sys.stderr)
        return 1
    return 0
