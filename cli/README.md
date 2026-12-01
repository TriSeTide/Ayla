# Ayla CLI

Linux 终端客户端，连接 Ayla 正式服务器。使用 Python 3.11 或更新版本。语音通话、录制和直播用到系统的 FFmpeg（包含 `ffmpeg` 和 `ffplay`）。无显示器时可以直接收发文件、录制音轨或保存直播。

```bash
cd Ayla/cli
uv sync --extra voice
source .venv/bin/activate
ayla health --live
ayla auth login 你的用户名
ayla profile me
ayla shell
```

登录时按提示输入密码。首次注册可运行 `ayla auth code 邮箱`，收到验证码后运行 `ayla auth register 用户名 邮箱 --code 验证码`。也可以在当前 Python 虚拟环境里用 `python -m pip install '.[voice]'` 安装成独立的 `ayla` 命令。只需要文字聊天或社区功能时，使用 `uv sync` 或 `pip install .` 即可。

默认入口为 `https://s.ayla.trise.top:26211`，HTTP 与 WebSocket 共用该站点。可用 `AYLA_SERVER` 或 `--server` 指定自建实例，有独立实时入口时设置 `AYLA_WS_SERVER`。全局选项放在子命令之前。登录状态按服务器隔离，保存在 `$XDG_STATE_HOME/ayla`（默认 `~/.local/state/ayla`）；不同账号可各用一个 `--state-dir`。遇到令牌过期会自动续期。在对应目录执行 `ayla auth logout` 可以退出登录。

## 从 Web 操作找到命令

| 想做什么 | 从哪里开始 |
| --- | --- |
| 登录、注册、隐私与资料、未读计数 | `auth --help`、`profile --help` |
| 聊天、群消息、在线状态、表情、图片和语音消息 | [聊天与媒体](docs/chat.md) |
| 群、联系人、帖子、评论、桌游、收藏、搜索 | [社区命令](docs/community.md) |
| 语音房、直播间、弹幕、推流和录制 | [语音与直播](docs/rooms.md) |

```bash
ayla chat list
ayla chat history 42
ayla chat send 42 '到家了'
ayla chat watch 42
ayla voice join 7 --no-play --record-dir ./audio
ayla live watch 3 --output live.mkv
```

示例中的数字要换成你账号可访问的会话或频道 ID。每级命令都支持 `--help`。交互模式下使用 `help chat` 或 `help chat send`，输入 `exit` 退出。一次性命令返回 JSON，`--compact` 方便管道处理，例如 `ayla --compact profile me | jq -r .id`；持续监听命令每行输出一个事件，Ctrl-C 结束。

## 测试

```bash
uv sync --extra test --extra voice
.venv/bin/python -m pytest
```

完整双人语音测试可设置 `AYLA_TEST_LIVEKIT_SERVER_BIN` 为本机 LiveKit Server 可执行文件的路径，测试会用临时密钥和回环地址启动独立房间。未设置时，pytest 会标明该项跳过。

在 Spark 的 Linux ARM64 上，正式入口已实测 HTTPS 登录、令牌续期和各目录的只读访问。隔离环境中验证了双账号实时收发和幂等重试、图片从 MinIO 下载后与原图逐字节一致、双端通过 LiveKit 收发音轨，以及向 SRS 推流并录下同一条直播。语音测试使用生成的音频，麦克风和扬声器效果取决于使用端的设备。
