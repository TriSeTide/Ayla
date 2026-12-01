"""Build a share preview from the same authorized objects as Ayla Web."""

from .chat_media import segment


def resolve(client, kind, target):
    target = segment(target)
    urls = {
        "group": f"/chat/conversations/{target}/public-summary/",
        "voice": f"/voice/channels/{target}/",
        "live": f"/live/channels/{target}/",
        "post": f"/posts/{target}/",
        "boardgame": f"/boardgame/rooms/{target}/",
        "user": f"/users/{target}/",
    }
    obj = client.request("GET", urls[kind])
    title = obj.get("title") or obj.get("name") or ""
    cover = None
    subtitle = None
    extra = {}
    group = obj.get("group")
    if group and kind in ("voice", "live", "post", "boardgame"):
        extra["group_id"] = str(group)
    if kind in ("group", "voice"):
        count = obj.get("member_count")
        if isinstance(count, int) and count > 0:
            subtitle = f"{count} 人"
            if kind == "group":
                extra["member_count"] = count
    if kind == "group":
        cover = obj.get("avatar")
        if obj.get("join_policy"):
            extra["join_policy"] = obj["join_policy"]
    elif kind == "voice":
        title = title or obj.get("room_name") or ""
    elif kind == "live":
        cover = obj.get("cover")
        subtitle = obj.get("owner_nickname")
    elif kind == "post":
        images = obj.get("images") or []
        if images:
            cover = (images[0].get("media") or {}).get("thumbnail")
        body = " ".join((obj.get("body") or "").split())
        subtitle = (body[:24] + "…" if len(body) > 24 else body) or None
    elif kind == "boardgame" and obj.get("game_type"):
        subtitle = obj["game_type"]
        extra["game_type"] = subtitle
    elif kind == "user":
        title = (obj.get("nickname") or "").strip() or obj.get("username") or "用户"
        cover = obj.get("avatar")
    if (
        not isinstance(cover, str)
        or not cover.startswith("/")
        or cover.startswith("//")
        or len(cover) == 1
    ):
        cover = None
    return {
        "share_type": kind,
        "target_id": str(obj["id"]),
        "title": title.strip(),
        "cover": cover,
        "subtitle": subtitle,
        "extra": extra if extra or kind == "group" else None,
    }
