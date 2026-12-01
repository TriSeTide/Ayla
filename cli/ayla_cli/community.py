"""Translate the community pages into authenticated, paged REST operations."""

import argparse
from pathlib import Path
from string import Formatter
from urllib.parse import quote

VISIBILITIES = ("public", "friends", "group")
SEARCH_TYPES = ("user", "group", "post", "live", "game", "voice")
FAVORITES = ("post", "message", "live", "voice", "game")
DECISIONS = ("accept", "reject")
GROUP = "/chat/conversations/{group_id}/"
SUBGROUP = GROUP + "subgroups/{subgroup_id}/"
GAMES = "/boardgame/rooms/"


def _positive(raw):
    value = int(raw)
    if value < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return value


def _segment(raw):
    if not raw or raw in (".", "..") or any(c in raw for c in "/\\?#%"):
        raise argparse.ArgumentTypeError("expected a single resource ID")
    return raw


def _body_file(raw):
    try:
        return Path(raw).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _avatar(media_id):
    return "/api/v1/media/" + quote(_segment(media_id), safe="") + "/content"


class Endpoint:
    """Bind only explicitly declared CLI fields to one web request."""

    def __init__(self, parser, method, path, fixed=None):
        self.parser = parser
        self.method = method
        self.path = path
        self.fixed = fixed or {}
        self.fields = set()
        self.prepare = None
        self.ids = [key for _, key, _, _ in Formatter().parse(path) if key]
        for key in self.ids:
            parser.add_argument(key, type=_segment if key == "user_id" else _positive)
        parser.set_defaults(run=self.run)

    def field(self, *names, target=None, group=None, **options):
        field = (group or self.parser).add_argument(*names, **options)
        self.fields.add((field.dest, target or field.dest))

    def run(self, args, client):
        path = self.path.format(
            **{key: quote(str(getattr(args, key)), safe="") for key in self.ids}
        )
        values = self.fixed.copy()
        for name, target in self.fields:
            value = getattr(args, name, None)
            if value is not None:
                values[target] = value
        if self.prepare:
            self.prepare(values)
        if self.method == "PATCH" and not values:
            self.parser.error("provide at least one field to edit")
        if self.method == "GET":
            return client.request("GET", path, params=values or None)
        return client.request(self.method, path, json=values or None)


def _commands(parent, name, description):
    return parent.add_parser(name, help=description).add_subparsers(
        metavar="COMMAND",
        required=True,
    )


def _route(parent, command, description, method, path, *, fixed=None):
    parser = parent.add_parser(command, help=description, description=description)
    return Endpoint(parser, method, path, fixed)


def _page(route, *, social=False, query=False):
    if social:
        route.fixed["pagination"] = "cursor"
    route.field(
        "--limit",
        type=_positive,
        default=30 if social else 20,
        help="number of items per page",
    )
    route.field("--cursor", help="next_cursor returned with the same filters")
    if query:
        route.field("--query", target="q", help="filter by name")


def _avatar_options(route):
    group = route.parser.add_mutually_exclusive_group()
    route.field(
        "--avatar-id",
        target="avatar",
        type=_avatar,
        group=group,
        help="image media_id from media upload",
    )
    route.field(
        "--clear-avatar", target="avatar", action="store_const", const="", group=group
    )


def _body_options(route, *, required=False):
    group = route.parser.add_mutually_exclusive_group(required=required)
    route.field("--body", group=group, help="message text")
    route.field(
        "--body-file",
        type=_body_file,
        target="body",
        group=group,
        help="read UTF-8 text from a file",
    )


def _create_audience(values):
    """The Web's group composer always includes its source group in the audience."""
    groups = list(values.get("allowed_group_ids", []))
    group = values.get("group")
    if group and group not in groups:
        groups.append(group)
    if groups:
        values["allowed_group_ids"] = groups
        values.setdefault("visibility", "group")


def _write_visibility(route, *, edit=False):
    route.field("--visibility", choices=VISIBILITIES)
    if not edit:
        route.field("--group", help="owning group ID (included in the group whitelist)")
        route.prepare = _create_audience
    route.field(
        "--allowed-groups",
        nargs="*",
        metavar="GROUP_ID",
        target="allowed_group_ids",
        help="group whitelist; creation with only a whitelist defaults to group visibility",
    )


def _content_filters(route):
    route.field("--owner", help="content published by this user ID")
    route.field("--visibility", choices=VISIBILITIES)
    route.field(
        "--friends", action="store_const", const="1", help="published by a friend"
    )


def _social(parent):
    p = _commands(parent, "profile", "Your profile, other users and unread counters")
    _route(p, "me", "Show your account and profile", "GET", "/me/")
    _route(p, "show", "Look up one user by ID", "GET", "/users/{user_id}/")
    _route(p, "badges", "Unread messages and pending requests", "GET", "/me/badges/")
    r = _route(p, "find", "Search user profiles", "GET", "/users/search/")
    r.field("q", metavar="QUERY")
    _page(r, social=True)
    r = _route(
        p, "edit", "Update selected profile or privacy fields", "PATCH", "/me/profile/"
    )
    r.field("--nickname")
    r.field("--signature")
    r.field("--status", choices=("auto", "away", "dnd", "invisible"))
    r.field(
        "--show-content",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="allow others to browse your published content",
    )
    _avatar_options(r)

    p = _commands(parent, "friend", "Contacts and friend requests")
    r = _route(p, "list", "List your contacts", "GET", "/friends/")
    _page(r, social=True, query=True)
    r = _route(p, "requests", "List friend requests", "GET", "/friends/requests/")
    _page(r, social=True)
    r.field("--direction", choices=("all", "received", "sent"))
    r.field("--status", choices=("all", "pending", "accepted", "rejected"))
    r = _route(p, "request", "Send a friend request", "POST", "/friends/requests/")
    r.field("to_user_id")
    r.field("--message")
    r = _route(
        p,
        "respond",
        "Decide a friend request",
        "POST",
        "/friends/requests/{request_id}/action/",
    )
    r.field("action", choices=DECISIONS)
    _route(p, "remove", "Remove a friend", "DELETE", "/friends/{user_id}/")


def _groups(parent):
    p = _commands(
        parent, "group", "Group directory, membership, administration and invitations"
    )
    r = _route(
        p,
        "list",
        "List joined groups",
        "GET",
        "/chat/conversations/",
        fixed={"type": "group"},
    )
    _page(r, social=True, query=True)
    r = _route(p, "create", "Create a group", "POST", "/chat/conversations/group/")
    r.field("title")
    r.field("--members", target="member_ids", nargs="+", metavar="USER_ID")
    _route(
        p,
        "show",
        "Group metadata and your membership",
        "GET",
        GROUP,
        fixed={"metadata": "1"},
    )
    _route(
        p,
        "summary",
        "Public group summary before joining",
        "GET",
        GROUP + "public-summary/",
    )
    r = _route(p, "edit", "Edit group settings", "PATCH", GROUP)
    r.field("--title")
    r.field("--announcement")
    r.field("--join-policy", choices=("public", "application"))
    _avatar_options(r)
    r = _route(p, "members", "List or find group members", "GET", GROUP + "members/")
    _page(r, social=True, query=True)
    r.field("--exclude-self", action="store_const", const="1")
    r = _route(p, "add", "Add group members as a manager", "POST", GROUP + "members/")
    r.field("user_ids", metavar="USER_ID", nargs="+")
    _route(p, "remove", "Remove a member", "DELETE", GROUP + "members/{user_id}/")
    r = _route(
        p, "role", "Change a member's role", "PATCH", GROUP + "members/{user_id}/role/"
    )
    r.field("role", choices=("member", "admin"))
    for name, muted in (("mute", True), ("unmute", False)):
        _route(
            p,
            name,
            f"{name.title()} a member",
            "POST",
            GROUP + "members/{user_id}/mute/",
            fixed={"muted": muted},
        )
    r = _route(p, "transfer", "Transfer ownership", "POST", GROUP + "transfer-owner/")
    r.field("user_id")
    _route(p, "leave", "Leave the group", "POST", GROUP + "leave/")
    _route(p, "dissolve", "Dissolve the group as owner", "DELETE", GROUP + "dissolve/")
    r = _route(
        p,
        "join",
        "Join a public group or apply to join",
        "POST",
        GROUP + "join-requests/",
    )
    r.field("--message")
    r = _route(
        p, "requests", "List a group's join requests", "GET", GROUP + "join-requests/"
    )
    _page(r, social=True)
    r = _route(
        p,
        "managed-requests",
        "List join requests you manage",
        "GET",
        "/chat/me/join-requests/",
    )
    _page(r, social=True)
    r = _route(
        p,
        "decide",
        "Decide an application",
        "POST",
        "/chat/join-requests/{request_id}/action/",
    )
    r.field("action", choices=DECISIONS)
    r = _route(p, "invite", "Invite a user to your group", "POST", GROUP + "invites/")
    r.field("invitee_id")
    r = _route(p, "invites", "Your incoming invitations", "GET", "/chat/me/invites/")
    _page(r, social=True)
    r = _route(
        p,
        "respond",
        "Decide an invitation",
        "POST",
        "/chat/invites/{invite_id}/action/",
    )
    r.field("action", choices=DECISIONS)
    r = _route(
        p,
        "leave-notices",
        "List unread member departure notices",
        "GET",
        "/chat/leave-notices/",
    )
    _page(r, social=True)
    _route(
        p,
        "read-notice",
        "Acknowledge one departure notice",
        "POST",
        "/chat/leave-notices/{notice_id}/read/",
    )
    r = _route(
        p,
        "activity",
        "Group live, voice and game status",
        "POST",
        "/chat/group-presence/",
    )
    r.field("conversation_ids", nargs="+", metavar="GROUP_ID")
    r = _route(
        p,
        "highlights",
        "Recent content highlights for each group",
        "GET",
        "/chat/conversations/highlights/",
    )
    r.field("ids", metavar="ID[,ID...]", help="comma-separated group IDs")


def _subgroups(parent):
    p = _commands(parent, "subgroup", "Text channels within a group")
    r = _route(p, "list", "List group channels", "GET", GROUP + "subgroups/")
    _page(r, social=True)
    _route(p, "show", "Read channel details", "GET", SUBGROUP)
    r = _route(p, "create", "Create a channel", "POST", GROUP + "subgroups/")
    r.field("name")
    r = _route(p, "edit", "Rename or mute/unmute a channel", "PATCH", SUBGROUP)
    r.field("--name")
    r.field("--muted", action=argparse.BooleanOptionalAction, default=None)
    _route(p, "delete", "Delete a non-default channel", "DELETE", SUBGROUP)
    _route(p, "read", "Mark channel messages as read", "POST", SUBGROUP + "read/")


def _posts(parent):
    p = _commands(parent, "post", "Feeds, posts, comments and reading receipts")
    r = _route(
        p, "list", "Read a feed, your posts, a group or a profile", "GET", "/posts/"
    )
    _page(r)
    _content_filters(r)
    r.field("--scope", help="feed, mine or group:ID")
    _route(
        p, "show", "Read one post and its pictures/videos", "GET", "/posts/{post_id}/"
    )
    r = _route(
        p, "viewed", "Register viewed posts (idempotent)", "POST", "/posts/views/"
    )
    r.field("post_ids", nargs="+", metavar="POST_ID")
    for name, method, path in (
        ("create", "POST", "/posts/"),
        ("edit", "PATCH", "/posts/{post_id}/"),
    ):
        r = _route(p, name, name.title() + " a post", method, path)
        r.field("--title", required=name == "create")
        _body_options(r, required=name == "create")
        r.field(
            "--media",
            target="images",
            nargs="*",
            metavar="MEDIA_ID",
            help="ordered media IDs; edit replaces the complete list (empty clears it)",
        )
        _write_visibility(r, edit=name == "edit")
    _route(p, "delete", "Delete your post", "DELETE", "/posts/{post_id}/")
    r = _route(
        p, "comments", "Read a page of comments", "GET", "/posts/{post_id}/comments/"
    )
    _page(r)
    r = _route(
        p,
        "comment",
        "Comment or reply with text and/or media",
        "POST",
        "/posts/{post_id}/comments/",
    )
    _body_options(r)
    r.field("--media", target="images", nargs="+", metavar="MEDIA_ID")
    r.field("--reply-to", type=_positive, metavar="COMMENT_ID")
    _route(
        p,
        "delete-comment",
        "Delete your comment",
        "DELETE",
        "/posts/comments/{comment_id}/",
    )


def _games(parent):
    p = _commands(parent, "game", "Board game lobby, room membership and ownership")
    r = _route(p, "list", "Browse game rooms", "GET", GAMES)
    _page(r)
    _content_filters(r)
    r.field("--mine", action="store_const", const="1")
    r.field("--group", target="group_id")
    r.field("--status", choices=("waiting", "playing", "ended"))
    r = _route(p, "create", "Create a room", "POST", GAMES)
    r.field("name")
    r.field("--game-type")
    _write_visibility(r)
    _route(p, "show", "Room detail and preview of members", "GET", GAMES + "{room_id}/")
    r = _route(
        p,
        "members",
        "Page through room members",
        "GET",
        GAMES + "{room_id}/members/",
        fixed={"pagination": "cursor"},
    )
    _page(r)
    r.field("--before-id")
    _route(p, "join", "Enter a game room", "POST", GAMES + "{room_id}:join/")
    _route(p, "leave", "Leave a game room", "POST", GAMES + "{room_id}:leave/")
    r = _route(
        p,
        "member",
        "Kick a member or transfer ownership",
        "POST",
        GAMES + "{room_id}/members/{user_id}/action/",
    )
    r.field("action", choices=("kick", "transfer"))
    _route(p, "delete", "Delete your game room", "DELETE", GAMES + "{room_id}/")


def _discovery(parent):
    p = _commands(parent, "favorite", "Collect messages, posts and rooms")
    r = _route(p, "list", "Read a page of saved items", "GET", "/favorites/")
    _page(r)
    r.field("--type", choices=FAVORITES)
    r = _route(p, "add", "Save an item", "POST", "/favorites/")
    r.field("target_type", choices=FAVORITES)
    r.field("target_id")
    _route(
        p,
        "remove",
        "Remove a saved item by favorite ID",
        "DELETE",
        "/favorites/{favorite_id}/",
    )
    r = _route(
        p,
        "status",
        "Find favorite record IDs for a batch of targets",
        "POST",
        "/favorites/status/",
    )
    r.field("target_type", choices=FAVORITES)
    r.field("target_ids", nargs="+", metavar="TARGET_ID")

    parser = parent.add_parser(
        "search", help="Search six directories with per-type cursors"
    )
    parser.add_argument("query")
    parser.add_argument(
        "--type",
        action="append",
        choices=SEARCH_TYPES,
        help="limit search to a type; repeat to include several",
    )
    parser.add_argument("--limit", type=_positive, default=10)
    parser.add_argument("--cursor", help="continue exactly one type")

    def search(args, client):
        params = {"q": args.query, "pagination": "cursor", "limit": args.limit}
        if args.type:
            params["types"] = ",".join(args.type)
        if args.cursor:
            if len(args.type or []) != 1:
                parser.error("--cursor requires exactly one --type")
            params["cursor"] = args.cursor
        return client.request("GET", "/search/", params=params)

    parser.set_defaults(run=search)


def register(subparsers):
    """Register the commands for Web community pages on the top-level CLI."""
    _social(subparsers)
    _groups(subparsers)
    _subgroups(subparsers)
    _posts(subparsers)
    _games(subparsers)
    _discovery(subparsers)
