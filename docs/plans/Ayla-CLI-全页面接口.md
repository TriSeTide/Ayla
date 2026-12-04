# Ayla CLI 全页面接口 v1

> 供 Phase 2 子代理并行使用；builder 只接收 dict/list，不直接发 HTTP；API 由 api-expansion 提供。

## 页面 builder

~~~text
pages/group.py
  build_group_scene(conv, scene, payload, badges, width=100) -> Page

pages/voice.py
  build_voice_hub(rooms, badges, filter_name="all", width=100) -> Page
  build_voice_room(room, members, messages, badges, width=100) -> Page

pages/live.py
  build_live_hub(rooms, badges, filter_name="all", width=100) -> Page
  build_live_room(room, status, viewers, danmaku, badges, width=100) -> Page
  build_live_studio(rooms, badges, width=100) -> Page

pages/games.py
  build_games_hub(rooms, badges, filter_name="all", width=100) -> Page
  build_game_room(room, members, badges, width=100) -> Page

pages/posts.py
  build_posts_hub(posts, badges, filter_name="all", width=100) -> Page
  build_post_detail(post, comments, badges, width=100) -> Page

pages/search.py
  build_search(query, results, history, badges, type_filter="all", width=100) -> Page

pages/profile.py
  build_profile(user, content, badges, width=100) -> Page
  build_user_profile(user, relationship, posts, badges, width=100) -> Page

pages/favorites.py
  build_favorites(items, badges, type_filter="all", width=100) -> Page
~~~

## API 方法

~~~text
posts:
  list_posts(filter=None, scope=None, owner=None, cursor=None, limit=20)
  get_post(post_id), create_post(payload), update_post(post_id,payload),
  delete_post(post_id), list_comments(post_id,cursor=None),
  create_comment(post_id,payload), delete_comment(post_id,comment_id),
  record_post_view(post_id)

voice:
  list_voice_rooms(filter=None), get_voice_room(id), create_voice_room(payload),
  delete_voice_room(id), list_voice_members(id), voice_member_action(id,user_id,action),
  list_voice_messages(id,cursor=None), send_voice_message(id,payload),
  join_voice(id), leave_voice(id)

live:
  list_live_rooms(filter=None), get_live_room(id), create_live_room(payload),
  update_live_room(id,payload), delete_live_room(id), start_live(id), stop_live(id),
  get_live_status(id), list_live_viewers(id), list_danmaku(id,cursor=None),
  send_danmaku(id,payload), get_stream_addresses(id)

games:
  list_games(filter=None), get_game(id), create_game(payload), join_game(id),
  leave_game(id), list_game_members(id), kick_game(id,user_id),
  transfer_game(id,user_id), delete_game(id)

social/search/profile/favorites:
  search_all(q,type_filter=None,cursor=None)
  list_favorites(type=None,cursor=None), remove_favorite(type,id)
  get_user(user_id), update_profile(payload), get_relationship(user_id),
  friend_request(user_id), list_friends(), list_requests(),
  action_request(kind,id,action)
~~~

## 约定

- 返回 dict/list，键名沿用 Web API types。
- 分页返回 {results,total,has_more,next_cursor} 或 list；builder 兼容。
- 所有写命令必须带 idempotency_key（适用时）。
- 不打印 token/签名 URL。
