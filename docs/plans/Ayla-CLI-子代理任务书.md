# Ayla CLI 子代理任务书 v1.0

> 每个子代理先读：
> - docs/plans/Ayla-CLI-定稿方案.md
> - docs/plans/Ayla-CLI-工具契约.md
> - docs/plans/Ayla-CLI-验收契约.md
> 本文件只负责分工与边界；冲突时以定稿方案为准。
>
> 工作目录：Ayla/cli
> Python：../backend/.venv/Scripts/python.exe（3.13，含 httpx/websockets/Pillow/pytest）
> 禁止：修改 Ayla/web、Ayla/backend、flutter/lib/main.dart；禁止 git stash/reset；禁止实现 Phase 2。

---

## 共享接口

共享文件（root 维护，子代理不覆盖）：
- cli/ayla_cli/models.py
- cli/ayla_cli/config.py
- cli/ayla_cli/errors.py
- cli/pyproject.toml

需要改共享接口时，先在回复里说明原因，不要直接改。

API 客户端对外接口（Agent API 实现，Agent Runtime 使用）：
~~~text
AylaClient(base_url, token_path)
  login(username, password) -> dict
  logout()
  current_user() -> dict
  refresh_if_needed() -> None
  get(path, params=None) -> Any
  post(path, json=None) -> Any
  patch(path, json=None) -> Any
  delete(path=None) -> Any
  list_conversations(type=None) -> list[dict]
  get_conversation(conv_id, metadata=True) -> dict
  list_messages(conv_id, before_seq=None, limit=20, subgroup_id=None) -> list[dict]
  send_message(conv_id, payload) -> dict
  mark_read(conv_id, message_id) -> dict
  recall_message(conv_id, message_id) -> dict
  pin_conversation(conv_id, pinned) -> dict
  hide_conversation(conv_id) -> dict
  list_subgroups(conv_id) -> list[dict]
  sign_media(media_id, variant="thumb") -> str
  upload_image(path) -> dict
  get_badges() -> dict
~~~

Runtime 对外接口（Agent Runtime 实现，Agent MCP 使用）：
~~~text
Runtime(client, store, width=100)
  execute(command: str, timeout=15) -> CommandResult
  read() -> Page
  close() -> None
~~~

Page builder 对外接口（Agent Pages 实现，Agent Runtime 使用）：
~~~text
build_home(groups: list[dict], badges: dict) -> Page
build_group_chat(conv: dict, messages: list[dict], subgroups: list[dict], badges: dict) -> Page
build_private_chat(conv: dict, messages: list[dict], badges: dict) -> Page
build_messages(conversations: list[dict], badges: dict) -> Page
render_page(page: Page) -> str
~~~

---

## Agent API

### 负责
- cli/ayla_cli/api/client.py
- cli/ayla_cli/api/auth.py
- cli/ayla_cli/api/chat.py
- cli/ayla_cli/api/media.py
- cli/ayla_cli/api/ws.py
- cli/tests/test_api.py

### 任务
1. 实现同步 httpx 客户端；401 自动 refresh 一次并重放；refresh 失败抛 AuthError。
2. 实现登录/刷新/me/badges；token 存 session.json，0600。
3. 实现 Phase 1 会话/消息接口：
   - list_conversations(type)
   - get_conversation(metadata=1)
   - list_messages(before_seq/limit/subgroup_id)
   - send_message（text/mixed segments/poke/reply/idempotency_key）
   - mark_read / recall / pin / hide / list_subgroups
4. 实现 media：
   - POST /media/uploads → 预签名 PUT → :complete（图片）
   - POST /media/<id>:sign（variant=thumb/original）
5. 实现 chat/presence WS 基础客户端：
   - 连接、心跳、重连、回调；不直接输出。
   - 可先用 websockets；如果太复杂，先实现连接/收帧/关闭，重连可 TODO 但要在报告里说明。
6. 测试用 httpx.MockTransport，不依赖本地 backend。

### 验收
- cli/tests/test_api.py 通过。
- 不输出 token/签名 URL。
- 不修改 runtime/pages/mcp。

---

## Agent Runtime

### 负责
- cli/ayla_cli/runtime/runtime.py
- cli/ayla_cli/runtime/state.py
- cli/ayla_cli/runtime/commands.py
- cli/ayla_cli/runtime/store.py
- cli/tests/test_runtime.py

### 任务
1. 实现常驻 Runtime：持有 client、page stack、current page、rev、drafts、read state。
2. 实现 Phase 1 命令：
   - /h /home、/gr /groups、/gr open <g> chat
   - /chats、/open <n|id>、/text、/mixed ... --image ...
   - /reply、/recall、/poke、/b、/n、/r、/st、/wait、/q
3. 命令执行后通过 pages 构建 Page；rev+1；错误保留当前页。
4. 实现 read()：返回当前 Page，不导航、不写、不推进已读。
5. 实现 SQLite store：token 不存；存草稿、页面栈、seen media；路径 ~/.ayla-cli/state.db。
6. 启动 chat/presence WS 线程；WS 只更新内存/状态，不输出。
7. 测试用 FakeClient + fake page builders；不依赖 backend。

### 验收
- cli/tests/test_runtime.py 通过。
- 命令队列串行；read 与 execute 不交错写 Page。
- 不支持命令抛 CommandError，不崩。

---

## Agent Pages

### 负责
- cli/ayla_cli/pages/home.py
- cli/ayla_cli/pages/chat.py
- cli/ayla_cli/pages/messages.py
- cli/ayla_cli/pages/common.py
- cli/ayla_cli/render/text.py
- cli/tests/test_pages.py

### 任务
1. 实现 build_home / build_group_chat / build_private_chat / build_messages。
2. 输入是后端 dict（ConversationSummary/ChatMessage 等），按 Phase 1 文本页排版：
   - 顶部导航/上下文
   - 正文窗口
   - 操作行
   - 状态栏由 Page.status 渲染
3. 聊天页：
   - 消息行：时间、发送者、文本/mixed 段；
   - mixed 的 image segment 生成 MediaRef(ref=m1...) + text marker [[image:m1]]；
   - 图片不 base64；
   - 当前窗口默认 20 条。
4. 私信/群聊/消息中心空态/错误态。
5. render_page(page) 生成纯文本；默认无 ANSI；80/100 列。
6. 测试用样例 dict，不依赖 backend；做 2 个 golden 字符串。

### 验收
- cli/tests/test_pages.py 通过。
- 中文字宽/换行不崩。
- 图片 marker 与 MediaRef 对应。

---

## Agent MCP

### 负责
- cli/ayla_cli/mcp/server.py
- cli/ayla_cli/mcp/tools.py
- cli/ayla_cli/media/images.py
- cli/tests/test_mcp.py

### 任务
1. 实现 stdio JSON-RPC MCP server：
   - initialize / notifications/initialized / tools/list / tools/call / ping
   - 一行一个 JSON；stdout 只写协议消息，日志走 stderr。
2. 暴露两个工具：
   - ayla_exec
   - ayla_read
3. 工具结果：
   - text block：render_page(page)
   - image blocks：当前 Page 的图片缩略图（base64）
   - structuredContent：ok/rev/route/page/media/error
4. media/images.py：
   - sign_media → httpx 下载 → Pillow 缩放到 MAX_DIM → JPEG → base64
   - 最多 MAX_PAGE_IMAGES；失败不挂图，text 保留占位
5. 测试：
   - 用 FakeRuntime 返回含 MediaRef 的 Page；
   - 验证 tools/list、tools/call、text 不含 base64、content 含 image block；
   - 验证错误码。

### 验收
- cli/tests/test_mcp.py 通过。
- 不修改 api/runtime/pages。
- MCP stdout 不含日志。

---

## root 负责

- 共享 models/config/errors/pyproject。
- 合并后跑全量 pytest。
- 修复接口不一致；补 Phase 1 验收测试。
- 手动 smoke test ayla 与 ayla mcp。
- 不进入 Phase 2。

---

## 报告格式

每个子代理完成后回复：

1. 修改/新增文件列表。
2. 测试命令与结果（通过/失败/跳过）。
3. 未完成/TODO（如有）。
4. 需要 root 决策的接口冲突（如有）。
5. 明确声明：没有改 web/backend/flutter。
