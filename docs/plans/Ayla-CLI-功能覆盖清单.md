# Ayla CLI 功能覆盖清单

> 目的：在实现前逐项核对 Ayla Web 宽屏的全部**功能性**能力，防止“页面能打开但功能漏了”。
> 依据：`Ayla/web/src` 源码（页面、组件、hooks、stores、API、WS）以及 `backend/apps/*` 的序列化/校验契约；不包含纯视觉、动画、手势、响应式布局等非文本功能。
> 范围：CLI 只做 Ayla 本体，不做 ElyH/爱莉消息接入。
> **实施口径以 [Ayla-CLI-定稿方案.md](./Ayla-CLI-定稿方案.md) 为准**；本清单用于覆盖核对，冲突处以定稿方案为准。
> 状态定义：
> - **完整**：CLI 可以完整显示并执行。
> - **文本等价**：媒体本体改为结构化描述/占位，但信息、操作、跳转、管理仍可完成。
> - **管理**：可查看元数据或做管理动作，但不消费音频/视频媒体。
> - **不适用**：纯视觉/手势/动画/终端无法承载，且不影响功能正确性。
> - **待定**：取决于媒体策略的最终选择。
>
> 清单共 **189 项**（A 14 / B 22 / C 35 / D 16 / E 16 / F 16 / G 8 / H 8 / I 8 / J 15 / K 8 / L 12 / M 11）。

---

## 0. 覆盖总览

| 功能域 | 页面/入口 | 主要能力 | CLI 处理策略 |
|---|---|---|---|
| 账号与全局 | 登录、注册、隐私设置、TopNav、状态栏 | 登录注册、改密/换绑、登出、全局导航、全局搜索、未读聚合、在线状态 | 完整 + 文本等价（头像） |
| 主页与群 | /group、/group/:id、群信息 | 群列表/切换/置顶、建群、入群申请、群资料、成员/子群管理、场景导航 | 完整 + 文本等价（群头像） |
| 聊天 | /group/:id、/chat/:id、消息中心 | 10 种消息类型、混合图文、@、引用、撤回、收藏、分享、草稿、未读、历史 | 完整 + 文本等价（媒体/头像） |
| 语音 | /voice、/voice/:id、群内语音 | 大厅筛选、创建/删除、成员、麦控、房主管理、房内文字/图片 | 管理 + 文本等价；音频不承载 |
| 直播 | /live、/live/:id、/live/start/:id | 大厅筛选、创建/开播/下播、资料、推流地址、弹幕、观众、播放器 | 管理 + 文本等价；视频不播放 |
| 帖子 | /posts、/posts/:id、/posts/mine | 信息流、发帖/编辑/删除、9 媒体、评论 4 图、收藏、分享、浏览 | 完整 + 文本等价 |
| 桌游 | /games、/games/:id、群内桌游 | 筛选、建桌游室、加入/离开、房主管理、成员 | 完整（玩法本体 Web 也是占位） |
| 消息中心 | /messages、/chat/:id | 私信/好友/认证、申请处理、解除好友、私聊 | 完整 |
| 搜索 | /search、TopNav 下拉 | 六类结果、历史、分页、加好友/入群 | 完整 |
| 个人主页 | /profile、/user/:id、/user/:id/posts | 资料编辑、在线状态、隐私、展示内容、他人关系、帖子 | 完整 + 文本等价（头像） |
| 收藏 | /favorites | 五类收藏、筛选、取消、跳转定位 | 完整 + 文本等价（媒体卡片） |
| 分享/收藏/媒体 | 全站 | 六类分享、收藏状态、上传、签名、过期降级 | 完整 + 媒体外部处理 |
| 实时与状态 | 全站 | WS 事件、badges、presence、会话活动、重连 | 完整（只更新状态，不推送） |

---

## 1. 账号与全局

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| A1 | 登录 | 用户名 + 密码；错误文案“登录失败，请稍后重试”；登录中禁用 | `login` 交互/参数；密码隐藏输入 | 完整 |
| A2 | 注册 | 用户名、邮箱、6 位邮箱验证码、昵称（可选）、密码至少 8 位、确认密码 | `register` 字段逐项输入；验证码倒计时 | 完整 |
| A3 | 发送邮箱验证码 | `POST /auth/send-email-code/`；60s 倒计时；错误 toast | `register --send-code` 或交互 | 完整 |
| A4 | 修改密码 | 隐私设置 → 验证码发当前邮箱 → 新密码两次 | `privacy password` | 完整 |
| A5 | 换绑邮箱 | 当前邮箱验证码（未绑定则跳过）→ 新邮箱 + 新邮箱验证码 | `privacy email` | 完整 |
| A6 | 登出 | 清 token、跳登录页 | `logout` | 完整 |
| A7 | 401 自动刷新 | access 过期 → refresh → 重放一次；refresh 失败重新登录 | daemon 统一处理；页面显示“登录已过期” | 完整 |
| A8 | 全局一级导航 | 主页/语音/直播/帖子/桌游/消息/搜索/我 | 顶部导航行 `/h /v /l /p /g /m` | 完整 |
| A9 | 全局搜索框 | 输入去抖 300ms；下拉每类最多 3 条 + 查看更多 | `/search <q>` 直接进入完整搜索页；下拉可省略为结果页 | 完整（结果页替代下拉） |
| A10 | 更多菜单 | 个人主页 / 我的收藏 / 退出登录 | `/me`、`/fav`、`/logout` | 完整 |
| A11 | 全站未读聚合 | 字段：`private_unread + mention_unread + friend_requests + group_invites + join_requests_pending`；store helper 含 @我，但宽屏 shell 计算漏了 @我（见 §14.4） | 状态栏 `●私信 / ●群(@我) / ●帖子 / ●申请`；群未读单列；按产品语义包含 @我 | 完整（按语义修正） |
| A12 | 在线状态 | auto→在线/离线；away→离开；dnd→勿扰；invisible→离线 | 页面人名旁显示状态；状态栏自身连接状态 | 完整 |
| A13 | 会话活动指示 | 语音/直播跨页保持，提供返回入口 | 状态栏 `语音中：...` / `直播中：...` | 完整（不显示媒体） |
| A14 | 主题/极光/动效/响应式 | 纯视觉、手势、动画 | 不复刻 | 不适用 |

---

## 2. 主页与群

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| B1 | 主页 / 最近群 | 宽屏 `/group` 直接重定向最近群；无群显示空态 | `home` 打开最近群；无群空态 | 完整 |
| B2 | 群列表 / 切换 | ServerRail：群头像、未读（消息 + 帖子）、语音/直播/桌游角标、置顶 | 页面顶部群列表行；`groups open <id>` | 文本等价（头像字形） |
| B3 | 群排序 | 置顶优先；有新内容（消息/直播/语音/桌游/帖子）按事件时间前移，单调不回退 | 页面顺序按事件时间；`[新]` 标记 | 完整 |
| B4 | 创建群聊 | 群名必填；成员搜索可选；建群后进群 | `groups create <name> [--member ...]` | 完整 |
| B5 | 搜索成员发起私聊 | 建群弹窗内搜索结果可直接“私聊” | `users message <user>` | 完整 |
| B6 | 加入群 / 申请 | 公开群直接加入；申请制可填留言；申请后“等待审核” | `groups join <id> [--message ...]` | 完整 |
| B7 | 群置顶/取消 | ServerRail 悬停面板或会话菜单 | `groups pin/unpin <id>` | 完整 |
| B8 | 群信息 | 群名/群简介/创建时间/成员数/已载入在线/子群数 | `groups info <id>` | 完整 |
| B9 | 编辑群资料 | 群主/管理员可改群名、群简介 | `groups edit <id> --title ... --announcement ...` | 完整 |
| B10 | 群头像 | 群主/管理员上传图片 → 保存 | `groups avatar <id> <path>`（媒体开放后） | 文本等价/待定 |
| B11 | 加入方式 | 群主可切换公开加入/申请加入 | `groups policy <id> public／application` | 完整 |
| B12 | 群表情包上传权限 | 群主可开关“成员可上传表情包” | `groups emoji-policy <id> on／off` | 完整 |
| B13 | 入群申请审批 | 群主/管理员查看待处理，同意/拒绝 | `groups requests <id>`、`groups approve/reject <n>` | 完整 |
| B14 | 成员列表 | 分页、搜索、角色标签、我、在线 | `groups members <id> [--q ...]` | 完整 |
| B15 | 成员管理 | 群主设/撤管理员、移除；管理员可移除；群主转让；解散；退出 | `groups role/kick/transfer/leave/dissolve` | 完整 |
| B16 | 子群列表 | 默认组 + 自定义子群；未读、禁言、编辑入口 | `groups subgroups <id>` | 完整 |
| B17 | 创建/改名/禁言/删除子群 | 默认组不可删；删除后消息归默认组 | `groups subgroup add/rename/mute/delete` | 完整 |
| B18 | 群分享 | 群聊分享卡片（群名/头像/成员数/加入方式） | `share group <id> --to ...` | 完整 |
| B19 | 群场景导航 | 聊天/语音/直播/帖子/桌游/群信息 | `groups open <id> [chat／voice／live／posts／games／info]` | 完整 |
| B20 | 群内刷新/分页/空态/错误态 | 每个群场景的加载、空态、重试 | 页面正文 + `/r` 重试 | 完整 |
| B21 | 群动态 highlights | 群卡片轮播直播/最新帖/桌游封面 | 群列表行显示 `LIVE` / `新帖` 摘要 | 文本等价 |
| B22 | 群成员在线数 | “已载入在线”仅统计已加载成员 | CLI 显示已加载/总数并标注“已载入” | 完整 |

---

## 3. 聊天（含图文混排）

### 3.1 消息类型总表

| type | 产生方式 | 数据/结构 | Web 渲染 | CLI 渲染 | 状态 |
|---|---|---|---|---|---|
| `text` | 纯文本发送 | `content` | 文本气泡 | 文本 | 完整 |
| `image` | 旧客户端/单图历史 | `media_id` + descriptor；`content` 可作 alt/说明 | 图片缩略图，点击查看原图 | `[图片 WxH · size · media:...]` | 文本等价 |
| `voice` | 录音发送 | `media_id` + duration/waveform | 语音波形 + 播放/进度 | `[语音 00:03 · 18KB · media:...]` | 文本等价 |
| `file` | 单文件发送 | `media_id` + fileName 在 `content` | 文件卡 + 下载 | `[文件 name · size · media:...]` | 文本等价 |
| `emoji` | 群表情包点击 | `media_id`；群包 | 表情图片 | `[表情 · media:...]` | 文本等价 |
| `video` | 旧客户端/单视频历史 | `media_id` + poster | 海报帧 + 播放 | `[视频 00:32 · size · 封面✓ · media:...]` | 文本等价 |
| `mixed` | 图文混排（当前图片/视频/混合/含 @ 都走这里） | `segments: text/mention/image/video`；`content`=文本拼接 | 文本段 + 图片/视频网格 + @ token | 按段顺序渲染 | 文本等价 |
| `system` | 后端系统消息 | `content` | 系统文本 | 系统文本 | 完整 |
| `poke` | 双击头像 | `content`=目标用户 id | 居中“A戳了戳B” | 居中提示 | 完整 |
| `share` | 分享六类内容 | `share_payload` + `content` | 分享卡（封面/类型/标题/副标题） | 分享卡片行 + 打开 | 文本等价 |

### 3.2 图文混排 `mixed` 的精确契约

这是当前 Web 聊天中最容易被漏掉的消息形态，必须单独实现。

**数据结构**

```json
{
  "type": "mixed",
  "content": "今天拍了新照片好看",
  "segments": [
    {"type": "text", "text": "今天拍了新照片"},
    {"type": "image", "media_id": "...", "media": { "descriptor": "..." }},
    {"type": "image", "media_id": "...", "media": { "descriptor": "..." }},
    {"type": "mention", "user_id": "...", "user": { "nickname": "..." }},
    {"type": "text", "text": "好看"}
  ],
  "media_id": null
}
```

**服务端规则（`backend/apps/chat/serializers.py:680-725`）**

- `segments` 与 `media_id` **互斥**；传 `segments` 时强制 `type=mixed`，忽略传入的 `type`。
- `segments` 非空；每个 `text` 段 strip 后不能为空。
- `image`/`video` 段必须有 `media_id`，媒体存在、READY、kind 匹配、当前用户有访问权。
- `mention` 段必须有 `user_id`，且必须是当前群成员；私聊不能有 mention（前端也不提供）。
- 至少一个非 text 段（媒体段或 mention 段）；纯 text 段数组会被拒绝。
- `content` 由服务端把所有 text 段去空白后拼接（不是前端传什么就原样保留，但前端发送的 content 仍为拼接文本）。
- `reply_to` 允许；`share_payload` 禁止；`subgroup_id` 群聊允许。
- `content` 最大 10000 字符；媒体段数量在 serializer 里**没有显式上限**，受媒体类型/大小/上传接口约束。

**前端生成规则（`web/src/hooks/useChat.ts:323-490`）**

- 有图片/视频 **或** 有 @ mention → `isMixed = true`。
- 纯文本且无 mention → 旧 `type=text`。
- 文件 → `type=file`（单文件，不与图片/视频混排）。
- 语音 → `type=voice`（单媒体）。
- 表情 → `type=emoji`（单媒体）。
- `segments` 顺序：先把所有 text/mention 块按编辑器顺序放入，再把所有已选图片/视频按队列顺序追加到尾部。**当前 Web 不能把图片插到两段文字中间**；但数据模型允许任意顺序（其他客户端/历史消息可能出现）。
- 乐观消息的媒体段先 `media_id="" / media:null`，用 `localMedia` 本地预览；上传完成后替换为真实 `media_id`。
- 单图/单视频也走 `mixed`（当前 composer 行为），不是 `type=image`/`video`。

**渲染规则（`web/src/components/chat/MediaContent.tsx:371-504`）**

- `mixed` 由 `MixedMedia` 渲染：
  - `text` 段按顺序流式显示；
  - `mention` 段显示 `@昵称` 高亮胶囊，点击进个人主页；
  - `image` 段显示缩略图，点击打开共享查看器；
  - `video` 段显示海报/首帧 + 播放键，点击打开查看器；
  - 多个图片/视频按顺序排成网格/流；
  - 乐观消息用 `localMedia` 按媒体段顺序对应；
  - `segments` 为空 → “图文消息”未知占位。
- 气泡**不额外渲染 `content` 文本**；`content` 只是文本拼接/预览/搜索兜底。
- 会话列表预览：后端 `message_preview` 生成“文本文本[视频]文本[图片]”形态；`@昵称` 也参与。
- 引用预览：`segmentPreview` 生成同样的摘要；点击引用块定位原消息。
- 收藏消息：`FavoriteMessageTarget` 带 `segments`，收藏卡片用 `MediaContent` 渲染，支持跳回原消息。
- 撤回：整个 mixed 消息变为“你/对方撤回了一条消息”，媒体不再显示。

**CLI 显示建议**

```
20:15  小鹿
       今天拍了新照片
       [图片 1280×720 · 342KB · media:01J...]
       [图片 1280×720 · 342KB · media:01J...]
       @阿蓝 好看
```

- 严格按 `segments` 顺序输出；文本段可换行；mention 段输出 `@昵称`；图片/视频输出 metadata 占位。
- 不要合并成“今天拍了新照片 [图片×2] 好看”而丢失 mention 位置；如果空间紧张，可显示 `[图文] 今天拍了新照片 / [图片×2] / @阿蓝 好看`，但必须保留顺序提示。
- 对 AI agent，建议同时给出 `segment_count` 和 `media_count`，便于判断是否还有未显示的媒体。

**CLI 发送建议**

```
/mixed 今天拍了新照片 --image ./a.jpg --image ./b.jpg --mention @阿蓝
/mixed --image ./a.jpg
/mixed --video ./clip.mp4 --text "看这个"
/chats open c1 --mixed 今天拍了新照片 --image ./a.jpg
```

- `/mixed` 是消息类型命令；文本参数默认作为第一个 text 段；`--image`/`--video` 可重复，按出现顺序追加；`--mention` 可重复。
- 也可用通用 `/send mixed --text ... --image ... --mention ...`。
- 纯图片/纯视频、纯 @、文本+图片、文本+@、文本+图片+@ 全部支持。
- 文件/语音/表情是独立类型，不允许塞进 `/mixed`；CLI 应直接报错并提示用 `/file`、`/voice`、`/emoji`。
- 上传失败保留已选文件/文本为草稿；重试复用同一幂等键（若实现乐观发送）。
- 发送前校验 text 段非空、mention 是当前群成员、图片/视频 MIME 合法。

**常见漏项**

- 只实现 `type=image` / `type=video`，漏掉 `mixed`；
- 只取 `content` 而不渲染 `segments`，导致图文消息只剩文字；
- 只显示图片数量，不保留 text/mention 顺序；
- 会话列表预览不处理 `mixed`，显示空白或 `[消息]`；
- 引用预览不处理 `mixed`；
- 收藏消息卡片不渲染 `mixed`；
- 发送时把文件/语音错误塞进 `mixed`；
- 把 @ 当作纯文本发送，没有生成 mention 段。

### 3.3 聊天消息操作

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| C1 | 发送文本 | 输入框回车；Shift+Enter 换行；content ≤10000 | `/text <内容>` | 完整 |
| C2 | 发送图片/视频 | 多选/粘贴先入队，发送时上传；图片/视频可混合；单图/单视频也是 mixed；聊天媒体数量无客户端上限 | `/image`/`/video` 单个；`/mixed --image ...` 多个；`--paste` 由终端粘贴路径 | 文本等价 |
| C3 | 发送文件 | 单文件，任意格式（除 HTML/SVG/XML/JS），≤50MB；type=file；与图片/视频互斥 | `/file <path>`；发送前校验互斥 | 完整 |
| C4 | 发送语音 | 浏览器录音，≥0.8s；type=voice | `/voice <path>`（音频文件）或 `/record`（终端录音不现实，v2） | 文本等价 |
| C5 | 发送表情 | 群表情包点击即发；type=emoji | `/emoji <name>`（从群包选择） | 文本等价 |
| C6 | 发送图文混排 | 文本 + 图片/视频 + @ 组合；type=mixed | `/mixed ...` | 文本等价 |
| C7 | @ 提及 | 仅群聊；输入 @ 弹成员选择器；长按头像插入；mention 段 | `/text @昵称 ...` 或 `/mixed ... --mention @昵称`；按成员表解析 | 完整 |
| C8 | 引用回复 | 任意非 share/poke 消息可引用；引用条显示摘要 | `/reply <seq> <内容>`；或 `/reply <seq> --mixed ...` | 完整（媒体文本等价） |
| C9 | 撤回 | 仅自己，120s 内；状态变 recalled；对方显示“对方撤回了一条消息” | `/recall <seq>` | 完整 |
| C10 | 收藏消息 | 气泡操作收藏；收藏列表可跳回原消息 | `/fav <seq>` / `/unfav <seq>` | 完整 |
| C11 | 戳一戳 | 双击头像；type=poke；无未读/红点；预览“A戳了戳B” | `/poke <user>` | 完整 |
| C12 | 分享消息 | 六类分享卡；发到群/私信/子群 | `/share <type> <target> --to <chat>` | 完整 |
| C13 | 乐观发送/重试/取消 | 上传进度、取消、失败重试、幂等键 | 交互模式显示“上传中/发送中”；失败保留草稿；`/retry`、`/cancel` | 文本等价 |
| C14 | 草稿 | 按会话 + 子群隔离；切换不丢 | daemon 持久化；状态栏 `✎`；`/drafts` | 完整 |
| C15 | 消息发送时间/发送者快照 | 发送者资料快照，退群后仍可显示 | 消息行显示昵称/时间；缓存快照 | 完整（头像字形） |
| C16 | 系统消息 | 后端推送；无发送者头像 | 显示系统文本 | 完整 |
| C17 | 群/子群禁言 | 群全员禁言；子群禁言仅群主/管理员可发 | 输入前检查角色；禁言提示 | 完整 |
| C18 | 非好友私聊 | 对方不是好友时禁止发送 | 页面显示“对方已不是你的好友，无法发送消息” | 完整 |
| C19 | 未读标签 | N 条新消息 / @我 / 回复；点击定位；普通未读批量已读；特殊保留 | 页面顶部/底部 `↑/↓` 标签；`/jump unread／mention／reply` | 完整 |
| C20 | 可见即已读 | 消息进入视口 ≥60% 才精确标已读；自己/戳一戳不标 | 当前页显示的消息标已读；未显示历史不清 | 完整 |
| C21 | 历史分页 | 首屏 20 条，向上 50 条/页；DOM 窗口 200 条 | `/n` 加载更早；`/e` 最新；`/t` 顶部 | 完整 |
| C22 | 子群切换 | 子群 tabs；独立未读/禁言/草稿；默认组含旧消息 | `/sub <name>`；页面显示每个子群未读 | 完整 |
| C23 | 已读/未读回执 | 产品不在气泡显示状态；服务端仍记录 | 状态栏红点 + 页面未读 | 完整 |
| C24 | 输入中 | 仅私聊显示“对方正在输入…”；群聊已删除 | 私聊页面状态行；群聊不显示 | 完整 |
| C25 | 消息发送失败/重试 | 失败气泡、重试、删除；复用幂等键 | 页面错误块 + `/retry send` | 完整 |
| C26 | 媒体过期 | 分级过期：原图→缩略图→已过期；语音/文件单级 | 占位文案；`media open` 失败显示原因 | 文本等价 |

### 3.4 会话与消息中心

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| C27 | 私信会话列表 | 昵称、在线状态、最新预览、未读、@我、置顶、更多菜单 | `/chats` 列表 | 完整 |
| C28 | 会话置顶/取消 | `POST /pin/` | `/pin <chat>` / `/unpin` | 完整 |
| C29 | 会话删除（隐藏） | `POST /hide/`；软删除，对方再发会重现 | `/hide <chat>` + 确认 | 完整 |
| C30 | 好友列表 | 好友分页、解除好友、点击进入私聊 | `/friends`、`/unfriend <user>` | 完整 |
| C31 | 认证消息 | 好友申请、群邀请、入群申请、退群通知；同意/拒绝/知道了 | `/requests`；`/accept/reject <n>`；`/notice read <n>` | 完整 |
| C32 | 私聊打开 | 从消息列表/好友/用户卡打开 | `/open <id>` | 完整 |
| C33 | 群聊打开 | 从 ServerRail/群列表/分享卡打开 | `/groups open <id> chat` | 完整 |
| C34 | 会话预览 | 后端 `last_message.preview`；图片/语音/文件/表情/视频/系统/撤回占位；mixed 摘要 | 列表显示同一 preview 规则 | 完整 |
| C35 | 消息中心空态 | “选择一个会话开始聊天 / 左侧会话列表，点击进入私聊” | 空态显示 | 完整 |

---

## 4. 语音

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| D1 | 语音大厅筛选 | 全部/公开/好友/有人/我的；后端+前端过滤 | `voices [--filter ...]` | 完整 |
| D2 | 大厅统计 | N 房间在线 · N 人在聊 | 列表标题行 | 完整 |
| D3 | 创建语音房 | 名称必填、≤64；可见范围公开/好友/指定群 | `voices create <name> [--visibility ...]` | 完整 |
| D4 | 删除语音房 | 房主确认删除；所有人移出 | `voices delete <id> --yes` | 完整 |
| D5 | 进入语音房 | 路由进入 → join，默认静音；失败可重试 | `voices open <id>`；逻辑进入 | 管理 |
| D6 | 离开/重新加入 | 离开频道；媒体失败显示“重新加入” | `voices leave` / `voices rejoin` | 管理 |
| D7 | 成员列表 | 分页、自己置顶兜底、在线、麦状态、音量 | `voices members`；显示已静音/在频道 | 文本等价 |
| D8 | 自己麦克风/音量 | 一键禁音/恢复；本地音量 0–100 | CLI 不承载音频；不提供假开关 | 不适用 |
| D9 | 远端成员静音/音量 | 本地喇叭静音/恢复；每成员音量 | CLI 仅显示状态；不伪造音频控制 | 不适用 |
| D10 | 房主踢人/转让 | `members/<id>/action` kick/transfer | `voices kick/transfer` | 完整 |
| D11 | 语音房文字聊天 | 独立 voice chat API；文字 + 一张图片；分页；WS | `/text` / `/image`；房内聊天页面 | 文本等价 |
| D12 | 房内聊天未读 | 收起时收到他人消息累加，展开清零 | 页面红点/未读数字 | 完整 |
| D13 | 分享/收藏语音房 | SharePayload voice / FavoriteButton | `share voice <id>` / `/fav` | 完整 |
| D14 | 群内语音列表 | 本群语音房；创建/删除；白名单；直达 | `groups open <g> voice`；`voices create --group ...` | 完整 |
| D15 | 群内语音直达 | URL 指向房间 → 校验白名单 → join | `groups open <g> voice <id>` | 完整 |
| D16 | 音频播放/麦克风 | LiveKit 音频、说话音量、耳返 | CLI 不承载；页面注明“本 CLI 不承载音频” | 不适用/待定 |

---

## 5. 直播

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| E1 | 直播大厅筛选 | 全部/在播/公开/好友/停播/我的；统计 N 直播间 · N 在播 | `lives [--filter ...]` | 完整 |
| E2 | 创建直播间 | 标题必填；描述/封面可选；可见范围公开/好友/指定群；群内创建自动含本群 | `lives create <title> [--description ...] [--visibility ...]` | 完整 |
| E3 | 开播/下播 | `:start/` / `:stop/` 乐观状态；SRS 实时状态另查 | `lives start/stop <id>` | 完整（不推流） |
| E4 | 实时状态 | `GET /status/`：live/idle/degraded；degraded ≠ 未开播 | `lives status <id>`；页面区分“服务不可用” | 完整 |
| E5 | 编辑资料 | 标题/介绍/封面/可见范围；仅 owner | `lives edit <id> --title ... --visibility ...` | 完整 |
| E6 | 删除直播间 | 仅 owner；直播中禁止删除 | `lives delete <id> --yes` | 完整 |
| E7 | 推流地址 | 服务器/串流密钥/FLV 地址；仅 owner；复制 | `lives addresses <id> --reveal-secrets`；默认掩码 | 完整（安全） |
| E8 | 播放器 | HLS/FLV；静音/全屏/画中画/重试/刷新/跳最新 | CLI 不播放视频；页面显示状态/弹幕 | 不适用/管理 |
| E9 | 弹幕文字 | ≤200 字；发送后等 WS 回帧；历史分页 | `/danmaku <文本>` | 完整 |
| E10 | 弹幕图片 | 单张图片 + 文本；上传后发送 | `/danmaku --image <path> [文本]` | 文本等价 |
| E11 | 观看名单 | 当前 WS 连接用户；预览 12 人；完整名单；未知 503 ≠ 0 | `lives viewers <id>`；显示“未知” | 完整 |
| E12 | 直播间切换 | 宽屏封面侧栏；群内仅本群；删除/新建 | `lives next/prev` / `lives open` | 完整 |
| E13 | 群内直播 | 直接进该群第一个直播；空态创建；白名单 | `groups open <g> live` | 完整 |
| E14 | 分享/收藏直播间 | SharePayload live / FavoriteButton | `share live <id>` / `/fav` | 完整 |
| E15 | 迷你播放器/活动态 | 窄屏离房继续播放，返回入口 | 状态栏“直播中”；不播放视频 | 管理 |
| E16 | 开播控制台 | 我的直播间列表、准备开播、新建、侧栏删除 | `lives studio` 页面；`lives create` | 完整 |

---

## 6. 帖子

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| F1 | 帖子流筛选 | 全部/热门/公开/好友/我的；统计 N 条；分页 | `posts [--filter ...]` | 完整 |
| F2 | 发帖 | 标题必填 ≤128；正文必填；可见范围公开/好友/指定群；媒体 ≤9（图片/视频） | `posts create --title ... --body ... [--visibility ...] [--media ...]` | 文本等价 |
| F3 | 编辑帖子 | 标题/正文/可见范围/媒体；可增删媒体；未改动图片时不携带 `images` 字段（保留原图） | `posts edit <id> ...` | 文本等价 |
| F4 | 删除帖子 | 作者确认删除 | `posts delete <id> --yes` | 完整 |
| F5 | 帖子卡片 | 作者、时间、可见性、标题、正文摘要、展开/收起、媒体、评论数、浏览量、收藏/分享 | 列表页；`/open` | 文本等价 |
| F6 | 帖子详情 | 完整正文、媒体、浏览量、评论；作者可编辑/删除 | `posts open <id>` | 文本等价 |
| F7 | 评论 | 正文可空（有图时）+ 最多 4 张图片；可回复某评论；分页 | `/comment --text ... --image ...` / `/reply <commentId> ...` | 文本等价 |
| F8 | 删除评论 | 仅评论作者 | `/comment delete <id>` | 完整 |
| F9 | 收藏帖子 | FavoriteButton | `/fav post <id>` | 完整 |
| F10 | 分享帖子 | 首图封面；正文前 24 字副标题 | `share post <id> --to ...` | 完整 |
| F11 | 浏览/已读 | 卡片进入视口 → POST /posts/views/；作者自己不计；群未读减一 | 渲染列表/详情时上报；状态栏更新 | 完整 |
| F12 | 我的帖子 | `scope=mine`；空态“还没有帖子 / 暂无帖子” | `posts mine` | 完整 |
| F13 | 他人帖子 | `owner=<id>`；尊重 show_content；关闭时提示 | `posts user <id>` | 完整 |
| F14 | 帖子 WS | post.created/updated/deleted/viewed/comment.created/deleted | 更新列表/详情/未读 | 完整 |
| F15 | 帖子视频封面 | 海报帧；点击播放查看器 | 视频 metadata 占位 | 文本等价 |
| F16 | 帖子图片查看器 | 多图切换、保存 | `media open` / metadata | 文本等价 |

---

## 7. 桌游

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| G1 | 桌游室筛选 | 全部/公开/好友/我的/等待中/对局中；统计 | `games [--filter ...]` | 完整 |
| G2 | 创建桌游室 | 名称必填；可见范围公开/好友/指定群；群内创建归属群 | `games create <name> [--visibility ...]` | 完整 |
| G3 | 进入/加入 | 路由进房自动 join；幂等 | `games open <id>` | 完整 |
| G4 | 离开 | 仅成员；非成员 400 | `games leave` | 完整 |
| G5 | 成员列表 | 分页；座位；加入时间；自己 | `games members` | 完整 |
| G6 | 房主管理 | 移出、转让房主、删除房间 | `games kick/transfer/delete` | 完整 |
| G7 | 分享/收藏 | SharePayload boardgame / FavoriteButton | `share game <id>` / `/fav` | 完整 |
| G8 | 玩法本体 | Web 也是“桌游玩法即将上线”占位 | CLI 同样占位，不伪造玩法 | 不适用 |

---

## 8. 消息中心

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| H1 | 私信列表 | 按最近活跃排序；置顶优先；未读/mention | `chats` | 完整 |
| H2 | 好友列表 | 我的好友（N）、解除好友、进入私聊 | `friends` | 完整 |
| H3 | 认证消息 | 好友申请/群邀请/入群申请/退群通知；同意/拒绝/知道了 | `requests` | 完整 |
| H4 | 好友申请 | 收到/发出；对方处理；badge | `requests` + `accept/reject` | 完整 |
| H5 | 群邀请 | 接受/拒绝；接受后入群 | `requests` + `accept/reject` | 完整 |
| H6 | 入群申请审批 | 群主/管理员；同意/拒绝 | `requests` + `accept/reject` | 完整 |
| H7 | 退群通知 | “知道了”已读 | `requests` + `notice read` | 完整 |
| H8 | 空态 | “暂无会话，点击上方「新会话」发起” / “暂无待处理认证消息” | 空态显示 | 完整 |

---

## 9. 搜索

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| I1 | 全局搜索 | 关键词；六类分组；每类独立游标分页 | `search <q>` | 完整 |
| I2 | 分类筛选 | 全部/用户/群聊/帖子/直播间/语音房/桌游室 | `search <q> --type ...` | 完整 |
| I3 | 搜索历史 | 本地历史 chips；清空 | `search --history` / `--clear-history` | 完整 |
| I4 | 用户结果 | 资料卡：加好友/发消息；签名 | `open <n>` 打开用户卡；`friend add` / `message` | 完整 |
| I5 | 群结果 | 已加入/已通过/申请入群；公开群直接加入；申请制留言 | `groups join` / `open` | 完整 |
| I6 | 帖子/直播/语音/桌游结果 | 点击跳详情/房间 | `open <n>` | 完整 |
| I7 | 分页 | 每组独立 cursor；查看更多 | `/n` 加载更多 | 完整 |
| I8 | 空态/错误 | 未找到「q」相关结果；搜索失败重试 | 空态/错误块 | 完整 |

---

## 10. 个人主页

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| J1 | 我的资料 | 昵称、@username、签名、在线状态、加入时间 | `profile` | 完整 |
| J2 | 编辑昵称/签名 | 输入框；trim；保存 | `profile edit --nickname ... --signature ...` | 完整 |
| J3 | 在线状态 | 自动/离开/勿扰/隐身 | `profile status auto／away／dnd／invisible` | 完整 |
| J4 | 向他人展示内容 | 开关；影响他人主页内容区 | `profile show-content on／off` | 完整 |
| J5 | 更换头像 | 图片上传 → 保存后生效 | `profile avatar <path>`（媒体开放后） | 文本等价/待定 |
| J6 | 分享我的主页 | SharePayload user | `share user <me>` | 完整 |
| J7 | 我的收藏 | 入口 | `favorites` | 完整 |
| J8 | 隐私设置 | 改密码 / 换绑邮箱 | `profile privacy` | 完整 |
| J9 | 退出登录 | — | `logout` | 完整 |
| J10 | 我的内容 | 正在直播/正在语音/帖子（最多3）/正在玩的桌游（占位） | 个人主页分区显示 | 文本等价 |
| J11 | 他人主页 | 资料 + 关系操作 | `user <id>` | 完整 |
| J12 | 加好友 | 发起申请；pending_sent 显示“申请已发送” | `user friend <id>` | 完整 |
| J13 | 发消息 | 打开/创建私聊 | `user message <id>` | 完整 |
| J14 | 待处理好友申请 | pending_received 提示“去处理” | `user <id>` 显示 + `/requests` | 完整 |
| J15 | 他人帖子 | `/user/:id/posts`；show_content 关闭时不可见 | `posts user <id>` | 完整 |

---

## 11. 收藏

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| K1 | 收藏分类 | 全部/消息/帖子/直播/语音房/桌游房 | `favorites [--type ...]` | 完整 |
| K2 | 收藏列表 | 总数、分页、空态 | 列表 + 分页 | 文本等价（媒体卡片） |
| K3 | 取消收藏 | 立即移除 | `unfav <n>` | 完整 |
| K4 | 打开收藏目标 | 帖子/直播/语音/桌游/消息 | `open <n>` | 完整 |
| K5 | 消息收藏定位 | 带 msg/seq/subgroup 跳回原消息并高亮；旧数据无 seq/subgroup 时只带 msg | `open <n>` 定位消息；缺 seq 时按 msg 定位 | 完整 |
| K6 | 媒体消息收藏卡 | 图片/语音/文件/表情渲染；撤回显示已撤回 | 媒体占位/撤回文本 | 文本等价 |
| K7 | 收藏 WS | favorite.changed 同步 | 列表即时更新 | 完整 |
| K8 | 目标不可用 | 目标已删除/权限撤销时显示不可用并保留取消收藏 | 列表卡片显示“不可用”；`unfav` 仍可用 | 完整 |

---

## 12. 分享 / 收藏 / 媒体通用

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| L1 | 分享六类 | 群聊/语音房/直播间/帖子/桌游室/用户 | `share <type> <id> --to <group／chat>` | 完整 |
| L2 | 分享到群/私信 | 群列表（含子群展开）、私信列表 | `share ... --to ... [--subgroup ...]` | 完整 |
| L3 | 分享卡跳转 | 点击卡片打开目标；群未加入弹申请 | `open <share>`；未入群提示申请 | 完整 |
| L4 | 分享预览 | 封面/类型/标题/副标题 | 文本卡片行 | 文本等价 |
| L5 | 通用收藏 | 六类 target；状态加载/切换/错误 | `fav/unfav <type> <id>` | 完整 |
| L6 | 三步媒体上传 | 创建 upload session → 预签名 PUT → complete；进度/取消 | `media upload <path>`；或发送命令内部完成 | 完整 |
| L7 | 媒体校验 | 图片/视频 MIME 白名单；文件 50MB；禁止 HTML/SVG/XML/JS | 发送前校验，错误文案照 Web | 完整 |
| L8 | 视频海报 | 上传后自动抽 0.1s 首帧 JPEG（≤2MB） | 服务端/客户端可选；CLI 仅记录封面可用 | 文本等价 |
| L9 | 签名 URL | `:sign`; 到期前 60s 重签；original 410 → thumb；全过期 → 已过期 | `media open/play` 直接把签名 URL 交给浏览器/播放器；`media info` 显示状态；页面显示过期占位 | 文本等价 |
| L10 | 媒体删除 | 删除上传会话/媒体对象，孤儿回收 | `media delete <ref>` | 完整 |
| L11 | 头像/群头像/封面 | 上传 image + PATCH | `profile avatar` / `groups avatar` / `lives cover` | 待定（媒体） |
| L12 | 媒体会话控制 | Web 播放器、直播迷你窗、语音房连接 | `media pause/resume/stop/seek/mute/close`；状态栏显示；CLI 不退出 | 文本等价/管理 |

### 12.1 媒体查看决策树

~~~text
媒体出现
├─ 只需要知道“有媒体” → metadata 占位（默认）
├─ 人要直接看图片/文件 → media open（Ayla 页面或原始文件）
├─ 人要听语音消息/看视频/看直播 → media play（系统播放器/浏览器）
├─ 人要听语音房 → media open（LiveKit 只能由浏览器/客户端承载，不是普通媒体文件）
├─ agent 要把字节交给视觉/音频模型 → media path（临时缓存，TTL 清理）
└─ 用户明确要保存 → media save --out（显式导出，不覆盖）
~~~

- 直播不提供“下载/录制”；只提供 media play 或打开 Ayla 直播页。
- 语音/视频默认走流式播放，不落盘；media path 只是给本地工具/多模态模型的桥。
- 终端支持 inline 图片时可用 media open --inline，但不默认开启，避免破坏文本排版。
- 媒体会话是运行时对象：open/play 立即返回，输入行仍可用；播放/暂停/停止/进度/静音都用命令控制，不依赖鼠标。
- 状态栏常驻显示当前媒体会话；关闭媒体后回到普通页面状态。

---

## 13. 实时与状态

| # | 功能 | Web 事实 | CLI 覆盖方式 | 状态 |
|---|---|---|---|---|
| M1 | Chat WS | message.new/recall/read/poke/typing/history.sync；群/子群；目录事件；帖子/评论/收藏事件 | daemon 订阅并更新缓存；不向 stdout 输出 | 完整 |
| M2 | Presence WS | `presence.update`/`presence.status` 前端已消费；`user.updated` 后端有广播但前端未消费（见 §14.4） | 在线状态实时更新；资料变化可消费 `user.updated` 做页面局部 `*`，或仅页面重载时体现 | 完整（在线）+ 差异（资料） |
| M3 | Voice WS | voice.state / voice.chat.message | 更新成员/房内聊天 | 完整（音频除外） |
| M4 | Live WS | danmaku / viewers | 更新弹幕/在看人数 | 完整（视频除外） |
| M5 | 重连/心跳 | 指数退避 1s→30s；25s ping | daemon 统一；状态栏“重连中” | 完整 |
| M6 | badges 刷新 | 事件驱动 fetch，无周期轮询 | 状态栏更新 | 完整 |
| M7 | 会话活动排序 | 新消息/新直播/语音/桌游/帖子事件单调前移 | 页面排序 + `[新]` | 完整 |
| M8 | 页面活跃/未读 | 仅当前会话且底部时私聊自动已读；群聊必须视口确认 | 终端页面显示即视为可见；未显示不清 | 完整 |
| M9 | Web toast/notice | 临时通知 store（好友申请/邀请等） | CLI 不做 toast；状态栏/页面列表体现 | 有意不复制 |
| M10 | 视觉动画/手势 | 极光、滑动、长按、双击、拖拽 | CLI 不复制 | 不适用 |
| M11 | 红点/状态更新 | WS 事件更新内存；Web 状态栏实时 | 默认不输出；下次命令快照或 `status`；人类 `--screen` 原地刷新状态栏；不重发整屏 | 完整 |

---

## 14. 覆盖缺口与风险

### 14.1 已确认必须实现但在旧版计划中容易漏的

1. **图文混排 `mixed`**：发送、渲染、预览、引用、收藏、历史都要覆盖；不能只做 `image/video`。
2. **语音房/弹幕/评论的图文组合**：语音房是 `content + 一张图片`；弹幕是 `content + 图片`；评论是 `body + 最多4图`；帖子是 `body + 最多9媒体`。它们不是同一种消息结构，不能只做聊天 mixed。
3. **消息类型 10 种**：text/image/voice/file/emoji/video/mixed/system/poke/share。
4. **`type=mixed` 与 `media_id` 互斥**、**纯 text 段 mixed 非法**、**mention 必须是群成员**。
5. **当前 Web 的图片/视频（含单张）都走 mixed**；`type=image/video` 只用于旧数据/兼容。
6. **会话列表预览、引用预览、收藏消息卡**都必须处理 mixed，否则会显示空白/丢失媒体。
7. **帖子/评论的媒体数量限制**：帖子 9，评论 4；聊天没有显式段数上限（content ≤10000）。
8. **语音房/弹幕的图片**是单图，不是多图混排；发文字时可以带一张图。
9. **群/子群/私聊草稿隔离**：群聊按子群存草稿，私聊按会话存。
10. **普通未读 vs @我 vs 回复**：标签与已读策略不同；@/回复是特殊未读，普通批量已读要保留它们。
11. **戳一戳无未读/红点**：不能计入 badges。
12. **群未读不进消息中心红点**：群未读在群卡片/ServerRail，私信/申请/邀请才进消息入口。
13. **presence 隐身**：invisible 对外显示离线；不能泄露 online 事实。
14. **直播 degraded 不是未开播**：必须显示“服务状态未知”，不能显示“未开播”。
15. **在看人数 null = 未知**，不能显示 0。
16. **SRS 真实状态与 optimistic status** 分离：开播/下播 API 只是乐观标记。
17. **帖子浏览与已读同源**：不调用 `/posts/views/` 群帖子红点不会清。
18. **收藏消息跳转**需要 `conversation_id + msg + seq + subgroup_id` 四元组，否则不能定位。
19. **分享卡群未加入**要弹入群申请，不得直接进入群。
20. **媒体过期分级**：图片 original 410→thumb；完全过期→占位；视频阶段1只有海报；语音/文件单级；不要把“缩略图未就绪 404”当过期。

### 14.2 明确不由 CLI 承载

- 图片/视频/语音/直播画面的实际解码与播放；
- 语音房 LiveKit 音频、麦克风、音量、耳返；
- 直播推流（OBS/FFmpeg）与播放器控制；
- 纯视觉：极光背景、玻璃卡、字体、颜色、动画、手势、下拉刷新、横滑、拖拽；
- 响应式窄屏布局（BottomTabs、群卡网格、FAB、顶部滑动）；
- Web 临时 toast/notice 弹层（由页面/状态栏替代）；
- ElyH/爱莉消息接入、认知触发、通知投递。

### 14.3 Web 源码中的实现差异（调研发现，CLI 需要决定是否复刻）

1. **`user.updated` 后端有广播，前端未消费**  
   `backend/apps/accounts/consumers.py:166` 会向在线用户发送 `user.updated`（昵称/头像/签名），但 `web/src/ws/presence.ts` 只处理 `presence.update` 与 `presence.status`，没有 `user.updated` 分支；全仓搜索也没有其他消费者。  
   **影响**：Web 当前打开着的页面不会因别人改头像而实时刷新，通常要等下一次 REST 刷新/重新进入页面。  
   **CLI 选择**：可以消费该帧，页面局部显示 `*` 并更新字形；这比 Web 更接近“爱莉偶然看到头像变了”的产品意图，但属于**修正**，不是严格复刻。若不消费，则只在页面重新加载时体现。

2. **宽屏 shell 的消息红点没有计入 `mention_unread`**  
   `stores/badges.ts:50-59` 的 `messageBadge()` 明确把 `mention_unread` 并入消息入口，但 `layout/AppShell.tsx:93-95` 自己算的是 `private_unread + friend_requests + group_invites + join_requests_pending`，漏了 `mention_unread`。  
   **影响**：宽屏 TopNav / FAB 可能少算“@我”的未读。  
   **CLI 选择**：按产品语义包含 `@我`，并在状态栏单列 `●@我`；不要复刻这个疑似 bug。

3. **直播“停播”筛选包含 degraded**  
   `LiveHubPage` 的 `offline` 过滤条件是 `status !== "live"`，因此 `degraded` 也会进“停播”。  
   **CLI 选择**：列表可归入“非在播”，但详情/状态必须显示“服务不可用”，不能写成“主播未开播”。

4. **图片/视频在聊天里都走 mixed，单图也不例外**  
   `useChat.sendOptimistic` 的 `isMixed = picked.length > 0 || hasMention`；只有 file 分支单独走 `type=file`。因此不要按“单图=image、多图=mixed”实现。

5. **混合消息的媒体段总是追加在文本段之后**  
   当前 composer 的 `segments` 构造是 `[...blocks, ...mediaPicked]`，不能把图片插到两段文字中间。数据模型允许任意顺序，但 CLI 发送时若要严格复刻当前 UI，应把媒体放尾部；若要做“任意段序”，需用显式的 `--segment` 语法并标注为扩展。

6. **群聊“正在输入”已删除**  
   `GroupChat` 不订阅 typing，也不声明 typing；只有私聊顶栏显示“对方正在输入…”。CLI 群聊不要显示 typing。

7. **群聊未读不在消息中心红点**  
   `AppShell` 的 messageBadge 只含私信/申请/邀请/@我；群普通未读属于群卡片/ServerRail。CLI 状态栏应把“群未读”单独显示，不能并进“消息”红点。

8. **消息已读是“视口精确已读”，不是“打开会话全部已读”**  
   `MessageList` 用 IntersectionObserver，消息可见比例 ≥0.6 才标已读；打开会话只标首屏可见部分。CLI 若把整页历史一次性打印，需明确“当前页显示的消息才标已读”，不要静默清空全部未读。

### 14.4 CLI 修正决策（建议，待确认）

原则：**功能语义优先于实现 bug**；只改 CLI，不改 Ayla Web/backend；不把修正做成新的通知通道。

| 项 | Web 现状 | CLI 建议 | 边界 |
|---|---|---|---|
| 资料/头像变化 | 后端广播 `user.updated`，前端未消费；通常要等页面数据刷新 | 消费 `user.updated`，只更新缓存；下一次页面渲染时在用户名后显示 `*`，头像字形按新 avatar 哈希变化；显示一次后记为已看；断线重连后标脏，下次渲染按需对账 | 不打印“XX 换了头像”；不主动重绘当前屏；自己改资料不显示 `*`；同一用户同一页只标一次 |
| 状态栏红点 | 宽屏 shell 漏算 `mention_unread`；store helper 是含 @我 | 状态栏分开显示：`●私信 3`、`●群 17(@2)`、`●帖子 5`、`●申请 4`；消息中心入口红点 = 私信 + @我 + 申请/邀请；`@2` 是群未读的子集，不再加到群总数 | 群普通未读不进消息中心红点；不把 @我 与群未读重复相加；读失败保留红点；戳一戳不计 |
| 直播状态 | `offline` 过滤把 `degraded` 也算“停播”；播放器可能显示“主播未开播” | 三态：`live`=在播、`idle`=停播、`degraded`=异常；列表显示 LIVE/停播/异常；筛选“停播”只含 idle，`--filter degraded` 查异常；详情显示“直播服务异常，状态未知”；在看人数 null 显示“未知” | 不把 degraded 写成未开播；不据 degraded 自动允许删除；只有 status=live 才计入“在播”与群 LIVE 角标；开播 API 成功但 SRS 未 live 时显示“等待推流信号…” |
| 已读语义 | Web 用 60% 视口精确已读 | CLI 以“当前屏真正打印出来的消息”为可见集合；只对这些消息精确已读；未打印的历史不清；@我/回复保留各自标签；批量普通已读排除特殊未读 | 不打开会话就全清；不在渲染失败/请求失败时假装已读；消息发送者自己与 poke 不标 |

补充：头像 `*` 的“已看”状态建议持久化到本地 SQLite（按当前账号 + 用户 + 资料哈希），这样重启后不会重复标记；但同一资料哈希只提示一次。

默认按上表的产品语义修正；如果未来需要逐项对照 Web 现状，可加 `--strict-web` 关闭这三项修正（不建议首版默认开启）。

### 14.5 待确认

- 媒体策略：**已定 metadata 占位 + 委派查看/播放；导出仅按需临时缓存或显式保存**；默认不自动弹窗、不自动下载、不把二进制写进 stdout；transcript 暂不做。
- 爱莉账号是普通用户还是专用账号；
- 单条 mixed 消息的媒体数量是否要设 CLI 工程上限（Web 无显式上限，但终端操作不宜过多）；
- 语音消息录制：CLI 是否提供本地录音命令，还是只接受已有音频文件；
- 直播间/语音房是否需要在 CLI 内提供“持续观看/收听”的流式模式，还是静态页面 + 手动刷新。
