# 语音房与直播

命令中的频道 ID 来自 `ayla voice list` 或 `ayla live list` 的 `results[].id`。两个目录都支持 `--group-id`、`--visibility`、`--friends`、`--owner`、`--limit` 和 `--cursor`。下一页使用响应中的 `next_cursor`。语音目录可筛选有人房间，直播目录可筛选开播状态。

## 在 Linux 上通话

安装 CLI 的 `voice` 可选依赖以及系统的 FFmpeg、ffplay。麦克风模式使用 PulseAudio 或 PipeWire 的 PulseAudio 兼容服务。

```sh
ayla voice list --occupied
ayla voice create "自习室" --group 8
ayla voice members 7
ayla voice join 7
ayla voice join 7 --mic --device default
ayla voice join 7 --input ./intro.ogg --no-play
ayla voice join 7 --no-play --record-dir ./received
```

普通加入会收听房间，麦克风初始关闭。加 `--mic` 可直接开麦。`--input` 从本地文件推送音频，播完会退房。`--no-play --record-dir` 适合无声卡服务器，按发言人和轨道写出独立的 48 kHz 单声道 WAV。录音保存订阅到的原始轨道，本地调低扬声器音量只影响播放。

在带终端的会话中，输入 `mute`、`unmute` 可关闭或打开采集设备，`gain 1.2` 调节发言音量，`volume USER_ID 0` 将指定成员在本机静音，`members` 显示当前媒体参与者。`quit` 或 Ctrl-C 退出，关闭媒体、事件订阅并注销房间成员关系。房间内的说话者变化、成员事件和文字消息以逐行 JSON 输出。使用另一个终端也可以发消息或处理房主管理操作。

```sh
ayla voice history 7 --limit 30
ayla voice send 7 "讨论的是这里" --image ./photo.jpg
ayla voice send 7 --media-id EXISTING_IMAGE_ID
ayla voice update 7 "周末自习室"
ayla voice transfer 7 NEW_OWNER_USER_ID
ayla voice kick 7 MEMBER_USER_ID
ayla voice leave 7
```

CLI 通过 Ayla REST 加入，使用服务端颁发的 LiveKit 凭据传输音频，并在 `/ws/voice/` 订阅应用事件。音频连接失败会退房并报错。运行期间每 40 秒刷新成员关系。长时间通话中 LiveKit SDK 管理媒体重连；媒体连接最终断开时，重新运行 `voice join` 可领取新凭据。一个 Ayla 账号同时拥有一个语音房成员关系，从不同设备用同一账号加入新房会切换房间。

## 看直播、录制与弹幕

```sh
ayla live list --only-live
ayla live status 2
ayla live viewers 2
ayla live watch 2
ayla live watch 2 --format flv
ayla live watch 2 --output ./broadcast.mkv
ayla live watch 2 --events-only
ayla live history 2 --limit 30
ayla live send 2 "晚上好"
ayla live send 2 --image ./reaction.png
```

`watch` 通过房间 WebSocket 登记观看状态，打印弹幕和观看者变化。默认使用 ffplay 播放 HLS。加 `--output` 后由 FFmpeg 写入新文件，适合没有图形环境的 Linux。退出播放器、媒体播完或 Ctrl-C 会同时关闭房间订阅。录制使用目标目录内的临时文件，结束或手动中断后，有可读媒体数据才会发布到选定文件名；已存在的同名文件会受到保护。直播尚未开始时会留在房间等待，并显示 SRS 状态。开播后 HLS 的首个可用分片可能晚于在播状态，默认最多等待 30 秒，可用 `--startup-timeout 秒数` 调整。`--events-only` 可在没有播放器的环境中查看实时事件。房间事件连接短暂中断时会有限重试，断档可以用 `history` 补读。

## 频道所有者开播

```sh
ayla live create "周末直播" --description "游戏与闲聊" --cover-file ./cover.jpg
ayla live update 2 --title "周日直播"
ayla live addresses 2
ayla live start 2
ayla live push 2 ./programme.mp4
ayla live status 2
ayla live stop 2
```

`start` 和 `stop` 更新房间的发布状态。`push` 用 FFmpeg 从本地文件编码并推送到拥有者的 RTMP 地址，视频每秒生成关键帧，与 Ayla 的一秒 HLS 分片相配合；也可用 `addresses` 提供的地址和串流密钥在 OBS 开播。真正有无媒体流由 `status` 查询 SRS。`addresses` 会向当前终端打印凭据，应避免重定向到共享日志。普通频道详情和列表省略这些地址。`live delete ID`、`voice delete ID` 对应网页中的房主删除操作，由服务端校验权限与频道状态。

语音房与直播频道都可以用多次 `--allowed-group` 指定可见群。单独传入可见群列表时会采用群可见范围。公开或好友可见且同时选群时，额外传入 `--visibility public` 或 `--visibility friends`。群内创建语音房会把来源群保留在可见群内。群内创建直播默认也包含来源群，可传显式可见群列表替换，或在选择公开、好友可见时传 `--clear-groups` 清空群列表。

## 验证

语音、直播协议和媒体测试在 `tests/test_rooms.py` 与 `tests/test_rooms_voice.py`。HLS 录制和 RTMP 推流测试在回环地址运行，使用合成音频。双人语音验收可在装有 `livekit`、`livekit-api`、FFmpeg 和 LiveKit Server 的测试环境运行。它会创建临时密钥并启动一个独立的回环 LiveKit 实例。

```sh
AYLA_TEST_LIVEKIT_SERVER_BIN=/path/to/livekit-server python -m pytest -q tests/test_rooms*.py
```

2026-12-02 在 Spark Linux 上使用临时账号标识验证了媒体路径。两个独立的 CLI 语音连接通过回环 LiveKit Server 1.13.6 完成文件通话，接收端 WAV 含非静音样本，采样率为 48 kHz，两端均执行了退房。直播验收在临时 SRS 5 实例中完成，发送端推送 9 秒合成音视频，接收端通过 HTTP-FLV 录制，ffprobe 从结果文件中识别出 H.264 视频和 AAC 音轨。HLS 拉流另用本地测试播放列表完成录制。所有输入均为合成媒体；该次验收未使用物理麦克风、扬声器或生产频道。
