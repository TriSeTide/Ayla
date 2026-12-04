# Ayla CLI Phase 1 完成报告

> 状态：Phase 1 代码与测试完成；Phase 2 全页面文本复刻已完成，见 Ayla-CLI-Phase2-完成报告.md。
> 依据：Ayla-CLI-定稿方案.md / 工具契约.md / 验收契约.md。

## 结果

- 常驻 Runtime：execute/read/close；页面栈、rev、草稿、SQLite、状态栏。
- 人类 REPL：真实终端默认全屏文本重绘（alternate screen），每次命令清屏重画整页；`--plain`/管道退化为行式快照。
- 两个 MCP 工具：ayla_exec / ayla_read。
- Page：文本 + MediaRef + 图片附件；text 不含 base64。
- 图片：签名 URL → 缩略图 → JPEG → image block；最多 4 张/页。
- 页面：主页/群列表/群聊/私聊/消息中心；CJK 宽度与 80/100 列 golden。
- 会话类型：兼容旧数组端点忽略 `?type=` 的行为；本地按 `type` 过滤，打开会话时保留列表行类型，避免群聊被当成私信。
- 测试：94 passed；MCP stdio smoke 通过。
- 未改 Ayla Web/backend/flutter。

## 文件

~~~text
cli/
  ayla_cli/
    __main__.py
    models.py / config.py / errors.py
    api/ (client/auth/chat/media/ws)
    runtime/ (runtime/state/commands/store)
    pages/ (home/chat/messages/common)
    render/text.py
    media/images.py
    mcp/ (server/tools)
  scripts/smoke_mcp.py
  tests/ (api/runtime/pages/mcp/models/integration)
~~~

## Windows / Linux 与服务器后端

- Windows 安装：`powershell -ExecutionPolicy Bypass -File scripts/install.ps1`（pipx 优先；否则 venv + `%USERPROFILE%\.local\bin\ayla.cmd`）。
- Linux 安装：`bash scripts/install.sh`（pipx 优先；否则 venv + `~/.local/bin/ayla`）。
- Ubuntu/Debian 前置：`python3-venv` + `python3-pip`（或 pipx）。
- 全局命令：`ayla`、`ayla mcp`、`ayla login`、`ayla config set base-url ...`。
- 服务器后端：`ayla config set base-url https://<server>/api/v1`，或 `AYLA_BASE_URL=... ayla`。
- 优先级：环境变量 > `~/.ayla-cli/config.json` > 本地默认。

## 验证命令

~~~powershell
cd cli
& '../backend/.venv/Scripts/python.exe' -m pytest -q
# 94 passed

& '../backend/.venv/Scripts/python.exe' scripts/smoke_mcp.py
# initialize / tools/list / ayla_read / ayla_exec 均返回合法 JSON-RPC
~~~

## 已知限制

- K 组自动化真集成测试未跑；已手工对服务器做登录、主页、帮助页 smoke，图片/MCP 真实链路还未全测。
- /n 是页面级向历史移动：每次显示更早 20 条，不是在当前页累积 40 条。
- 群聊 /poke 只支持数字 user id；昵称解析需要群成员表，Phase 2 可补。
- 人类终端 inline 图片未做；Phase 1 的图片走 MCP image block。
- 语音/视频/直播、帖子/搜索/个人主页/收藏/桌游为 Phase 2。
- MCP 协议按标准 stdio JSON-RPC 实现；DSH 实际版本字段若不同，需要 smoke 后再适配。
