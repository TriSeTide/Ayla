# Ayla CLI 定稿方案 v1.0

> 状态：定稿，进入 Phase 1 实施。
> 本文是唯一实施口径；旧调研、规划、覆盖清单里与此冲突的部分，以本文为准。
> 边界：只改 Ayla/cli，不修改 Ayla/web、Ayla/backend；不接 ElyH/爱莉消息链。

---

## 0. 已定决策

1. **CLI 是常驻交互式运行时**，不是一条命令一个进程的批处理工具。进程不退出，页面、输入行、状态栏同时存在；命令只更新状态。
2. **给模型的入口是两个 MCP 工具**：ayla_exec 和 ayla_read。两者都返回同一个当前 Page。
3. **Page 是完整页面快照**：文本页 + 媒体引用 + 图片附件 + 状态栏 + 操作提示。图片附件放在同一个工具结果里，不需要先 read 才能看图。
4. **图片不进 text 字符串**：text 里只有 [[image:m1]] 这样的位置标记；真正的图片是同一个返回包里的 image content block。
5. **WS 只更新内存**：人类 REPL 下一次输入/重绘时刷新整页；MCP 下一次 ayla_exec/ayla_read 才返回最新 Page，不接收推送。
6. **语音/视频/直播暂不实现**：Phase 1 只做文字与图片；语音/视频/直播页面可以用占位或暂不开放，不做假播放。
7. **媒体不强制下载**：图片通过签名 URL 在内存/临时缓存取缩略图，作为 image block 返回；不是让用户下载文件。
8. **不改 Web/backend**：所有修正都在 CLI 内完成；Web 现有行为作为参考，不反向修改。

---

## 1. 运行形态

### 1.1 三种入口

~~~text
ayla                 # 常驻交互式 CLI（主形态）
ayla mcp             # stdio MCP server，暴露 ayla_exec / ayla_read
ayla exec "..."      # 一次性脚本入口（非主形态）
~~~

- ayla 是 terminal REPL：命令循环 + 页面快照 + 常驻输入行；不要求鼠标。
- **人类 REPL 默认全屏文本重绘**：进入 alternate screen，每次命令清屏重画完整 Page，输入行固定在底部；`--plain` 或非 TTY/管道自动退回行式快照，`--screen` 可强制全屏。
- ayla mcp 是给 DSH 用的工具入口；同一套 runtime core；MCP 永远返回 Page 快照，不输出 ANSI、不依赖光标。
- ayla exec 只用于 CI/自动化；不保留实时状态。


### 1.1.1 Windows/Linux 安装与服务器后端

- Windows 全局安装：`powershell -ExecutionPolicy Bypass -File scripts/install.ps1`；优先 pipx，否则创建 cli/.venv 并生成 `%USERPROFILE%\.local\bin\ayla.cmd`。
- Linux 全局安装：`bash scripts/install.sh`；优先 pipx，否则创建 cli/.venv 并链接到 ~/.local/bin/ayla。
- 全局命令：`ayla`、`ayla mcp`、`ayla login`、`ayla config set base-url ...`。
- 服务器后端：`ayla config set base-url https://<server>/api/v1`，或 `ayla login --base-url ...`，或环境变量 `AYLA_BASE_URL`。
- 优先级：环境变量 > `~/.ayla-cli/config.json` > `http://127.0.0.1:8100`。
- MCP 进程启动时读取同一配置；切换服务器后需要重新 `ayla login`。

### 1.2 一屏结构

~~~text
Ayla   主页   语音   直播   帖子   桌游       搜索   我
群 ●星海旅团(3)  ○猫猫教  ○夜航船  … +6        [gr 切换群]
星海旅团 › [聊天]  语音 2  直播 LIVE  帖子 7  桌游
──────────────────────────────────────────────────────────────
页面正文（列表 / 消息 / 详情 / 空态 / 错误 / 图片标记）
──────────────────────────────────────────────────────────────
操作: ...
── 状态 ─────────────────────────────────────────────────────
●私信 3   ●群 17(@2)   ●帖子 5   ●申请 2   │ 14:22 在线
爱莉 · Ayla / 主页 / 群「星海旅团」 / 聊天 / 默认组
> _
~~~

- 输入行始终存在；/quit 或 Ctrl-D 才退出。
- 状态栏在输入行上方，始终可见。
- 全屏模式每次命令重画整页，不追加历史；行式模式（`--plain`/管道）才逐页输出。
- 模型工具返回时，文本页对应上面除输入行外的部分；输入行用结构化字段表示，不必作为文本返回。

### 1.3 运行时核心

主形态是单进程常驻 CLI，进程内持有：

- 账号会话（access/refresh/current_user）；
- HTTP 客户端、chat WS、presence WS；
- 页面栈、当前页、筛选/游标/草稿/已读；
- 图片附件缓存（按 media_id，TTL）；
- 命令队列与当前 Page rev。

可选独立 daemon 暂不做；ayla mcp 自己就是常驻进程，足够 Phase 1。后续需要多客户端时再加 daemon，不改变接口。

---

## 2. Page 契约

### 2.1 数据结构

~~~text
Page:
  rev: int                  # 每次页面提交递增
  route: str                # 当前逻辑路由，如 /group/g1/chat
  title: str                # 页面标题
  text: str                 # 渲染后的完整文本页（不含 base64）
  media: list[MediaRef]     # 页面里的媒体引用
  status: StatusBar         # 状态栏计数/连接/时间
  actions: list[str]        # 本页可用命令提示
  loading: bool
  error: str | null
  data: dict                # 页面状态（cursor/filter/selected/subgroup 等）
~~~

MediaRef：
~~~text
MediaRef:
  ref: str                  # 当前页短引用，如 m1
  kind: str                 # image / video / voice / file / emoji
  media_id: str | null
  descriptor: dict | null   # 后端 media descriptor
  status: str               # ready / loading / expired / error
  marker: str | null        # 在 text 里的标记，如 [[image:m1]]
~~~

### 2.2 文本与图片

- text 里用 [[image:m1]] 作为图片位置标记；纯文本模式显示为 [图片 m1]。
- 图片本体不写进 text，放在同一个工具结果的 image content block 里。
- 工具结果同时返回 media 映射：ref → media_id → attachment 序号。
- 一页只带当前窗口内的图片，最多 MAX_PAGE_IMAGES（默认 4）；超出只给 metadata。
- 头像不挂图片附件，用稳定文字字形。
- 图片加载失败/过期：text 里显示 [图片 m1 · 已过期] 或 [图片 m1 · 加载失败]，不挂空图。

### 2.3 输出规则

- 只有命令触发工具返回；WS 不直接输出。
- 默认返回完整 Page；不做 diff/增量。
- 状态栏变化不单独推送；下一次 ayala_read 或 ayala_exec 返回最新 Page。
- 人类 REPL 全屏重绘当前页；MCP 工具结果仍是完整 Page。
- 页面窗口 = 当前屏，不是整个历史；聊天首屏默认 20 条，历史用 /n 翻。

---

## 3. MCP 工具契约

完整 schema 见 Ayla-CLI-工具契约.md。这里只定行为。

### 3.1 ayla_exec

输入：
~~~json
{"command": "/chats open c1 --text 晚上好", "timeout_ms": 15000}
~~~

行为：
- 把 command 交给常驻 runtime；
- 等待页面 commit（不是等媒体播放结束）；
- 返回当前 Page + 图片附件；
- 命令失败时返回 ok=false、error，仍返回当前 Page。

### 3.2 ayla_read

输入：无参数。

行为：
- 不执行命令；
- 返回当前 Page + 图片附件；
- 纯读，不导航、不写、不推进已读。

### 3.3 返回形态

- content：一个 text block（完整 Page 文本）+ 若干 image block。
- structuredContent：ok、rev、route、page、media、error。
- 图片只以 image content block 出现；text 里不出现 base64。

### 3.4 等待与超时

- 命令发出后，runtime 等待页面 loading=false 且页面 rev 提交，再返回。
- 超时返回 pending=true + 当前 Page；模型可再调用 ayla_read。
- 媒体播放/语音/直播不阻塞返回；Phase 1 不做这些。

---

## 4. Phase 1 范围

### 4.1 必做

- 登录/登出/会话恢复；401 刷新一次。
- 主页/群列表；进入群聊；群聊文本页。
- 消息中心私聊列表；打开私聊；私聊文本页。
- 发送纯文本；发送图文混排（图片最多按聊天 composer 行为，CLI 可先限制 4 张/页附件）。
- 引用回复、撤回、戳一戳、收藏消息（如果接口成本低）。
- 页面栈/返回/草稿；/n /r /st /wait。
- 状态栏：私信/群(@我)/帖子/申请/连接/时间。
- Page 与 MCP 工具；图片 image block。
- WS chat/presence 只更新状态，不输出。
- 单元测试 + 固定宽度 golden。

### 4.2 暂不做

- 语音房、直播、视频播放/转写/关键帧；页面可以先显示 metadata 或占位。
- 帖子、搜索、个人主页、收藏、桌游的完整实现；Phase 2。
- 人类终端 inline 图片（可选）；Phase 1 先保证模型 image block。
- 媒体 path/save；Phase 1 只自动挂当前页图片缩略图。
- 独立 daemon。

### 4.3 页面优先级

1. 登录/会话
2. 主页/群
3. 群聊/私聊
4. 消息中心
5. 状态栏/Page/MCP
6. 图片附件
7. 其余页面 Phase 2

---

## 5. 命令系统（Phase 1）

~~~text
/h /home                 主页/最近群
/gr /groups              群列表
/gr open <g> chat        进入群聊
/chats                   私信列表
/open <n|id>             打开当前页目标
/text <内容>             发送文本
/mixed <文本> --image <path> --image <path>   发送图文
/reply <seq> <内容>      引用回复
/recall <seq>            撤回
/poke <user>             戳一戳
/b /back                 返回
/n /next                 更早/下一页
/r /refresh              刷新
/st /status              只取状态栏
/wait [--status] [--timeout 10s]  等一次状态变化
/q /quit                 退出
~~~

- 短命令带 /；一次命令里可省略。
- /open 行号从当前页 1 开始；也接受 c1/g1 别名和原始 id。
- 复合命令：/chats open c1 --text 晚上好。
- 不支持的媒体类型明确返回“暂不支持”，不假装成功。

---

## 6. API 依赖（Phase 1）

Base：/api/v1，默认 http://127.0.0.1:8100。

认证：
- POST /auth/login/
- POST /auth/refresh/
- GET /me/
- GET /me/badges/

会话/聊天：
- GET /chat/conversations/?type=group|private
- GET /chat/conversations/<id>/?metadata=1
- GET /chat/conversations/<id>/messages/?before_seq=&limit=&subgroup_id=
- POST /chat/conversations/<id>/messages/
- POST /chat/conversations/<id>/messages/<mid>/read/
- POST /chat/conversations/<id>/messages/<mid>/recall/
- POST /chat/conversations/<id>/messages/<mid>/... 收藏走 favorites
- POST /chat/conversations/<id>/pin/
- POST /chat/conversations/<id>/hide/
- GET /chat/conversations/<id>/subgroups/

媒体：
- POST /media/uploads → 预签名 PUT → POST /media/uploads/<id>:complete
- POST /media/<media_id>:sign（variant=thumb/original）
- 图片 MIME 白名单同 Web；聊天图片无客户端数量上限，CLI Phase 1 每页最多 4 个附件。

WS：
- /ws/chat/?token=
- /ws/presence/?token=

---

## 7. 文件布局

~~~text
cli/
  pyproject.toml
  README.md
  ayla_cli/
    __main__.py
    config.py
    errors.py
    models.py            # 已建，Agent 不覆盖
    api/
      client.py          # HTTP/401/refresh
      auth.py
      chat.py
      media.py
      ws.py
    runtime/
      runtime.py         # Runtime.execute/snapshot
      state.py           # page stack/drafts/rev
      commands.py        # parser + dispatch
      store.py           # SQLite（token/draft/seen）
    pages/
      home.py
      chat.py
      messages.py
      common.py
    render/
      text.py            # Page -> text
    media/
      images.py          # sign -> bytes -> attachment
    mcp/
      server.py          # stdio JSON-RPC
      tools.py           # ayla_exec/ayla_read
  tests/
~~~

---

## 8. 开发流程

1. 只改 cli/；不碰 web/backend、不碰 flutter/lib/main.dart。
2. Python 3.11+；开发/测试用 ../backend/.venv/Scripts/python.exe（3.13，含 httpx/websockets/Pillow/pytest）。
3. 每个模块先接口后实现；共享 models.py 不随意改，需要改先说明。
4. 单元测试用 mock API；集成测试可连本地 backend，失败可 skip 并说明。
5. 每个 PR/提交只做自己模块；不格式化别人文件。
6. 合并后由 root agent 跑：
   ~~~powershell
   cd cli
   & '../backend/.venv/Scripts/python.exe' -m pytest -q
   ~~~
7. Phase 1 完成后手动跑 REPL 与 MCP stdio smoke test；再进 Phase 2。

---

## 9. 验收

完整用例见 Ayla-CLI-验收契约.md。Phase 1 最低门槛：

- ayla 启动后不退出；输入命令返回页面；/quit 退出。
- ayla mcp 完成 initialize / tools/list / tools/call。
- ayla_exec 返回完整 Page；ayla_read 返回同一 Page。
- 聊天页有图片时，结果含 image block；text 不含 base64。
- 发文本/图文后 Page rev 增加；消息出现在尾部。
- WS 事件不产生 stdout；红点在下一次 Page 里。
- 状态栏红点口径正确。
- 固定宽度 80/100 列 golden 不崩。
- 不输出 token/签名 URL。

---

## 10. 子代理分工

见 Ayla-CLI-子代理任务书.md。

- Agent API：api/（auth/chat/media/ws）+ tests。
- Agent Runtime：runtime/ + commands + store + tests。
- Agent Pages：pages/ + render/ + tests。
- Agent MCP：mcp/ + media/images + tests。
- root：共享 models/config、集成、验收、修复冲突。

---

## 11. 风险

- DSH MCP 协议版本/字段可能与本实现有差异；先按标准 stdio JSON-RPC 实现，smoke test 失败再适配。
- 本地 backend 可能未启动；测试用 mock，集成测试标注 skip。
- 图片附件过大/过多会爆上下文；用缩略图 + 每页 4 张 + 去重。
- 群聊页历史窗口大；Page 只渲染当前窗口，不输出全量。
