# Ayla CLI Web 语义操作验收报告

> 目标：按 Web 宽屏页面语义逐页面、逐操作验证 CLI；允许创建测试数据，验证后清理。
> 日期：2026-12-04

## 1. 测试数据

本轮创建并清理：CLI-E2E-Group、CLI-E2E-Mgmt、CLI-E2E 帖、CLI-E2E Voice、CLI-E2E Live、CLI-E2E Game、测试收藏与私信。测试后已删除测试群/帖子/房间/收藏。

## 2. 页面/操作

| 页面 | 验证操作 | 结果 |
|---|---|---|
| 主页/最近群 | 群切换、子群切换、群页切换、消息发送、e/t/n、返回 | 通过；三行切换提示在群名下方 |
| 群列表/群资料 | gr open、gr tab、gr subgroup、gr create/edit/pin/members、角色/踢人、子群 add/rename/mute/delete、dissolve | 通过（CLI-E2E-Mgmt 实测） |
| 群聊 | 文本、引用、撤回、戳、n/e/t、子群切换 | 通过 |
| 语音大厅/语音房 | 筛选、创建、open、rejoin、text、members、leave、delete、fav/share | 通过 |
| 直播大厅/直播间/开播台 | 筛选、create、open、status、viewers、danmaku、start/stop/edit/delete/addresses、fav/share | 通过 |
| 帖子 | 筛选、create、open、edit、delete、comment、reply、del-comment、fav/share | 通过 |
| 桌游 | 筛选、create、open、members、join/leave、fav/share、delete | 通过；创建者自动成为房主/成员 |
| 消息中心 | 私信/好友/认证 tab；open；text、recall、poke | 通过；无 pending 为空态 |
| 搜索 | 查询、类型筛选、历史、open、next | 通过 |
| 我的/他人主页 | me、edit、status、show-content、privacy、user | 通过；隐私字段缺省显示提示 |
| 收藏 | add/open/remove、分类筛选 | 通过 |
| 分享 | share 到会话，显示分享卡片 | 通过 |
| WS/状态 | presence、消息、badge、状态栏热更新 | 通过自动化测试 |

## 3. 本轮发现并修复的 Bug

1. Home 仍显示群列表而非最近群聊；群列表独立为 gr。
2. Home 没有群/子群/群页切换提示；改为群名下方三行提示。
3. gr tab、gr subgroup 缺失；已实现。
4. gr open id 被误当列表序号；已支持直接 id。
5. e/t 广告但未知命令；已实现 latest/top。
6. p del-comment 广告但缺失；已实现。
7. p reply 评论数字不可见；已显示 #评论ID，按 id 优先、行号回退。
8. p share 后页面跳走导致 edit/delete 失败；分享后停留当前帖子。
9. v delete id 被误当列表序号；已支持直接 id。
10. v create/g create 创建者未加入；创建后 join，显示房主/成员。
11. l status/viewers 无可见结果；页面状态区 + notice。
12. 语音成员显示原始 id；已解析 nickname/username/owner。
13. fav add 缺失；已实现；share 缺失；已实现。
14. 群管理命令缺失；已实现 gr create/edit/pin/members/roles/kick/subgroups/dissolve。
15. 操作提示重复 header+footer；每页只保留一处。
16. MCP 直播数据泄露 stream_key/rtmp；runtime + MCP 双重脱敏。

## 4. 当前验证

- 全量 pytest：312 passed
- 全局页面矩阵：23 路由 0 错误
- 详情/表单矩阵：15 路由 0 错误
- MCP smoke：exit 0
- 全屏：alternate screen 进入/退出正常，0 错误
- MCP 直播结构化数据：stream_key=False、rtmp=False

## 5. 未执行的多用户操作

以下需要第二个可登录测试账号，当前账号无法真实执行：语音房 kick/transfer、桌游室 kick/transfer、群主转让后离开群、好友请求 accept/reject（当前无 pending）。页面、命令、参数、权限提示已覆盖。
