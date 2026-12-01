# 群组、联系人和社区内容

以下命令在登录后使用。各列表返回服务端过滤后的当前页；有 `next_cursor` 时，把它传回同一命令的 `--cursor`，并保留原筛选条件。用 `ayla <命令> --help` 查看完整操作，或在子命令后加 `--help` 查看参数。

| Web 上的操作 | CLI |
| --- | --- |
| 我的资料、隐私开关、状态、未读计数、查找用户和查看他人主页 | `profile me/edit/badges/find/show` |
| 好友列表、申请、批准或拒绝、解除好友关系 | `friend list/request/requests/respond/remove` |
| 我的群、群主页摘要、群动态、活跃频道 | `group list/show/summary/highlights/activity` |
| 建群、改名/公告/头像/加入策略、转让、退出、解散 | `group create/edit/transfer/leave/dissolve` |
| 查成员、加人、移除、禁言、任命管理员 | `group members/add/remove/mute/unmute/role` |
| 申请入群、审批、邀请、退群通知 | `group join/requests/managed-requests/decide/invite/invites/respond/leave-notices/read-notice` |
| 群内子频道、改名、静音及子频道已读 | `subgroup list/show/create/edit/delete/read` |
| 发现、群内帖子、我的帖子、读他人的帖子、发布、编辑、删除 | `post list/show/create/edit/delete` |
| 评论、评论回复、配图、删除评论、浏览回执 | `post comments/comment/delete-comment/viewed` |
| 桌游大厅、房间详情、入局、退局、房主管理 | `game list/show/create/members/join/leave/member/delete` |
| 收藏和从收藏返回原条目、查询多个收藏状态 | `favorite list/add/status/remove`，列表含 `target` 卡片与原始 ID |
| 搜索用户、群、帖子、直播、语音和桌游 | `search` |

```bash
ayla search "电影" --type post --type group
ayla search "电影" --type post --cursor "$NEXT_CURSOR"
ayla profile edit --signature "今晚读书" --show-content
ayla friend request "$USER_ID" --message "你好"
ayla group summary "$GROUP_ID"
ayla group join "$GROUP_ID" --message "想加入讨论"
ayla subgroup edit "$GROUP_ID" "$SUBGROUP_ID" --no-muted

ayla post list --scope "group:$GROUP_ID"
ayla post list --owner "$USER_ID"
ayla post create --title "海边手记" --body-file notes.md --media "$IMAGE_ID" "$VIDEO_ID" \
  --visibility friends --allowed-groups "$GROUP_ID"
ayla post comment "$POST_ID" --body "拍得真好" --reply-to "$COMMENT_ID"
ayla post viewed "$POST_ID"
ayla favorite add post "$POST_ID"
ayla game list --group "$GROUP_ID" --status waiting
ayla game join "$ROOM_ID"
```

头像和帖子附件先用 `media upload` 上传，随后使用返回的 `media_id`。帖子可附图片或视频；编辑时提供 `--media` 将替换整个媒体列表，单独使用 `--media` 清空附件。省略该参数会保留原附件。评论也接受只有媒体的回复。

创建作品或房间时，`--group` 的归属群自动加入可见名单。单独指定 `--allowed-groups` 会默认仅对这些群可见；也可以显式加 `--visibility public` 或 `friends`，让公开或好友可见范围与群名单叠加。`--friends` 筛选好友发布的内容。`post show` 可用于只读查询；确实浏览过后可以用 `post viewed` 提交幂等浏览回执。

`group add` 使用群管理权限直接添加成员，`group invite` 让受邀人自行接受或拒绝。`group join` 对公开群直接加入，对申请制群提交审核。桌游 Web 当前提供房间、座位和成员管理，CLI 对应的也是这一组操作。
