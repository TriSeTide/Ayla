"""Profile pages: my profile and another user's profile.""";
from __future__ import annotations

from typing import Any

from .. import config
from ..models import Page
from ..render.text import compose_page_text
from .common import as_int, as_text, make_page, page_location, page_status, text_block, truncate_display
from .posts import clean_line, display_name, format_date, format_when

NAV = "Ayla   主页   语音   直播   帖子   桌游       搜索   [我]"

STATUS_LABELS = {"auto": "自动", "away": "离开", "dnd": "勿扰", "invisible": "隐身"}
RELATION_LABELS = {
    "self": "你自己",
    "friend": "好友",
    "pending_sent": "申请已发送",
    "pending_received": "对方申请我",
    "none": "还不是好友",
}
_LIVE_STATUS = {"live": "直播中", "idle": "空闲", "ended": "已结束"}
_GAME_STATUS = {"waiting": "等待中", "playing": "对局中", "ended": "已结束"}


def _presence(user: dict[str, Any]) -> str:
    text = as_text(user.get("display_status")).strip()
    if text:
        return text
    return "在线" if user.get("online") else "离线"


def _status_label(user: dict[str, Any]) -> str:
    return STATUS_LABELS.get(as_text(user.get("status")) or "auto", "自动")


def _relation(relationship: Any, user: dict[str, Any]) -> str:
    if isinstance(relationship, dict):
        value = as_text(relationship.get("relation") or relationship.get("status"))
        if value:
            return value
    elif relationship:
        return as_text(relationship)
    return as_text(user.get("relation")) or "none"


def _normalize_content(content: Any) -> tuple[list[dict[str, Any]], dict[str, Any] | None, dict[str, Any] | None]:
    if isinstance(content, list):
        return [dict(item or {}) for item in content], None, None
    if isinstance(content, dict):
        posts = [dict(item or {}) for item in (content.get("posts") or [])]
        live = content.get("live") if isinstance(content.get("live"), dict) else None
        voice = content.get("voice") if isinstance(content.get("voice"), dict) else None
        return posts, live, voice
    return [], None, None


def _post_content_row(index: int, post: dict[str, Any], width: int) -> list[dict[str, Any]]:
    title = as_text(post.get("title")).strip()
    fallback = truncate_display(clean_line(post.get("body")), max(10, width - 12))
    lines = [text_block(f"{index:>2}. {title or fallback}")]
    body = clean_line(post.get("body"))
    if title and body:
        lines.append(text_block(truncate_display(body, max(10, width - 8)), indent="    "))
    when = format_when(post.get("created_at"))
    if when != "--":
        lines.append(text_block(when, indent="    "))
    return lines


def _content_blocks(posts: list[dict[str, Any]], live: dict[str, Any] | None, voice: dict[str, Any] | None, width: int, more_hint: str) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    if live:
        title = as_text(live.get("title")).strip() or "未命名直播间"
        owner = as_text(live.get("owner_nickname")).strip()
        line = f"正在直播 · {title}"
        if owner:
            line += f" · {owner}"
        line += " · LIVE"
        blocks.append(text_block(line))
    if voice:
        name = as_text(voice.get("name")).strip() or "未命名语音房"
        line = f"正在语音 · {name}"
        if voice.get("member_count") is not None:
            line += f" · {as_int(voice.get('member_count'))} 人在麦"
        blocks.append(text_block(line))
    if live or voice:
        blocks.append(text_block(""))

    blocks.append(text_block(f"帖子（{len(posts)}）"))
    if posts:
        for index, post in enumerate(posts, start=1):
            blocks.extend(_post_content_row(index, post, width))
        blocks.append(text_block(more_hint, indent="  "))
    else:
        blocks.append(text_block("还没有发帖", indent="  "))

    blocks.append(text_block(""))
    blocks.append(text_block("正在玩的桌游"))
    blocks.append(text_block("桌游玩法即将上线（占位）", indent="  "))
    return blocks


def build_profile(
    user: dict[str, Any],
    content: Any,
    badges: dict[str, Any],
    width: int = 100,
    *,
    loading: bool = False,
    error: str | None = None,
    rev: int = 0,
) -> Page:
    """My profile: identity, status, privacy and my content sections."""
    width = max(20, int(width or config.DEFAULT_WIDTH))
    user = dict(user or {})
    posts, live, voice = _normalize_content(content)
    status = page_status(badges)

    name = display_name(user, "我")
    username = as_text(user.get("username"))
    header = [f"我 · {name}" + (f" · @{username}" if username else ""), f"{_presence(user)} · 状态：{_status_label(user)}"]

    email = as_text(user.get("email")).strip()
    avatar_url = as_text(user.get("avatar")).strip()
    show_content = bool(user.get("show_content"))

    blocks: list[dict[str, Any]] = [
        text_block("个性签名: " + (clean_line(user.get("signature")) or "未填写")),
        text_block("加入于: " + format_date(user.get("date_joined"))),
        text_block("头像: " + ("已设置" if avatar_url else "未设置")),
        text_block(""),
        text_block("向他人展示内容: " + ("开启" if show_content else "关闭")),
        text_block("隐私: 邮箱 " + (email or "未绑定") + " · 更换需邮箱验证"),
        text_block(""),
    ]
    blocks.extend(_content_blocks(posts, live, voice, width, "更多帖子：p mine"))

    actions = [
        "me edit",
        "me status",
        "me show-content",
        "me privacy",
        "p mine",
        "fav",
        "b 返回",
        "? 帮助",
    ]
    footer: list[str] = []
    data = {
        "user": user,
        "content": {"posts": posts, "live": live, "voice": voice},
        "show_content": show_content,
        "nav": NAV,
        "header": header,
        "footer": footer,
        "location": page_location("我"),
        "_width": width,
    }
    page = make_page(
        route="/profile",
        title="我",
        status=status,
        actions=actions,
        data=data,
        blocks=blocks,
        rev=rev,
        loading=loading,
        error=error,
    )
    page.text = compose_page_text(page, width=width)
    return page


def build_profile_editor(
    user: dict[str, Any],
    badges: dict[str, Any] | None = None,
    width: int = 100,
    *,
    error: str | None = None,
    rev: int = 0,
) -> Page:
    """My-profile edit form with clear, supported submit syntax."""
    width = max(20, int(width or config.DEFAULT_WIDTH))
    user = dict(user or {})
    status = page_status(badges or {})

    nickname = as_text(user.get("nickname"))
    username = as_text(user.get("username"))
    signature = clean_line(user.get("signature"))

    blocks: list[dict[str, Any]] = [
        text_block("昵称: " + (nickname or "（未设置）")),
        text_block("用户名: @" + (username or "-")),
        text_block("个性签名: " + (signature or "（未设置）")),
        text_block("在线状态: " + _status_label(user)),
        text_block("向他人展示内容: " + ("开启" if user.get("show_content") else "关闭")),
        text_block(""),
        text_block("字段：昵称 / 个性签名。", indent="  "),
        text_block("提交：me edit --nickname <昵称> --bio <签名>", indent="  "),
        text_block("状态：me status <自动|离开|勿扰|隐身>", indent="  "),
    ]

    actions = ["me edit", "me status", "b 返回", "? 帮助"]
    data = {
        "view": "profile_edit",
        "user": user,
        "fields": {
            "nickname": nickname,
            "username": username,
            "signature": signature,
            "status": as_text(user.get("status")) or "auto",
            "show_content": bool(user.get("show_content")),
        },
        "nav": NAV,
        "header": ["编辑资料"],
        "footer": ["提交成功后返回我的主页"],
        "location": page_location("我", "编辑资料"),
        "_width": width,
    }
    page = make_page(
        route="/profile/edit",
        title="编辑资料",
        status=status,
        actions=actions,
        data=data,
        blocks=blocks,
        rev=rev,
        error=error,
    )
    page.text = compose_page_text(page, width=width)
    return page


def build_profile_status(
    user: dict[str, Any],
    badges: dict[str, Any] | None = None,
    width: int = 100,
    *,
    error: str | None = None,
    rev: int = 0,
) -> Page:
    """My online-status form: Chinese labels plus supported submit syntax."""
    width = max(20, int(width or config.DEFAULT_WIDTH))
    user = dict(user or {})
    status = page_status(badges or {})
    current = _status_label(user)

    blocks: list[dict[str, Any]] = [
        text_block("当前状态: " + current),
        text_block("可选: 自动 / 离开 / 勿扰 / 隐身"),
        text_block(""),
        text_block("提交：me status <自动|离开|勿扰|隐身>", indent="  "),
    ]
    data = {
        "view": "profile_status",
        "user": user,
        "status": as_text(user.get("status")) or "auto",
        "status_label": current,
        "nav": NAV,
        "header": ["我的状态"],
        "footer": ["提交成功后返回我的主页"],
        "location": page_location("我", "我的状态"),
        "_width": width,
    }
    page = make_page(
        route="/profile/status",
        title="我的状态",
        status=status,
        actions=["me status", "b 返回", "? 帮助"],
        data=data,
        blocks=blocks,
        rev=rev,
        error=error,
    )
    page.text = compose_page_text(page, width=width)
    return page


def build_user_profile(
    user: dict[str, Any],
    relationship: Any,
    posts: list[dict[str, Any]],
    badges: dict[str, Any],
    width: int = 100,
    *,
    show_content: bool | None = None,
    loading: bool = False,
    error: str | None = None,
    rev: int = 0,
) -> Page:
    """Another user's profile with relationship actions and show_content guard."""
    width = max(20, int(width or config.DEFAULT_WIDTH))
    user = dict(user or {})
    posts = [dict(item or {}) for item in (posts or [])]
    relation = _relation(relationship, user)
    status = page_status(badges)

    name = display_name(user, "用户")
    user_id = as_text(user.get("id")) or "user"
    username = as_text(user.get("username"))
    content_visible = bool(show_content) if show_content is not None else user.get("show_content") is not False

    header = [
        f"{name}" + (f" · @{username}" if username else "") + f" · {_presence(user)}",
        f"关系：{RELATION_LABELS.get(relation, relation)}",
    ]

    blocks: list[dict[str, Any]] = [
        text_block("个性签名: " + (clean_line(user.get("signature")) or "未填写")),
        text_block("加入于: " + format_date(user.get("date_joined"))),
        text_block(""),
    ]

    if relation == "self":
        blocks.append(text_block("这是你自己的主页。"))
    elif relation == "friend":
        blocks.append(text_block("你们已是好友。"))
    elif relation == "pending_sent":
        blocks.append(text_block("好友申请已发送，等待对方处理。"))
    elif relation == "pending_received":
        blocks.append(text_block("对方已向你发送好友申请，可在消息中心处理。"))
    else:
        blocks.append(text_block("你与对方还不是好友。"))
    blocks.append(text_block(""))

    if not content_visible:
        blocks.append(text_block("对方未开启内容展示"))
        blocks.append(text_block("对方关闭了「向他人展示内容」，暂时无法查看其帖子", indent="  "))
    else:
        blocks.append(text_block(f"他的内容 · 帖子（{len(posts)}）"))
        if posts:
            for index, post in enumerate(posts, start=1):
                blocks.extend(_post_content_row(index, post, width))
            blocks.append(text_block(f"更多帖子：p user {user_id}", indent="  "))
        else:
            blocks.append(text_block("暂无帖子", indent="  "))
    blocks.append(text_block(""))
    blocks.append(text_block("收藏永不对外展示。"))

    actions: list[str] = []
    if relation == "friend":
        actions.append("user message <id>")
    elif relation == "pending_received":
        actions.append("m requests")
    elif relation == "none":
        actions.extend(["user friend <id>", "user message <id>"])
    if content_visible:
        actions.append("p user <id>")
    actions.extend(["b 返回", "? 帮助"])

    footer: list[str] = []
    data = {
        "user": user,
        "relationship": relation,
        "posts": posts,
        "show_content": content_visible,
        "nav": NAV,
        "header": header,
        "footer": footer,
        "location": page_location("用户", name),
        "_width": width,
    }
    page = make_page(
        route=f"/user/{user_id}",
        title=f"{name}的主页",
        status=status,
        actions=actions,
        data=data,
        blocks=blocks,
        rev=rev,
        loading=loading,
        error=error,
    )
    page.text = compose_page_text(page, width=width)
    return page


__all__ = [
    "NAV",
    "RELATION_LABELS",
    "STATUS_LABELS",
    "build_profile",
    "build_profile_editor",
    "build_profile_status",
    "build_user_profile",
]