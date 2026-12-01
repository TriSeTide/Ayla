"""Private per-account drafts, with one short-lived exclusive owner per composer."""

import fcntl
import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def _locked_path(client, conversation, subgroup):
    owner = client.request("GET", "/me/")["id"]
    identity = json.dumps(
        [client.base_url, str(owner), conversation, subgroup]
    ).encode()
    root = client.session.directory / "drafts"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = root / (hashlib.sha256(identity).hexdigest() + ".json")
    with os.fdopen(
        os.open(
            path.with_suffix(".lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600
        ),
        "r+",
    ) as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError(
                "This draft is open in another command; retry when it finishes"
            ) from None
        yield path


def _write(path, draft):
    with tempfile.NamedTemporaryFile(
        mode="w", dir=path.parent, encoding="utf-8", delete=False
    ) as tmp:
        name = Path(tmp.name)
        try:
            json.dump(draft, tmp, ensure_ascii=False)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            name.replace(path)
        finally:
            name.unlink(missing_ok=True)


def _edit(path, previous):
    mixed = previous.get("type") == "mixed"
    text = (
        json.dumps(previous["segments"], ensure_ascii=False, indent=2)
        if mixed
        else previous.get("content", "")
    )
    if not sys.stdin.isatty() and not (
        os.environ.get("VISUAL") or os.environ.get("EDITOR")
    ):
        raise ValueError("Set EDITOR or supply --text, --text-file or message segments")
    editor = shlex.split(os.environ.get("VISUAL") or os.environ.get("EDITOR") or "vi")
    if not editor:
        raise ValueError("Set EDITOR to an editor executable")
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        working = Path(directory, "segments.json" if mixed else "message.txt")
        working.write_text(text, encoding="utf-8")
        if subprocess.run([*editor, str(working)], check=False).returncode:
            raise ValueError("Editor exited unsuccessfully; saved draft preserved")
        value = working.read_text(encoding="utf-8")
        return _mixed(json.loads(value)) if mixed else _text(value)


def _text(value):
    if not value.strip():
        raise ValueError(
            "Draft is empty; use draft discard to remove the saved version"
        )
    return {"type": "text", "content": value}


def _mixed(segments):
    if not isinstance(segments, list) or not segments:
        raise ValueError("Provide a non-empty array of message segments")
    fields = {
        "text": "text",
        "mention": "user_id",
        "image": "media_id",
        "video": "media_id",
    }
    normalized = []
    for item in segments:
        kind = item.get("type") if isinstance(item, dict) else None
        if not isinstance(kind, str) or kind not in fields:
            raise ValueError("Unknown draft segment type")
        value = item.get(fields[kind])
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Draft {kind} segment needs {fields[kind]}")
        normalized.append({"type": kind, fields[kind]: value})
    if all(v["type"] == "text" for v in normalized):
        return _text("".join(v["text"] for v in normalized))
    return {"type": "mixed", "content": "", "segments": normalized}


def _save(args, path, previous):
    if args.text_file is not None and args.segments:
        raise ValueError("Use ordered segments or --text-file separately")
    old = previous.get("payload", {})
    if args.text_file is not None:
        text = (
            sys.stdin.read()
            if args.text_file == "-"
            else Path(args.text_file).read_text(encoding="utf-8")
        )
        payload = _text(text)
    elif args.segments:
        payload = _mixed(args.segments)
    else:
        payload = _edit(path, old)
    reply_to = args.reply_to if args.reply_to is not None else old.get("reply_to")
    if reply_to is not None and not args.no_reply:
        payload["reply_to"] = reply_to
    if args.subgroup_id is not None:
        payload["subgroup_id"] = args.subgroup_id
    if payload == old:
        return previous
    draft = {"key": str(uuid.uuid4()), "payload": payload}
    _write(path, draft)
    return draft


def manage(args, client):
    with _locked_path(client, args.conversation, args.subgroup_id) as path:
        previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if args.operation == "save":
            return _save(args, path, previous)
        if not previous:
            raise ValueError(
                "There is no saved draft for this account and conversation"
            )
        if args.operation == "show":
            return previous
        if args.operation == "discard":
            path.unlink()
            return {"discarded": True}
        # The stable key survives process death, ambiguous delivery or a lost receipt.
        receipt = client.request(
            "POST",
            f"/chat/conversations/{args.conversation}/messages/",
            json={**previous["payload"], "idempotency_key": previous["key"]},
        )
        if not isinstance(receipt, dict) or not receipt.get("id"):
            raise ValueError("No message receipt; draft retained for retry")
        path.unlink()
        return receipt


def register(chat, segment_action):
    drafts = chat.add_parser(
        "draft", help="Manage a draft for your account and conversation"
    ).add_subparsers(required=True)
    compose = chat.add_parser(
        "compose", help="Open your conversation draft in $EDITOR, or save from a file"
    )
    save = drafts.add_parser("save", help="Create or edit the conversation draft")
    for parser in (save, compose):
        parser.add_argument(
            "--text-file", help="Read UTF-8 text from file or - for stdin"
        )
        replies = parser.add_mutually_exclusive_group()
        replies.add_argument("--reply-to", type=int)
        replies.add_argument(
            "--no-reply", action="store_true", help="Remove an earlier reply reference"
        )
        for kind in ("text", "mention", "image", "video"):
            parser.add_argument(
                "--" + kind, dest="segments", action=segment_action, metavar="VALUE"
            )
    for operation, parser in [
        ("save", compose),
        ("save", save),
        ("show", drafts.add_parser("show", help="Read the currently saved draft")),
        (
            "send",
            drafts.add_parser(
                "send", help="Send the saved draft with a stable idempotency key"
            ),
        ),
        ("discard", drafts.add_parser("discard", help="Discard this one saved draft")),
    ]:
        parser.add_argument("conversation", type=int)
        parser.add_argument("--subgroup", dest="subgroup_id", type=int)
        parser.set_defaults(run=manage, operation=operation)
