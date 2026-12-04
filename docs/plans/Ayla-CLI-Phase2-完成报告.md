# Ayla CLI Phase 2 完成报告

> 状态：全页面文本复刻完成；除语音/视频/直播的媒体播放/推流/加入 LiveKit 外，页面、选项卡、操作命令、分页、状态、WS 热更新全部实现。
> 依据：Ayla-CLI-全页面复刻实施计划.md / Ayla-CLI-全页面接口.md。

## 1. 页面覆盖

24 个 page builder，覆盖 Web 宽屏路由：

- 主页 = 最近群聊（无群：还没有加入群聊）；群列表独立为 /groups。
- 群页 tab：聊天 / 语音 / 直播 / 帖子 / 桌游 / 群资料。
- 语音大厅、语音房、我的语音房。
- 直播大厅、直播间、开播控制台。
- 帖子流、帖子详情、发帖/编辑、我的帖子、他人帖子。
- 桌游大厅、桌游房。
- 消息中心：私信 / 好友 / 认证。
- 搜索：用户/群/帖子/直播/语音/桌游六类 + 历史 + 游标分页。
- 我的主页、他人主页、资料编辑、状态。
- 收藏：消息/帖子/直播/语音/桌游 + 不可用状态。
- 登录、注册命令。

## 2. 运行时验证

用真实 Ayla 服务器和真实账号跑过以下 CLI 矩阵，均 0 错误：

~~~text
h, gr, v, l, p, g, m, s test, me, fav
v studio, l studio, p mine, p user 9, m friends, m requests
gr open 1 chat|voice|live|posts|games|info
v open 1, l open 1, p open 1, g open 1
v create, l create, g create, p create, me edit, me status
~~~

页面路由覆盖：
- /home, /groups, /voice, /voice/studio, /live, /live/studio,
  /posts, /posts/mine, /user/9/posts, /messages/friends, /messages/requests,
  /group/1/chat|voice|live|posts|games|info,
  /voice/5, /live/2, /posts/10, /games/6, create/edit forms.

## 3. 操作提示

- 页面 actions 无前导斜杠。
- 无长复合示例（无 --title/--name 等），最多 7 条短命令。
- 每页一条“命令可逐级叠加，进入页面后继续输入该页命令”。
- 群 tab 提示为 gr open <n> <tab>。

## 4. WS 热更新

- WsBridge 消费 chat/presence/posts/favorites/live/voice 事件。
- 更新当前 Page、未读、状态栏、活动状态；不向 MCP 主动 stdout。
- 全屏 REPL 通过 HotRedraw ~200ms 合并重绘；line/pipe 模式不自动追加。
- live/voice 房间进入时启动 LiveWsClient/VoiceWsClient，离开时停止。

## 5. 安全

- MCP structuredContent 递归剥离 stream_key / rtmp_url / rtmp / stream_url / livekit_token / token。
- Page.data 在 runtime 也做递归脱敏。
- 测试验证 /l 结构化结果无 stream_key/rtmp。
- 不修改 Ayla Web/backend。

## 6. 测试

~~~powershell
cd cli
& '../backend/.venv/Scripts/python.exe' -m pytest -q
# 319 passed
& '../backend/.venv/Scripts/python.exe' scripts/smoke_mcp.py
# exit 0
~~~

- QA 页面矩阵：24/24 builder present。
- 真实 CLI 页面/详情/表单矩阵：0 错误。
- 全命令提示审计：e/latest、t/top、p del-comment、g join、m remove、开播台 l start/stop/edit/addresses 均可用；37 条操作行无前导斜杠、无长 `--` 示例。
- 全屏 alternate screen：进入/退出正常，错误只显示一次。
- WS 热更新测试：42 passed。

## 7. 未实现 / 边界

- 语音/视频/直播媒体播放、推流、加入 LiveKit：按约定暂缓。
- 图片/视频上传后的媒体播放：只显示 metadata/占位。
- 真实 DSH 注册调用：尚未在真实 DSH 中注册 smoke；stdio MCP 已通过。
- 真实后端自动化 K 组测试未跑；已做真实账号手工页面 smoke。
- 没有改 Ayla Web/backend/flutter；没有 git commit。
