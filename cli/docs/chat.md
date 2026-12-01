# 聊天、表情与媒体

下列命令中的会话、用户、子群、表情和媒体 ID 均取自服务器返回值。运行命令前，用 `ayla auth login` 登录对应服务器。除标明本地操作的命令以外，所有读写均使用当前账号的权限。

## 私聊和群聊

| Web 中的操作 | 终端中的操作 |
| --- | --- |
| 收件箱、搜索会话、查看未读和最近一条消息 | `ayla chat list --type private --query 名字`，下一页加 `--cursor 服务端游标` |
| 打开私聊 | `ayla chat private 用户ID`，用返回的会话 ID 发送或读取 |
| 打开会话、翻历史、只看一个子群 | `ayla chat show 会话ID`、`ayla chat history 会话ID --before-seq 序号 --subgroup 子群ID` |
| 发文字、引用消息 | `ayla chat send 会话ID '内容' --reply-to 消息ID` |
| 从文件或管道发送多行文本 | `ayla chat send 会话ID --text-file ./draft.txt`，也可用 `--text-file -` 从标准输入读取 |
| 发送图片、视频、语音、文件或表情 | `ayla chat attach 会话ID --file ./photo.png`，已上传的素材可用 `--media-id 媒体ID` |
| 混排多个文本、图片、视频与 @ | `ayla chat mixed 会话ID --text '看这张' --image 媒体ID --mention 用户ID`，按传参先后排列 |
| 分享名片、群、帖子、桌游、语音房、直播间 | `ayla chat share 会话ID post 帖子ID`，CLI 读取该账号可见的帖子详情，从中取标题、首图和摘要。可手动覆盖标题，也可附 `--cover`、`--subtitle`、`--extra '{"group_id":"3"}'` |
| 戳一戳、撤回自己发的消息 | `ayla chat poke 会话ID 用户ID`、`ayla chat recall 会话ID 消息ID` |
| 标记已读、置顶、隐藏、输入状态 | `ayla chat read 会话ID`、`ayla chat pin 会话ID on`、`ayla chat hide 会话ID`、`ayla chat typing 会话ID off` |

发送到群的特定子群时加 `--subgroup 子群ID`。在命令里给出 `--key` 可以在发送超时后按同一身份重试。附件上传完会打印媒体 ID，消息暂时没有回执时，用同一 `--key`、`--media-id`、类型、内容和目标重试。普通文件的内容字段默认是文件名，重用媒体 ID 时可用 `--caption 文件名` 恢复相同内容。幂等冲突交给服务器判定，成功回执包含消息 ID 和序号。

引用消息的详情中含有 `reply_to_seq`，用 `ayla chat message 会话ID 引用序号` 可直接定位原消息。

## 草稿

`ayla chat compose 会话ID` 用 `$VISUAL` 或 `$EDITOR` 打开当前草稿。编辑器退出后保存，发送是单独的命令。需要保存某个子群或回复目标时，加 `--subgroup 子群ID` 或 `--reply-to 消息ID`。普通草稿编辑纯文本，含 @ 或媒体的草稿在编辑器里显示有序的 JSON 段。自动化脚本可以直接保存文本文件或使用与 `chat mixed` 相同的排列方式。

```bash
ayla chat draft save 3 --subgroup 8 --text-file ./draft.txt
ayla chat compose 3 --subgroup 8 --text '这张画给你看' --mention 42 --image 媒体ID
ayla chat draft show 3 --subgroup 8
ayla chat draft send 3 --subgroup 8
```

本地草稿按服务器、登录用户、会话和子群分别保存。进入草稿命令时会向服务器确认当前账号。另一个终端正在编辑或发送同一份草稿时，命令会报占用。只有收到消息 ID 才自动清除草稿；网络超时可再次执行同一条 `draft send`，重试会使用原幂等键。需要主动删除时执行 `chat draft discard 会话ID`，子群草稿要附上对应的 `--subgroup`。

分享命令从六类目标各自的详情接口读取预览。语音房会带人数，群名片可带入群方式，帖子可带正文摘要，直播间可带主播名。账号无法读取目标时，命令会返回错误，不发送卡片。

## 实时事件

`ayla chat watch 会话ID` 在前台输出 JSON Lines，另开终端即可继续发送消息。多个会话 ID 可以一起订阅。`--all` 按游标遍历当前账号可见的会话，建立私聊和群聊的订阅。`ayla presence watch` 开启在线状态连接，接收包括好友在线、离线和资料变化的事件。两种连接都会发送应用层心跳，Ctrl-C 结束。

首次订阅默认从服务器给出的当前序号开始。追读旧消息可用 `ayla chat watch 会话ID --after 序号`。意外断线后会按已收到的消息序号尝试补收，`--retries` 设置重连预算。服务端一次补发达到上限时，CLI 以实际收到的序号继续请求。聊天标记已读需主动执行 `chat read`。

## 媒体与表情

- 本地录音可用 `ayla media record note.ogg --seconds 8`，在交互式终端省略 `--seconds`，可按 q 结束录音或 Ctrl-C 丢弃。默认从 PulseAudio 的 `default` 设备采集。ALSA 可加 `--input-format alsa --device default`。确认文件后，执行 `ayla chat attach 会话ID --file note.ogg --kind voice`。录音和本地视频海报用到 FFmpeg。
- `ayla media upload ./clip.mp4` 只上传，返回的媒体 ID 可用在聊天、帖子等操作中。CLI 会尝试生成并上传视频海报。无合适扩展名时用 `--mime` 明确类型。
- `ayla media download 媒体ID ./本地文件` 分块下载，写完才创建最终文件名。目标路径需要是新文件。可选 `--variant thumb` 或 `--variant waveform`。原图过期而缩略图仍在时，将明确提示降级，并在结果中标明实际变体。
- `ayla media play 媒体ID` 将文件下载到临时目录并交给 FFplay；`--player mpv` 可换播放器。播放器退出时回收临时文件。`ayla media show 媒体ID` 查看格式、尺寸、过期状态等元数据。
- `ayla emoji packs`、`ayla emoji items 包ID`、`ayla emoji search 关键词` 查表情。`ayla emoji group 群ID` 返回群表情包权限，`group-items` 列出群表情。先用 `media upload 表情文件 --kind emoji`，再用 `emoji group-add 群ID 媒体ID --tag 名称` 添加。管理权限和删除分别用 `group-policy`、`group-delete`。发送时选条目里的媒体 ID，执行 `chat attach 会话ID --media-id 媒体ID --kind emoji`。

文件上传使用 Web 同款上传会话、预签名 PUT 和完成确认。下载先请求授权签名。二进制默认走 Web 部署的同源 `/minio/` 代理，代理路径返回 404 时使用同一 Ayla 后端已有的鉴权上传或读取接口。JWT 仅用于本站 API。不会把对象签名、JWT 或二进制内容输出到命令日志。
