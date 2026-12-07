"""直播 REST 契约测试（M4-6 §8.1）：创建/stream_key 权限/CRUD/start-stop/status 判定/越权。"""
import pytest

from unittest.mock import patch

from apps.live.models import LiveChannel


def _create_via_api(client, title="爱莉的午后"):
    return client.post("/api/v1/live/channels/", {"title": title}, format="json")


@pytest.mark.django_db
def test_create_channel_returns_stream_urls(auth_client, settings):
    """创建 → 201，返回 stream_key/rtmp/hls/flv；status=idle。"""
    # 拉流地址（2026-11-01）：hls/flv 走 LIVE_PULL_* 而不是 SRS_PLAY_URL #
    # 线上 SRS_PLAY_URL 指向的 live.example.com:7882 被阿里云按 SNI 拦截未备案域名，
    # 因此 hls_url/flv_url 必须来自「裸 IP 直连」配置；这里固定它以便断言。
    settings.SRS_RTMP_URL = "rtmp://127.0.0.1:1935/live"
    settings.SRS_PLAY_URL = "http://127.0.0.1:8080/live"
    settings.LIVE_PULL_BASE_URL = ""
    settings.LIVE_PULL_HOST = "47.108.85.223"
    settings.LIVE_PULL_PORT = 7882
    client, user = auth_client()
    resp = _create_via_api(client)
    assert resp.status_code == 201, resp.content
    data = resp.json()
    assert data["title"] == "爱莉的午后"
    assert data["status"] == "idle"
    assert data["owner_id"] == user.id
    assert data["owner_nickname"] == user.nickname or user.username
    assert data["is_owner"] is True
    assert len(data["stream_key"]) == 48
    assert data["rtmp_url"] == f"rtmp://127.0.0.1:1935/live/{data['stream_key']}"
    # hls/flv 必须是「实际可连的裸 IP 入口」，不是 SRS_PLAY_URL（见 settings.py 说明）
    assert data["hls_url"] == f"https://47.108.85.223:7882/live/{data['stream_key']}.m3u8"
    assert data["flv_url"] == f"https://47.108.85.223:7882/live/{data['stream_key']}.flv"


@pytest.mark.django_db
def test_create_broadcasts_only_to_visible_users(auth_client, user_factory):
    """公开直播创建通知覆盖在线的其他用户，且只发一次。"""
    client, owner = auth_client()
    viewer = user_factory(username="viewer")

    with patch("apps.live.services.get_channel_layer") as get_layer:
        layer = get_layer.return_value
        response = _create_via_api(client)

    assert response.status_code == 201, response.content
    groups = [call.args[0] for call in layer.group_send.call_args_list]
    assert groups.count(f"chat_user_{owner.id}") == 1
    assert groups.count(f"chat_user_{viewer.id}") == 1
    event = layer.group_send.call_args_list[0].args[1]
    assert event["type"] == "live.channel.created"
    assert "stream_key" not in event
    assert "rtmp_url" not in event


@pytest.mark.django_db
def test_create_requires_title(auth_client):
    client, _ = auth_client()
    resp = client.post("/api/v1/live/channels/", {"title": "  "}, format="json")
    assert resp.status_code == 400


@pytest.mark.django_db
def test_stream_key_only_owner_visible(auth_client, live_channel_factory):
    """stream_key 最小权限：owner 详情可见；非 owner 一律 null；列表不泄露。"""
    owner_client, owner = auth_client()
    other_client, _ = auth_client(username="other")
    ch = live_channel_factory(owner=owner)

    # owner 详情：stream_key/rtmp_url 可见
    resp = owner_client.get(f"/api/v1/live/channels/{ch.id}/")
    assert resp.status_code == 200
    assert resp.json()["stream_key"] == ch.stream_key
    assert resp.json()["rtmp_url"] is not None

    # 非 owner 详情：stream_key/rtmp_url = null，播放地址可见
    resp = other_client.get(f"/api/v1/live/channels/{ch.id}/")
    assert resp.status_code == 200
    data = resp.json()
    assert data["stream_key"] is None
    assert data["rtmp_url"] is None
    assert data["hls_url"] is not None
    assert data["flv_url"] is not None
    assert data["is_owner"] is False


@pytest.mark.django_db
def test_channel_list_and_only_live_filter(auth_client, live_channel_factory):
    """列表含乐观 status；?only_live=1 只返回 status=live。"""
    client, owner = auth_client()
    live_channel_factory(owner=owner, title="A")
    ch2 = live_channel_factory(owner=owner, title="B")
    ch2.status = "live"
    ch2.save(update_fields=["status"])

    resp = client.get("/api/v1/live/channels/")
    assert resp.status_code == 200
    assert len(resp.json()) == 2

    resp = client.get("/api/v1/live/channels/?only_live=1")
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["title"] == "B"


@pytest.mark.django_db
def test_owner_filter_requires_show_content(auth_client, user_factory, live_channel_factory):
    """他人主页 owner=<id>：对方未开启「向他人展示内容」→ 视为无内容；开启后可见。"""
    client, viewer = auth_client(username="l_owner_viewer")
    owner = user_factory(username="l_owner_hidden")
    live_channel_factory(owner=owner, title="隐藏直播间")

    # 默认 show_content=False → owner 过滤返回空
    resp = client.get(f"/api/v1/live/channels/?owner={owner.id}")
    assert resp.status_code == 200
    assert resp.json() == []

    # 开启 show_content → 可见
    owner.show_content = True
    owner.save(update_fields=["show_content"])
    resp = client.get(f"/api/v1/live/channels/?owner={owner.id}")
    assert resp.status_code == 200
    assert [ch["title"] for ch in resp.json()] == ["隐藏直播间"]


@pytest.mark.django_db
def test_owner_filter_self_ignores_show_content(auth_client, live_channel_factory):
    """自己查自己（开播入口「我的直播间」owner=<自己>）不受 show_content 限制。"""
    client, me = auth_client(username="l_owner_self")
    live_channel_factory(owner=me, title="我的直播间")

    # 默认 show_content=False → 自己的直播间仍可见（否则无法开播）
    resp = client.get(f"/api/v1/live/channels/?owner={me.id}")
    assert resp.status_code == 200
    assert [ch["title"] for ch in resp.json()] == ["我的直播间"]


@pytest.mark.django_db
def test_list_includes_owner_nickname(auth_client, live_channel_factory):
    """列表直接带主播昵称；nickname 为空时回退 username（前端大厅卡片不再经懒拉）。"""
    client, owner = auth_client()
    owner.nickname = "爱莉"
    owner.save(update_fields=["nickname"])
    live_channel_factory(owner=owner, title="A")
    # 无 nickname 的用户：回退 username
    plain = live_channel_factory(title="B")
    plain.owner.nickname = ""
    plain.owner.save(update_fields=["nickname"])

    resp = client.get("/api/v1/live/channels/")
    assert resp.status_code == 200
    by_title = {ch["title"]: ch for ch in resp.json()}
    assert by_title["A"]["owner_nickname"] == "爱莉"
    assert by_title["B"]["owner_nickname"] == plain.owner.username


@pytest.mark.django_db
def test_start_stop_transition(auth_client, live_channel_factory):
    """:start/:stop 状态流转 idle→live→ended；started_at/ended_at 更新；仅 owner。"""
    client, owner = auth_client()
    ch = live_channel_factory(owner=owner)

    resp = client.post(f"/api/v1/live/channels/{ch.id}:start/")
    assert resp.status_code == 200, resp.content
    ch.refresh_from_db()
    assert ch.status == "live"
    assert ch.started_at is not None
    assert resp.json()["status"] == "live"
    owner.refresh_from_db()
    assert owner.is_live is True
    assert owner.live_room_id == ch.id

    resp = client.post(f"/api/v1/live/channels/{ch.id}:stop/")
    assert resp.status_code == 200
    ch.refresh_from_db()
    assert ch.status == "ended"
    assert ch.ended_at is not None
    owner.refresh_from_db()
    assert owner.is_live is False
    assert owner.live_room_id is None


@pytest.mark.django_db
def test_owner_can_only_have_one_live_channel(auth_client, live_channel_factory):
    client, owner = auth_client()
    first = live_channel_factory(owner=owner)
    second = live_channel_factory(owner=owner)

    assert client.post(f"/api/v1/live/channels/{first.id}:start/").status_code == 200
    response = client.post(f"/api/v1/live/channels/{second.id}:start/")

    assert response.status_code == 400
    assert "已有一个直播间正在开播" in response.json()["detail"]
    second.refresh_from_db()
    assert second.status != "live"


@pytest.mark.django_db
def test_start_stop_requires_owner(auth_client, live_channel_factory):
    """非 owner :start/:stop → 403。"""
    owner_client, owner = auth_client()
    other_client, _ = auth_client(username="other")
    ch = live_channel_factory(owner=owner)

    resp = other_client.post(f"/api/v1/live/channels/{ch.id}:start/")
    assert resp.status_code == 403
    resp = other_client.post(f"/api/v1/live/channels/{ch.id}:stop/")
    assert resp.status_code == 403


@pytest.mark.django_db
def test_status_live_idle_degraded(auth_client, live_channel_factory, fake_srs):
    """/status SRS 判定：在播→live；不在播→idle；查询失败→degraded（不伪装未在播）。"""
    client, owner = auth_client()
    ch = live_channel_factory(owner=owner)

    # 未在播 → idle
    resp = client.get(f"/api/v1/live/channels/{ch.id}/status/")
    assert resp.status_code == 200
    assert resp.json()["status"] == "idle"

    # SRS 在播 → live
    fake_srs.set_streams([{"app": "live", "stream": ch.stream_key}])
    resp = client.get(f"/api/v1/live/channels/{ch.id}/status/")
    assert resp.status_code == 200
    assert resp.json()["status"] == "live"

    # SRS 查询失败 → degraded（不是 idle）
    fake_srs.set_fail(True)
    resp = client.get(f"/api/v1/live/channels/{ch.id}/status/")
    assert resp.status_code == 200
    assert resp.json()["status"] == "degraded"
    assert resp.json()["detail"] == "srs_unavailable"


@pytest.mark.django_db
def test_private_channel_broadcast_excludes_strangers(auth_client, live_channel_factory, user_factory):
    """好友可见频道的实时失效通知不能泄露给无关系用户。"""
    owner_client, owner = auth_client()
    friend = user_factory(username="friend")
    stranger = user_factory(username="stranger")
    from apps.accounts.models import Friendship
    Friendship.objects.create(user=owner, friend=friend, status=Friendship.STATUS_ACCEPTED)
    ch = live_channel_factory(owner=owner, visibility="friends")

    with patch("apps.live.services.get_channel_layer") as get_layer:
        layer = get_layer.return_value
        response = owner_client.post(f"/api/v1/live/channels/{ch.id}:start/")

    assert response.status_code == 200, response.content
    groups = [call.args[0] for call in layer.group_send.call_args_list]
    assert f"chat_user_{owner.id}" in groups
    assert f"chat_user_{friend.id}" in groups
    assert f"chat_user_{stranger.id}" not in groups


@pytest.mark.django_db
def test_delete_channel_rules(auth_client, live_channel_factory):
    """删除：owner 可删（非直播中）；非 owner 403；直播中 400；不存在 404。"""
    owner_client, owner = auth_client()
    other_client, _ = auth_client(username="other")

    # 非 owner 删除 → 403
    ch = live_channel_factory(owner=owner)
    resp = other_client.delete(f"/api/v1/live/channels/{ch.id}/")
    assert resp.status_code == 403

    # 直播中删除 → 400
    ch.status = "live"
    ch.save(update_fields=["status"])
    resp = owner_client.delete(f"/api/v1/live/channels/{ch.id}/")
    assert resp.status_code == 400

    # 停止后删除 → 200
    owner_client.post(f"/api/v1/live/channels/{ch.id}:stop/")
    resp = owner_client.delete(f"/api/v1/live/channels/{ch.id}/")
    assert resp.status_code == 200
    assert not LiveChannel.objects.filter(pk=ch.id).exists()

    # 不存在 → 404
    resp = owner_client.get("/api/v1/live/channels/9999/")
    assert resp.status_code == 404
    resp = owner_client.post("/api/v1/live/channels/9999:start/")
    assert resp.status_code == 404


@pytest.mark.django_db
def test_unauthenticated_rejected():
    """未登录 → 401（创建/列表/详情/状态）。"""
    from rest_framework.test import APIClient

    client = APIClient()
    resp = client.get("/api/v1/live/channels/")
    assert resp.status_code in (401, 403)
    resp = client.post("/api/v1/live/channels/", {"title": "x"}, format="json")
    assert resp.status_code in (401, 403)
