# Ayla CLI 验收契约 v1.0

> 适用：Phase 1。每项都要有自动化测试或可复现的手工步骤；未通过不算完成。
> 测试命令：
> ~~~powershell
> cd cli
> & '../backend/.venv/Scripts/python.exe' -m pytest -q
> ~~~

---

## A. 运行时

| ID | 用例 | 通过标准 |
|---|---|---|
| A1 | 启动 ayla | 进程不退出；显示 Page；出现输入行 |
| A2 | 连续输入 /st、/h、/b | 每条命令后输入行仍可用；不重启进程 |
| A3 | /quit | 正常退出码 0 |
| A4 | Ctrl-D | 正常退出，不抛 traceback |
| A5 | 命令异常 | 页面保留；错误块可见；进程不崩 |
| A6 | 真实终端启动 | 默认进入全屏 alternate screen；命令后清屏重画整页，不追加历史；/q 恢复原屏 |
| A7 | 管道/`--plain` | 行式快照，无 ANSI；不进入 alternate screen |

---

## B. Page

| ID | 用例 | 通过标准 |
|---|---|---|
| B1 | 任意页面 | Page 含 rev/route/title/text/status/actions |
| B2 | 连续命令 | rev 单调递增 |
| B3 | 状态栏 | 含私信/群(@我)/帖子/申请/连接/时间 |
| B4 | 空态 | 有空态文本，不空白 |
| B5 | 加载失败 | 有错误块 + 可重试提示，不输出堆栈 |
| B6 | 页面窗口 | 聊天只渲染当前窗口，不输出全量历史 |

---

## C. MCP 工具

| ID | 用例 | 通过标准 |
|---|---|---|
| C1 | initialize | 返回 protocolVersion/serverInfo/capabilities |
| C2 | tools/list | 恰好两个工具：ayla_exec、ayla_read |
| C3 | ayla_exec 正常 | content 有 text；structuredContent 有 page/rev |
| C4 | ayla_read | 不执行命令；返回当前 Page；rev 不变 |
| C5 | 命令失败 | ok=false；error.code 正确；page 仍在 |
| C6 | 超时 | pending=true；page 为当前页；可再 read |
| C7 | 并发 | 两个 exec 串行；不交错写 Page |

---

## D. 登录与会话

| ID | 用例 | 通过标准 |
|---|---|---|
| D1 | 登录成功 | token 落盘 0600；Page 进主页 |
| D2 | 登录失败 | 显示后端 detail；不落盘 |
| D3 | 401 过期 | 自动 refresh 一次并重放；失败提示重新登录 |
| D4 | 重启 ayla | 恢复 token；不需重新登录 |
| D5 | 登出 | 清 token；回登录页 |

---

## E. 主页与群

| ID | 用例 | 通过标准 |
|---|---|---|
| E1 | 群列表 | 显示群名、未读、置顶；分页 |
| E2 | 进入群 | /gr open g1 chat 进入群聊 Page |
| E3 | 群聊历史 | 首屏 20 条；/n 加载更早 |
| E4 | 子群 | 子群 tab/名称/未读可见；切换后消息过滤 |
| E5 | 群禁言 | 禁言时禁止发送；显示提示 |
| E6 | 非成员群 | 不进入；显示申请/不可见提示 |

---

## F. 私聊与消息

| ID | 用例 | 通过标准 |
|---|---|---|
| F1 | 私信列表 | 显示昵称/预览/未读/置顶 |
| F2 | 打开私聊 | /chats open c1 进入私聊 Page |
| F3 | 发文本 | 消息出现在尾部；输入行回来；rev+1 |
| F4 | 引用回复 | reply_to 正确；引用预览可见 |
| F5 | 撤回 | 120s 内自己消息变 recalled；他人消息无撤回入口 |
| F6 | 戳一戳 | type=poke；不增未读；预览正确 |
| F7 | 非好友 | 禁止发送；显示后端提示 |
| F8 | 草稿 | 切页/切会话后恢复；发送成功清空 |

---

## G. 图片附件

| ID | 用例 | 通过标准 |
|---|---|---|
| G1 | 图片消息 | structuredContent.page.text 含 [[image:m1]]，content text 含 [图片 m1]；structuredContent.media 有 m1 |
| G2 | image block | content 至少一个 image block；bytes>0 |
| G3 | text 不含 base64 | text 字段不出现 base64 长串 |
| G4 | 多图 | 最多 4 个附件；其余只给 media metadata |
| G5 | 缩略图失败 | 回退原图；再失败显示占位，不崩 |
| G6 | 过期图片 | status=expired；不挂 image block；text 有“已过期” |
| G7 | 头像 | 不挂 image block；用字形 |
| G8 | 同页重复 read | 相同 media_id 不重复挂附件（Phase 1 可先只测不崩） |

---

## H. 状态与安静

| ID | 用例 | 通过标准 |
|---|---|---|
| H1 | WS 新消息 | stdout 无输出；内存 unread 增加 |
| H2 | 下一次 read/exec | Page 状态栏带新红点 |
| H3 | 列表不预清 | 打开列表不清未读 |
| H4 | 已读 | 只清当前页显示的消息；未显示历史保留 |
| H5 | 已读失败 | 红点保留；显示错误；不假装成功 |
| H6 | 群普通未读 | 不进消息中心红点；进群未读 |
| H7 | @我 | 群未读括号内显示；不重复加总 |
| H8 | poke | 不计未读/红点 |

---

## I. 安全

| ID | 用例 | 通过标准 |
|---|---|---|
| I1 | token | 不在 Page/text/日志；文件 0600 |
| I2 | 签名 URL | 不在 Page/text/structuredContent/日志 |
| I3 | stream_key | 不在普通页面；需显式 reveal（Phase 2） |
| I4 | 错误 | 不回显 token/URL/堆栈 |

---

## J. 渲染

| ID | 用例 | 通过标准 |
|---|---|---|
| J1 | 100 列 golden | 与期望快照一致 |
| J2 | 80 列 golden | 无断行错位；状态栏可折行 |
| J3 | 中文/emoji 宽度 | 对齐；不拆 @昵称/URL/媒体标记 |
| J4 | ANSI 边界 | MCP/`--plain` stdout 不含转义序列；全屏模式使用 ANSI，退出时恢复 alternate screen |
| J6 | 全屏高度 | 页面超过终端高度时保留顶部上下文+底部状态，不整屏滚飞 |
| J5 | 长文本 | 截断/折行规则稳定，不溢出 |

---

## K. 集成（可选，backend 可用时）

| ID | 用例 | 通过标准 |
|---|---|---|
| K1 | 真登录 | 测试账号登录成功 |
| K2 | 真群列表 | 返回至少一个群 |
| K3 | 真发消息 | 消息落库；WS 回帧 |
| K4 | 真图片 | 上传/发送/读取 image block |
| K5 | 真 badges | 与 /me/badges/ 一致 |

后端未启动时 K 组标记 skip，并记录原因。

---

## L. Definition of Done

Phase 1 完成必须同时满足：

- A–J 全部通过；K 组可 skip 但要有记录。
- 没有修改 Ayla/web、Ayla/backend。
- 没有把 token/签名 URL 写进日志。
- 运行 ayla 与 ayla mcp 各一次手工 smoke test。
- root agent 复核 diff 与测试输出。
