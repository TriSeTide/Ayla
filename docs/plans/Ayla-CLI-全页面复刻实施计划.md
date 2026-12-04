# Ayla CLI 全页面复刻实施计划 v2

> 状态：已完成（2026-12-04）；除语音/视频/直播媒体播放本身暂缓外，页面、选项卡、操作、分页、状态与 WS 热更新已实现。
> 目标：把 Ayla Web 宽屏页面逐页复刻为 CLI 文本页；除语音/视频/直播的媒体播放/推流本身暂缓外，页面、文本、选项卡、操作命令、分页、状态和 WS 热更新全部完成。
> 本文是 Phase 2 实施口径；Phase 1 的 Page/MCP 契约不变。

## 1. 宽屏页面映射

| Web 路由 | CLI 页面 | 说明 |
|---|---|---|
| / /group | 主页 = 最近群的三列群聊；无群时“还没有加入群聊/创建第一个群” | 宽屏不是群列表；群列表是 gr |
| /group/:id | 群页容器：聊天/语音/直播/帖子/桌游/群资料 六个 tab | 宽屏侧栏 + 内容区 |
| /group/:id/chat | 群聊 | 默认 tab |
| /group/:id/voice | 群内语音房列表/房间文本页 | 不加入音频 |
| /group/:id/live | 群内直播列表/房间文本页 | 不播放视频 |
| /group/:id/posts | 群内帖子列表/详情 | 文本页 |
| /group/:id/games | 群内桌游列表/房间文本页 | 玩法占位 |
| /group/:id/info | 群资料 | 文本页 |
| /voice /voice/:id | 语音大厅/房间 | 不加入音频 |
| /live /live/:id /live/start/:id | 直播大厅/房间/开播控制台 | 不播放/不推流 |
| /posts /posts/:id /posts/mine | 帖子流/详情/我的帖子 | 文本页 |
| /games /games/:id | 桌游大厅/房间 | 玩法占位 |
| /messages | 消息中心：私信/好友/认证 | 三个 tab |
| /search | 搜索：全部/用户/群聊/帖子/直播/语音/桌游 | 独立游标分页 |
| /profile /user/:id /user/:id/posts | 我的主页/他人主页/他人帖子 | 文本页 |
| /favorites | 收藏：全部/消息/帖子/直播/语音/桌游 | 文本页 |
| /login /register | CLI 登录/注册入口 | 已有命令行登录，注册可补 |

## 2. 全局导航与群 tab

全局命令（显示时省略前导斜杠）：
~~~text
h 主页   gr 群列表   v 语音   l 直播   p 帖子   g 桌游   m 消息   s 搜索   me 我   fav 收藏
~~~

群页 tab：
~~~text
gr open <n|id> chat|voice|live|posts|games|info
~~~

页面操作提示统一显示为无前导斜杠的短命令；命令本身同时接受 h 和 /h。
操作提示只写一句“命令可逐级叠加，例如进入页面后继续输入该页命令”，不要堆长命令示例。

## 3. 页面命令（按页）

- 主页：h，无群空态。
- 群列表：gr；gr open <n> [tab]。
- 群聊：text、mixed、reply、recall、poke、n、b、r；tab 切换用 gr open <n> <tab>。
- 群语音：gr open <n> voice；v open <n>、v members、v text、v image、v leave、v rejoin、v create、v delete、v kick、v transfer。
- 群直播：gr open <n> live；l open <n>、l status、l viewers、l danmaku、l next、l prev、l create、l start、l stop、l edit、l delete、l addresses、l studio。
- 群帖子：gr open <n> posts；p open <n>、p create、p edit、p delete、p comment、p reply、p mine、p user <id>。
- 群桌游：gr open <n> games；g open <n>、g create、g leave、g members、g kick、g transfer、g delete。
- 群资料：gr open <n> info；群公告/成员/设置只读文本。
- 语音大厅：v [--filter all|public|friends|active|mine]、v open <n>、v create、v delete、v studio。
- 直播大厅：l [--filter all|live|public|friends|idle|mine]、l open <n>、l studio。
- 帖子：p [--filter all|hot|public|friends|mine]、p open <n>、p mine、p user <id>、p create、p edit、p delete、p comment、p reply。
- 桌游：g [--filter all|public|friends|mine|waiting|playing]、g open <n>、g create、g leave、g members、g kick、g transfer、g delete。
- 消息：m（私信）、m friends、m requests、m open <n>、m accept <n>、m reject <n>、m notice read <n>。
- 搜索：s <q> [--type all|user|group|post|live|voice|game]、s --history、s --clear-history、s open <n>、s next。
- 我的：me、me edit、me status、me show-content、me privacy、user <id>、user friend <id>、user message <id>。
- 收藏：fav [--type all|message|post|live|voice|game]、fav open <n>、fav remove <n>。
- 通用：b、r、n、q；命令可逐级叠加。

## 4. 页面复刻规则

- 只提取 Web 页面的实际文本内容、字段、空态、错误态、权限态、按钮/操作文案；不复制视觉装饰。
- 宽屏三列折叠为 CLI 文本：顶部导航、当前群/页面上下文、正文、操作、状态栏。
- 页面必须给出 tab/入口，不能只给一个列表。
- 分页：列表每页 20，n 下一页/更早；搜索每类独立游标。
- 媒体：图片/语音/视频/直播只显示 metadata/占位；不播放、不推流、不加入 LiveKit；图片附件沿用 Phase 1 image block。
- 详情/编辑/创建页必须有实际字段和提交命令；不能只显示“暂不支持”。
- 未实现媒体播放不等于页面未做：页面、文本、操作、状态都要有。

## 5. WS 热更新

必须消费：
- chat: message.created/updated/recalled/read、typing、conversation.updated、badges；
- presence: online/offline、voice/live/game 活动；
- posts: created/updated/deleted/viewed/comment.created/deleted；
- favorites: favorite.changed；
- live: status/viewers/danmaku；voice: member/room。

行为：
- 更新 runtime 内存/当前 Page 的未读、消息、活动、状态栏；不向 MCP 主动 stdout。
- 人类全屏 REPL 在 WS 变化后自动重绘当前页（合并 200ms 内变化）；行式/管道模式不自动追加。
- 当前正在看的页面才推进已读；列表页不预清红点。

## 6. 错误与操作提示

- 页面错误只显示一次，位置在正文错误区（header 之后、操作之前），不要 stderr 再打印一次。
- 输入未知命令时，错误块在当前页内；输入行仍在底部。
- 操作提示不带前导斜杠；不要把示例长命令塞满 actions。
- 命令逐级叠加提示只写一句总说明。

## 7. 子代理分工

- api-expansion：api/ 新模块 + client 继承；posts/voice/live/games/search/users/favorites/social。
- group-pages：pages/group.py + pages/chat.py；群容器/聊天/语音/直播/帖子/桌游/资料。
- hub-pages：pages/voice.py、pages/live.py、pages/games.py；语音大厅/直播大厅/开播台/桌游大厅。
- social-pages：pages/posts.py、pages/search.py、pages/profile.py、pages/favorites.py。
- runtime-pages：runtime/runtime.py、runtime/commands.py、runtime/help.py；所有命令和页面 dispatch。
- ws-hot：api/ws.py、runtime/ws_bridge.py；事件归一化 + 热更新通知。
- ux-shell：__main__.py、render/text.py、render/screen.py；错误/操作提示/全屏/热重绘接入。
- 共享 models/config/errors 不改；需要新增字段先报告 root。
