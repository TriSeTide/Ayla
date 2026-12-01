"""Voice and live channel commands for Ayla."""

import argparse

from .chat_media import segment, upload


def _id(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def _register_group(subparsers, kind):
    top = subparsers.add_parser(
        kind,
        help={"live": "Live broadcasts and danmaku", "voice": "Voice rooms and calls"}[
            kind
        ],
    )
    ops = top.add_subparsers(dest="room_action", required=True)
    top.set_defaults(room_kind=kind, run=_request)
    return ops


def _page(parser, default, history=False):
    parser.add_argument("--limit", type=_id, default=default)
    parser.add_argument("--cursor")
    if history:
        parser.add_argument("--before-id")


def _visibility(parser):
    parser.add_argument("--visibility", choices=["public", "friends", "group"])
    allowed = parser.add_mutually_exclusive_group()
    allowed.add_argument(
        "--clear-groups", dest="allowed_group_ids", action="store_const", const=[]
    )
    allowed.add_argument(
        "--allowed-group", dest="allowed_group_ids", action="append", metavar="GROUP_ID"
    )


def _channel(ops, name, help_text):
    parser = ops.add_parser(name, help=help_text)
    parser.add_argument("channel", type=_id, metavar="CHANNEL_ID")
    return parser


def register(subparsers):
    for kind in ("live", "voice"):
        ops = _register_group(subparsers, kind)
        listing = ops.add_parser("list", help="Browse a cursor page of channels")
        _page(listing, 20)
        listing.add_argument("--group-id")
        listing.add_argument("--visibility", choices=["public", "friends", "group"])
        listing.add_argument(
            "--friends", action="store_true", help="Only channels created by friends"
        )
        listing.add_argument("--owner")
        if kind == "live":
            listing.add_argument(
                "--status", choices=["live", "idle", "ended", "offline"]
            )
            listing.add_argument("--only-live", action="store_true")
        else:
            listing.add_argument("--occupied", action="store_true")

        create = ops.add_parser("create", help="Create a channel")
        field = "title" if kind == "live" else "name"
        create.add_argument(field)
        create.add_argument("--group", help="Origin group")
        _visibility(create)
        update = _channel(ops, "update", "Edit channel details")
        if kind == "live":
            update.add_argument("--title")
            for parser in (create, update):
                parser.add_argument("--description")
                cover = parser.add_mutually_exclusive_group()
                cover.add_argument("--cover", help="Existing cover URL")
                cover.add_argument("--cover-file", help="Upload a local cover image")
        else:
            update.add_argument("name")
        _visibility(update)
        _channel(ops, "show", "Show channel details")
        _channel(ops, "delete", "Delete a channel you manage")

        if kind == "live":
            for name, desc in (
                ("start", "Mark your channel live"),
                ("stop", "Mark your channel ended"),
                ("status", "Read actual streaming status from SRS"),
                ("viewers", "Show current viewers"),
                (
                    "addresses",
                    "Print playback addresses and owner-only stream credentials",
                ),
            ):
                _channel(ops, name, desc)
            _page(_channel(ops, "history", "Read a page of danmaku"), 50, history=True)
            send = _channel(ops, "send", "Send a danmaku with optional uploaded image")
            send.add_argument("content", nargs="?", default="")
            media = send.add_mutually_exclusive_group()
            media.add_argument("--media-id")
            media.add_argument("--image", help="Upload and attach a local image")
            watch = _channel(
                ops, "watch", "Watch a stream and follow live room events until exit"
            )
            sink = watch.add_mutually_exclusive_group()
            sink.add_argument(
                "--output", metavar="FILE", help="Record to a new file using FFmpeg"
            )
            sink.add_argument(
                "--events-only",
                action="store_true",
                help="Follow events without a player",
            )
            watch.add_argument("--format", choices=["hls", "flv"], default="hls")
            watch.add_argument(
                "--startup-timeout",
                type=_id,
                default=30,
                metavar="SECONDS",
                help="Maximum time to wait for HLS media after the publisher is live",
            )
            watch.set_defaults(run=_watch)
            push = _channel(
                ops, "push", "Broadcast a local media file to your RTMP channel"
            )
            push.add_argument("file")
            push.set_defaults(run=_push)
        else:
            _page(_channel(ops, "members", "Read a page of channel members"), 20)
            _page(
                _channel(ops, "history", "Read a page of room messages"),
                50,
                history=True,
            )
            send = _channel(ops, "send", "Send a message to a joined room")
            send.add_argument("content", nargs="?", default="")
            media = send.add_mutually_exclusive_group()
            media.add_argument("--media-id")
            media.add_argument("--image", help="Upload and attach a local image")
            for action in ("kick", "transfer"):
                cmd = _channel(
                    ops,
                    action,
                    "Remove a member"
                    if action == "kick"
                    else "Transfer channel ownership",
                )
                cmd.add_argument("user_id")
            _channel(ops, "leave", "Clear your membership of this channel")
            join = _channel(ops, "join", "Join a LiveKit room; Ctrl-C to leave")
            source = join.add_mutually_exclusive_group()
            source.add_argument(
                "--mic", action="store_true", help="Start with microphone enabled"
            )
            source.add_argument(
                "--input",
                metavar="FILE",
                help="Publish audio from a local file, then leave",
            )
            join.add_argument(
                "--device",
                default="default",
                help="PulseAudio/PipeWire source for microphone",
            )
            join.add_argument(
                "--record-dir", metavar="DIR", help="Save each incoming track as WAV"
            )
            join.add_argument(
                "--no-play", action="store_true", help="Suppress speaker output"
            )
            join.set_defaults(run=_join)


def _request(args, client):
    kind, action = args.room_kind, args.room_action
    root = f"/{kind}/channels/"
    route = root if not hasattr(args, "channel") else f"{root}{args.channel}/"
    fields = vars(args)

    def present(*keys):
        return {
            key: fields[key]
            for key in keys
            if key in fields and fields[key] is not None
        }

    def params(*keys):
        result = present(*keys)
        return {
            key: ("1" if val is True else val)
            for key, val in result.items()
            if val is not False
        }

    if action == "list":
        response = client.request(
            "GET",
            root,
            params=params(
                "limit",
                "cursor",
                "group_id",
                "friends",
                "visibility",
                "owner",
                "occupied",
                "only_live",
                "status",
            ),
        )
    elif action in {"create", "update"}:
        body = present(
            "title",
            "name",
            "description",
            "group",
            "cover",
            "visibility",
            "allowed_group_ids",
        )
        if action == "create" and args.group:
            selected = args.allowed_group_ids
            if kind == "voice" or selected is None:
                body["allowed_group_ids"] = list(
                    dict.fromkeys([args.group, *(selected or [])])
                )
        # Selecting only groups must not accidentally publish to the public catalog.
        if args.allowed_group_ids and "visibility" not in body:
            body["visibility"] = "group"
        visibility = body.get("visibility")
        if action == "create" and body.get("group") and visibility is None:
            visibility = "group"
        if visibility == "group" and body.get("allowed_group_ids") == []:
            raise ValueError("group visibility requires at least one allowed group")
        if fields.get("cover_file"):
            image_id = segment(upload(client, args.cover_file, "image")["media_id"])
            body["cover"] = f"/api/v1/media/{image_id}/content"
        if not body:
            raise ValueError("supply at least one field to update")
        response = client.request(
            "POST" if action == "create" else "PATCH", route, json=body
        )
    elif action in {"show", "addresses"}:
        response = client.request("GET", route)
        if action == "addresses":
            return {
                key: response.get(key)
                for key in ("hls_url", "flv_url", "rtmp_url", "stream_key")
            }
    elif action == "delete":
        response = client.request("DELETE", route)
    elif action in {"start", "stop"}:
        response = client.request("POST", f"{route[:-1]}:{action}/")
    elif action in {"viewers", "status", "leave"}:
        response = client.request(
            "POST" if action == "leave" else "GET", route + action + "/"
        )
    elif action in {"kick", "transfer"}:
        user = segment(args.user_id)
        response = client.request(
            "POST", f"{route}members/{user}/action/", json={"action": action}
        )
    elif action in {"history", "members", "send"}:
        suffix = (
            "members"
            if action == "members"
            else ("messages" if kind == "voice" else "danmaku")
        )
        if action == "send":
            body = present("content", "media_id")
            if args.image:
                body["media_id"] = upload(client, args.image, "image")["media_id"]
            if not args.content.strip() and not body.get("media_id"):
                raise ValueError("provide content, --image or --media-id")
            response = client.request("POST", f"{route}{suffix}/", json=body)
        else:
            response = client.request(
                "GET",
                f"{route}{suffix}/",
                params={
                    "pagination": "cursor",
                    **params("limit", "cursor", "before_id"),
                },
            )
    else:
        raise ValueError(f"unknown {kind} action: {action}")
    if kind == "live" and action in {
        "list",
        "create",
        "show",
        "update",
        "start",
        "stop",
    }:
        # Only an explicit 'addresses' command may print an owner's publishing credentials.
        return _hide_addresses(response)
    return response


def _hide_addresses(response):
    if isinstance(response, dict):
        hidden = {"rtmp_url", "stream_key", "hls_url", "flv_url"}
        return {
            key: _hide_addresses(value)
            for key, value in response.items()
            if key not in hidden
        }
    if isinstance(response, list):
        return [_hide_addresses(row) for row in response]
    return response


def _watch(args, client):
    from .room_media import run_room, watch_live

    run_room(watch_live(args, client))


def _push(args, client):
    from .room_media import push_live, run_room

    run_room(push_live(args, client))


def _join(args, client):
    from .room_media import run_room
    from .room_voice import join_voice

    run_room(join_voice(args, client))
