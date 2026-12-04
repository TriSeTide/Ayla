# Ayla CLI MCP 工具契约 v1.0

> 适用：DSH 通过 stdio MCP 连接 ayla mcp。
> 两个工具：ayla_exec、ayla_read。两者返回同一个 Page 结构；图片以 image content block 返回。

---

## 0. 传输

- stdio，一行一个 JSON-RPC 2.0 消息。
- 支持 initialize、notifications/initialized、tools/list、tools/call、ping。
- 不要求 DSH 支持资源/提示词；本 server 只暴露 tools。
- 版本协商：客户端给 protocolVersion，server 原样接受；若无法接受，返回 2024-11-05。

---

## 1. 工具清单

~~~json
{
  "tools": [
    {
      "name": "ayla_exec",
      "description": "向 Ayla CLI 常驻 runtime 发送一条命令，等待页面稳定后返回当前完整 Page。",
      "inputSchema": {
        "type": "object",
        "properties": {
          "command": {"type": "string"},
          "timeout_ms": {"type": "integer", "minimum": 100, "maximum": 60000}
        },
        "required": ["command"],
        "additionalProperties": false
      }
    },
    {
      "name": "ayla_read",
      "description": "只读当前 Ayla Page，不执行命令、不导航、不写、不推进已读。",
      "inputSchema": {
        "type": "object",
        "properties": {},
        "additionalProperties": false
      }
    }
  ]
}
~~~

---

## 2. ayla_exec

### 输入

~~~json
{"command": "/chats open c1 --text 晚上好", "timeout_ms": 15000}
~~~

### 行为

1. 命令进入 runtime 单命令队列。
2. 执行命令；等待页面 commit（loading=false）或 timeout。
3. 构建当前 Page + 当前页图片附件。
4. 返回 content + structuredContent。
5. 超时：ok=false、pending=true，返回当前 Page。

### 输出 content

~~~json
[
  {"type": "text", "text": "=== screen 12 | 14:22:03 | /chat/c1 ===\n...完整文本页..."},
  {"type": "image", "mimeType": "image/jpeg", "data": "<base64>"}
]
~~~

说明：content 里的 text 是 render_page 后的可读文本，图片位置显示为 [图片 m1]；structuredContent.page.text 保留内部 [[image:m1]] 标记。两者靠 media.ref 对应，均不含 base64。

### 输出 structuredContent

~~~json
{
  "ok": true,
  "pending": false,
  "rev": 12,
  "route": "/chat/c1",
  "page": {
    "rev": 12,
    "route": "/chat/c1",
    "title": "私信 · 小鹿",
    "text": "...完整文本页...",
    "media": [
      {"ref": "m1", "kind": "image", "media_id": "...", "status": "ready", "marker": "[[image:m1]]"}
    ],
    "status": {
      "private_unread": 3,
      "group_unread": 17,
      "mention_unread": 2,
      "post_unread": 5,
      "requests": 4,
      "connection": "online",
      "clock": "14:22:03",
      "media": null
    },
    "actions": ["/text <内容>", "/mixed ...", "/b 返回", "/? 帮助"],
    "loading": false,
    "error": null
  },
  "media": [
    {"ref": "m1", "kind": "image", "media_id": "...", "attachment": 0}
  ],
  "error": null
}
~~~

---

## 3. ayla_read

输入：空对象。

输出与 ayla_exec 相同的 content/structuredContent，只是不执行命令。

---

## 4. Page 字段

~~~text
Page:
  rev: int
  route: string
  title: string
  text: string
  media: MediaRef[]
  status: StatusBar
  actions: string[]
  loading: boolean
  error: string | null
  data: object
~~~

~~~text
MediaRef:
  ref: string
  kind: "image" | "video" | "voice" | "file" | "emoji"
  media_id: string | null
  descriptor: object | null
  status: "ready" | "loading" | "expired" | "error"
  marker: string | null
~~~

~~~text
StatusBar:
  private_unread, group_unread, mention_unread, post_unread, requests
  connection: "online" | "connecting" | "offline"
  clock: "HH:MM:SS"
  media: string | null
~~~

---

## 5. 图片附件规则

- 只对当前 Page 窗口内的 kind=image 且 status=ready 的媒体挂附件。
- 每页最多 4 张；超出只给 metadata。
- 优先缩略图；缩略图不可用再原图；再失败只给占位。
- 使用 POST /api/v1/media/<id>:sign 拿签名 URL；签名 URL 不进 text/log/structuredContent。
- 图片字节在内存/临时缓存处理；不写用户目录。
- text 里的 marker 保留原位；移除 marker 由文本渲染器处理。
- 同一会话里相同 media_id 已发过则去重，除非客户端显式 request full（Phase 1 不做 full）。

---

## 6. 错误

工具调用本身失败（协议/进程）：

~~~json
{"isError": true, "content": [{"type": "text", "text": "..."}]}
~~~

业务错误：

~~~json
{
  "ok": false,
  "pending": false,
  "page": {"...当前页..."},
  "error": {"code": "UNAUTHORIZED", "message": "登录已过期"}
}
~~~

错误码：

- UNAUTHORIZED：未登录/刷新失败
- FORBIDDEN：无权限
- NOT_FOUND：目标不存在
- INVALID_COMMAND：命令语法/参数错误
- UNSUPPORTED：媒体类型 Phase 1 不支持
- TIMEOUT：页面未在 timeout 内稳定
- API_ERROR：后端 5xx/网络
- MEDIA_ERROR：图片签名/下载/解码失败

---

## 7. 安全

- token 存 ~/.ayla-cli/session.json，0600；不进 Page/日志。
- 签名 URL 不进 text、structuredContent、日志。
- 不执行 shell；不把命令拼接为 shell。
- 图片只取当前用户有权限的 media_id。
- 错误信息不回显 token/URL。
