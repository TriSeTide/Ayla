"""Read-only chat/presence event streams with application heartbeats and resume."""

import asyncio
import json
import sys
import time

from websockets.exceptions import ConnectionClosed, InvalidHandshake

from .transport import AylaError, socket_session


def _list_ids(client):
    ids = []
    cursor = None
    seen = set()
    while True:
        query = {"pagination": "cursor", "limit": 100}
        if cursor:
            query["cursor"] = cursor
        page = client.request("GET", "/chat/conversations/", params=query)
        ids.extend(str(row["id"]) for row in page["results"])
        if not page.get("has_more"):
            return ids
        cursor = page.get("next_cursor")
        if not cursor or cursor in seen:
            raise ValueError("Server returned an incomplete conversation page cursor")
        seen.add(cursor)


async def _frames(ws):
    """Keep presence alive even on a busy connection."""
    loop = asyncio.get_running_loop()
    next_ping = loop.time() + 25
    while True:
        wait = next_ping - loop.time()
        if wait > 0:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=wait)
            except TimeoutError:
                pass
            else:
                frame = json.loads(raw)
                if frame.get("type") != "pong":
                    yield frame
                continue
        await ws.send(json.dumps({"type": "ping", "ts": int(time.time() * 1000)}))
        next_ping = loop.time() + 25


async def _resume(ws, conv, last):
    await ws.send(
        json.dumps(
            {"type": "resume", "conversation_id": conv, "last_message_seq": last}
        )
    )


async def _watch(args, client, presence):
    if args.retries < 0 or (args.count is not None and args.count < 1):
        raise ValueError("retries must be non-negative; count must be positive")
    heads = {}
    if not presence:
        if not args.all and not args.conversation:
            raise ValueError("Specify conversation IDs or --all")
        if args.all and args.conversation:
            raise ValueError("Use IDs or --all separately")
        if args.after is not None:
            if len(args.conversation) != 1 or args.after < 0:
                raise ValueError(
                    "--after requires one conversation and a non-negative sequence"
                )
            heads[str(args.conversation[0])] = args.after
        # The consumer silently ignores unauthorized subscriptions. Check explicit IDs first.
        for conv in args.conversation:
            await asyncio.to_thread(
                client.request,
                "GET",
                f"/chat/conversations/{conv}/",
                params={"metadata": "1"},
            )
    remaining = args.count
    for attempt in range(args.retries + 1):
        try:
            async with socket_session(
                client, "/ws/presence/" if presence else "/ws/chat/"
            ) as ws:
                if not presence:
                    convs = (
                        await asyncio.to_thread(_list_ids, client)
                        if args.all
                        else args.conversation
                    )
                    ids = list(dict.fromkeys(str(conv) for conv in convs))
                    fresh = [conv for conv in ids if conv not in heads]
                    for index in range(0, len(fresh), 100):
                        await ws.send(
                            json.dumps(
                                {
                                    "type": "subscribe",
                                    "conversation_ids": fresh[index : index + 100],
                                }
                            )
                        )
                    for conv in ids:
                        if conv in heads:
                            await _resume(ws, conv, heads[conv])
                replay_start = heads.copy()
                async for frame in _frames(ws):
                    kind = frame.get("type")
                    data = frame.get("data", {})
                    conv = str(data.get("conversation_id", ""))
                    if kind == "error":
                        raise ValueError(
                            f"Ayla socket: {frame.get('detail', 'request failed')}"
                        )
                    if kind == "chat.subscribed":
                        heads[conv] = int(data["last_seq"])
                    if kind in ("message.new", "message.poke", "elysia.reply") and conv:
                        heads[conv] = max(heads.get(conv, 0), int(data["seq"]))
                    if kind == "history.sync" and heads.get(conv, 0) < int(
                        data["last_seq"]
                    ):
                        # The backend replays at most 200 messages. Advance only by delivered seqs.
                        if heads.get(conv, 0) <= replay_start.get(conv, 0):
                            raise ValueError(
                                f"Could not resume conversation {conv} from seq {heads.get(conv, 0)}"
                            )
                        replay_start[conv] = heads[conv]
                        await _resume(ws, conv, heads[conv])
                        continue
                    if (
                        not presence
                        and args.all
                        and kind in ("group.created", "group.joined")
                    ):
                        new_id = str(
                            (
                                frame.get("conversation")
                                or data.get("conversation")
                                or data
                            ).get("id", "")
                        )
                        if new_id and new_id not in heads:
                            await ws.send(
                                json.dumps(
                                    {"type": "subscribe", "conversation_ids": [new_id]}
                                )
                            )
                    print(json.dumps(frame, ensure_ascii=False), flush=True)
                    if remaining is not None:
                        remaining -= 1
                        if remaining == 0:
                            return
        except (ConnectionClosed, InvalidHandshake, TimeoutError, OSError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            code = getattr(getattr(exc, "rcvd", None), "code", None)
            if status in (401, 403) or code in (4401, 4403) or attempt == args.retries:
                raise AylaError(
                    f"WebSocket connection failed ({status or code or type(exc).__name__})"
                ) from None
            print(
                f"WebSocket disconnected, reconnecting ({attempt + 1}/{args.retries})",
                file=sys.stderr,
            )
            await asyncio.sleep(min(2 ** min(attempt, 5), 30))


def register_watch(commands, *, presence=False):
    parser = commands.add_parser(
        "watch", help="Print live events as JSON lines; Ctrl-C exits"
    )
    if not presence:
        parser.add_argument("conversation", nargs="*", type=int)
        parser.add_argument(
            "--all",
            action="store_true",
            help="Subscribe to the account's conversation list",
        )
        parser.add_argument(
            "--after",
            type=int,
            help="Replay messages after this seq for one conversation",
        )
    parser.add_argument(
        "--count", type=int, help="Stop after this many non-heartbeat events"
    )
    parser.add_argument(
        "--retries", type=int, default=3, help="Reconnect budget (default: 3)"
    )
    parser.set_defaults(run=lambda a, c: asyncio.run(_watch(a, c, presence)))
