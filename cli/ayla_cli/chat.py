"""Chat, emoji and attachment commands corresponding to Ayla Web's composer."""

import argparse
import json
import sys
import uuid
from pathlib import Path

from . import chat_draft, chat_media, chat_share
from .chat_media import KINDS, segment
from .chat_watch import register_watch


def _conversation(args):
    return f"/chat/conversations/{args.conversation}/"


def _nonempty(value):
    if not value.strip():
        raise argparse.ArgumentTypeError("A non-empty value is required")
    return value


def _on_off(value):
    if value not in ("on", "off"):
        raise argparse.ArgumentTypeError("choose on or off")
    return value == "on"


def _page(parser, *, query=False, before=False):
    parser.add_argument("--cursor")
    parser.add_argument("--limit", type=int, default=30)
    if query:
        parser.add_argument("--query", dest="q")
    if before:
        parser.add_argument("--before-id")


def _params(args, *fields):
    return {
        key: getattr(args, key)
        for key in fields
        if getattr(args, key, None) is not None
    }


def _page_params(args):
    return {
        "pagination": "cursor",
        **_params(args, "limit", "cursor", "q", "type", "before_id"),
    }


def _target(parser, *, allow_reply=True):
    parser.add_argument("conversation", type=int)
    parser.add_argument(
        "--key", help="Stable idempotency key; reuse it when retrying the same message"
    )
    parser.add_argument("--subgroup", dest="subgroup_id", type=int)
    if allow_reply:
        parser.add_argument("--reply-to", type=int)


def _send(args, client, payload):
    key = args.key or str(uuid.uuid4())
    if not key.strip() or len(key) > 64:
        raise ValueError("Message key must be 1–64 characters")
    body = {
        **payload,
        **_params(args, "reply_to", "subgroup_id"),
        "idempotency_key": key,
    }
    try:
        return client.request("POST", _conversation(args) + "messages/", json=body)
    except (Exception, KeyboardInterrupt):
        print(
            f"Message has no success receipt; retry the same payload with --key {key}",
            file=sys.stderr,
        )
        raise


def _text(args, client):
    if args.file is not None:
        if args.text is not None:
            raise ValueError("Use a message argument or --text-file")
        text = (
            sys.stdin.read()
            if args.file == "-"
            else Path(args.file).read_text(encoding="utf-8")
        )
    else:
        text = args.text
    if not text or not text.strip():
        raise ValueError("Provide a message or --text-file (- for stdin)")
    return _send(args, client, {"type": "text", "content": text})


def _attach(args, client):
    if args.file:
        media = chat_media.upload(client, args.file, args.kind, args.mime)
        media_id = media["media_id"]
        kind = media["descriptor"]["kind"]
        print(
            f"Uploaded media {media_id}; reuse with --media-id {media_id} --kind {kind}",
            file=sys.stderr,
        )
    else:
        media_id = args.media_id
        if args.mime:
            raise ValueError("--mime is only meaningful for a local file")
        kind = (
            args.kind or client.request("GET", f"/media/{segment(media_id)}/")["kind"]
        )
    if kind not in KINDS:
        raise ValueError("Unsupported chat media kind")
    filename = (
        args.caption
        if args.caption is not None
        else Path(args.file).name
        if args.file and kind == "file"
        else ""
    )
    return _send(
        args, client, {"type": kind, "content": filename, "media_id": media_id}
    )


class _Segment(argparse.Action):
    """Preserve ordering between text, mentions and multiple media flags."""

    def __call__(self, parser, namespace, values, option_string=None):
        kind = option_string.removeprefix("--")
        field = {
            "text": "text",
            "mention": "user_id",
            "image": "media_id",
            "video": "media_id",
        }[kind]
        segments = list(getattr(namespace, self.dest, None) or ())
        segments.append({"type": kind, field: values})
        setattr(namespace, self.dest, segments)


def _mixed(args, client):
    if not args.segments or all(s["type"] == "text" for s in args.segments):
        raise ValueError("A mixed message needs a mention, image or video")
    return _send(
        args, client, {"type": "mixed", "content": "", "segments": args.segments}
    )


def _share(args, client):
    payload = chat_share.resolve(client, args.kind, args.target)
    payload.update(_params(args, "title", "cover", "subtitle"))
    if args.extra:
        extra = json.loads(args.extra)
        if not isinstance(extra, dict):
            raise ValueError("--extra must be a JSON object")
        payload["extra"] = {**(payload.get("extra") or {}), **extra}
    return _send(
        args, client, {"type": "share", "content": "", "share_payload": payload}
    )


def _message(args, client):
    rows = client.request(
        "GET",
        _conversation(args) + "messages/",
        params={"before_seq": args.seq + 1, "limit": 1},
    )
    if not rows or rows[0]["seq"] != args.seq:
        raise ValueError(f"Conversation has no message at seq {args.seq}")
    return rows[0]


def _mark_read(args, client):
    if args.message is not None:
        if (
            args.through_seq is not None
            or args.exclude_message_ids
            or args.preserve_special
        ):
            raise ValueError("Conversation read filters cannot be used with --message")
        path = _conversation(args) + f"messages/{args.message}/read/"
        body = {"exact": args.exact}
    else:
        if args.exact:
            raise ValueError("--exact requires --message")
        path = _conversation(args) + "read/"
        body = _params(args, "through_seq", "exclude_message_ids", "preserve_special")
    return client.request("POST", path, json=body)


def register(subparsers):
    chat = subparsers.add_parser(
        "chat", help="Conversations, messages and notifications"
    ).add_subparsers(required=True)
    parser = chat.add_parser(
        "list", help="Page through your conversations and unread counts"
    )
    _page(parser, query=True)
    parser.add_argument("--type", choices=("all", "group", "private"), default="all")
    parser.set_defaults(
        run=lambda a, c: c.request(
            "GET", "/chat/conversations/", params=_page_params(a)
        )
    )
    parser = chat.add_parser(
        "subscriptions", help="Page through authorized group subscription IDs"
    )
    _page(parser)
    parser.set_defaults(
        run=lambda a, c: c.request(
            "GET", "/chat/subscriptions/", params=_page_params(a)
        )
    )
    parser = chat.add_parser("show", help="Inspect one conversation")
    parser.add_argument("conversation", type=int)
    parser.add_argument(
        "--metadata",
        choices=("1", "directory"),
        help="Compact metadata or directory summary",
    )
    parser.set_defaults(
        run=lambda a, c: c.request(
            "GET", _conversation(a), params=_params(a, "metadata")
        )
    )
    parser = chat.add_parser(
        "private", help="Open or find the private conversation with a user"
    )
    parser.add_argument("user_id")
    parser.set_defaults(
        run=lambda a, c: c.request(
            "POST", "/chat/conversations/private/", json={"user_id": a.user_id}
        )
    )
    parser = chat.add_parser(
        "history", help="Read a page of messages, with reply, share and media details"
    )
    parser.add_argument("conversation", type=int)
    parser.add_argument("--before-seq", type=int)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--subgroup", dest="subgroup_id", type=int)
    parser.set_defaults(
        run=lambda a, c: c.request(
            "GET",
            _conversation(a) + "messages/",
            params=_params(a, "limit", "before_seq", "subgroup_id"),
        )
    )
    parser = chat.add_parser(
        "message", help="Read one message by seq, e.g. the reply_to_seq of a quote"
    )
    parser.add_argument("conversation", type=int)
    parser.add_argument("seq", type=int)
    parser.set_defaults(run=_message)
    parser = chat.add_parser(
        "send", help="Send text or read a UTF-8 message from a file/stdin"
    )
    _target(parser)
    parser.add_argument("text", nargs="?")
    parser.add_argument("--text-file", dest="file")
    parser.set_defaults(run=_text)
    parser = chat.add_parser(
        "attach", help="Send a local file or previously uploaded media/emoji ID"
    )
    _target(parser)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path)
    source.add_argument("--media-id")
    parser.add_argument("--kind", choices=KINDS)
    parser.add_argument("--mime")
    parser.add_argument(
        "--caption",
        help="Message content; defaults to filename for a local file message",
    )
    parser.set_defaults(run=_attach)
    parser = chat.add_parser(
        "mixed", help="Compose ordered text, @mentions, and image/video media IDs"
    )
    _target(parser)
    for kind in ("text", "mention", "image", "video"):
        parser.add_argument(
            "--" + kind,
            dest="segments",
            action=_Segment,
            type=_nonempty,
            metavar="VALUE",
        )
    parser.set_defaults(run=_mixed)
    parser = chat.add_parser(
        "share", help="Send a user, group, live, voice, post or game card"
    )
    _target(parser, allow_reply=False)
    parser.add_argument(
        "kind", choices=("group", "voice", "live", "post", "boardgame", "user")
    )
    parser.add_argument("target")
    parser.add_argument(
        "title",
        nargs="?",
        type=_nonempty,
        help="Optional title override; default from shared resource",
    )
    parser.add_argument("--cover", help="Site-relative image path")
    parser.add_argument("--subtitle")
    parser.add_argument("--extra", help="JSON object, e.g. group_id")
    parser.set_defaults(run=_share)
    parser = chat.add_parser("poke", help="Send a poke to a conversation member")
    _target(parser, allow_reply=False)
    parser.add_argument("user_id")
    parser.set_defaults(
        run=lambda a, c: _send(a, c, {"type": "poke", "content": a.user_id})
    )
    parser = chat.add_parser("recall", help="Recall one of your recent messages")
    parser.add_argument("conversation", type=int)
    parser.add_argument("message", type=int)
    parser.set_defaults(
        run=lambda a, c: c.request(
            "POST", _conversation(a) + f"messages/{a.message}/recall/"
        )
    )
    parser = chat.add_parser(
        "read", help="Mark an entire conversation or a single message read"
    )
    parser.add_argument("conversation", type=int)
    parser.add_argument("--message", type=int)
    parser.add_argument("--exact", action="store_true")
    parser.add_argument("--through-seq", type=int)
    parser.add_argument(
        "--exclude-message", action="append", dest="exclude_message_ids"
    )
    parser.add_argument("--preserve-special", action="store_true", default=None)
    parser.set_defaults(run=_mark_read)
    for action, field in (("pin", "pinned"), ("typing", "is_typing")):
        parser = chat.add_parser(action, help=f"Switch {action} on or off")
        parser.add_argument("conversation", type=int)
        parser.add_argument("state", type=_on_off, metavar="{on,off}")
        parser.set_defaults(
            run=lambda a, c, endpoint=action, key=field: c.request(
                "POST", _conversation(a) + endpoint + "/", json={key: a.state}
            )
        )
    parser = chat.add_parser("hide", help="Hide a conversation in your own inbox")
    parser.add_argument("conversation", type=int)
    parser.set_defaults(run=lambda a, c: c.request("POST", _conversation(a) + "hide/"))
    chat_draft.register(chat, _Segment)
    register_watch(chat)
    presence = subparsers.add_parser(
        "presence", help="Presence and profile change events"
    ).add_subparsers(required=True)
    register_watch(presence, presence=True)
    chat_media.register(subparsers)
    _register_emoji(subparsers)


def _pack(args):
    return "/emoji/groups/" + segment(args.group) + "/pack/"


def _register_emoji(subparsers):
    emoji = subparsers.add_parser(
        "emoji", help="Find and manage chat emoji"
    ).add_subparsers(required=True)
    parser = emoji.add_parser("packs", help="List available emoji packs")
    _page(parser, before=True)
    parser.set_defaults(
        run=lambda a, c: c.request("GET", "/emoji/packs/", params=_page_params(a))
    )
    parser = emoji.add_parser("items", help="List items in one pack")
    parser.add_argument("pack")
    _page(parser, before=True)
    parser.set_defaults(
        run=lambda a, c: c.request(
            "GET", f"/emoji/packs/{segment(a.pack)}/items/", params=_page_params(a)
        )
    )
    parser = emoji.add_parser("search", help="Search emoji by keyword")
    parser.add_argument("keyword")
    _page(parser, before=True)
    parser.set_defaults(
        run=lambda a, c: c.request(
            "POST",
            "/emoji/search/",
            params=_page_params(a),
            json={"keyword": a.keyword},
        )
    )
    parser = emoji.add_parser(
        "group", help="Inspect a group's pack and your permissions"
    )
    parser.add_argument("group")
    parser.set_defaults(
        run=lambda a, c: c.request("GET", _pack(a), params={"summary": 1})
    )
    parser = emoji.add_parser("group-items", help="List one group's emoji")
    parser.add_argument("group")
    _page(parser, before=True)
    parser.set_defaults(
        run=lambda a, c: c.request("GET", _pack(a) + "items/", params=_page_params(a))
    )
    parser = emoji.add_parser(
        "group-policy", help="Set permission for ordinary members to upload emoji"
    )
    parser.add_argument("group")
    parser.add_argument("state", type=_on_off, metavar="{on,off}")
    parser.set_defaults(
        run=lambda a, c: c.request(
            "PATCH",
            _pack(a),
            params={"summary": 1},
            json={"allow_member_upload": a.state},
        )
    )
    parser = emoji.add_parser(
        "group-add", help="Add uploaded emoji media to a group pack"
    )
    parser.add_argument("group")
    parser.add_argument("media_id", help="ID from media upload --kind emoji")
    parser.add_argument("--tag", default="")
    parser.set_defaults(
        run=lambda a, c: c.request(
            "POST", _pack(a) + "items/", json={"media_id": a.media_id, "tag": a.tag}
        )
    )
    parser = emoji.add_parser("group-delete", help="Remove one emoji from a group pack")
    parser.add_argument("group")
    parser.add_argument("item_id")
    parser.set_defaults(
        run=lambda a, c: c.request(
            "DELETE", _pack(a) + "items/" + segment(a.item_id) + "/"
        )
    )
