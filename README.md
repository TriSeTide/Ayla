<div align="center">
  <img src="design/brand/logo-on-pink.svg" width="112" alt="Ayla logo" />
  <h1>Ayla</h1>
  <p><strong>爱莉的家 · 多端社交应用</strong></p>
  <p>把群聊、私聊、语音、直播、帖子和桌游，放进同一个客厅。</p>
</div>

---

**Ayla** 是面向爱莉（Elysium）的多端社交应用。它把「群聊」作为主页：每个群都是一个小世界，群内有自己的聊天、语音房、直播间、帖子和桌游；群外则提供跨群的语音 / 直播 / 帖子 / 桌游聚合、私聊与消息中心、全局搜索和个人空间。

爱莉在 Ayla 里不是一个外挂机器人，而是一个真实用户：可以被私聊、被 @、加入群聊、参与语音、开播和玩桌游。应用本身只负责承载与投影她来自 Elysium / DSH 的内容，**不生成爱莉的第一人称内容，也不保存她的人格与记忆**。

> **命名说明**：仓库和代码里仍会出现 `Elysia` / `elysia-backend` / `elysia_bridge` 等命名，它们指这套应用的后端包名以及与爱莉的对接层，不是另一个独立前端。

> **当前状态**：Web 与 Flutter 客户端已用于日常迭代；桌游目前是房间框架（玩法本体待接入）；语音质量与爱莉在语音 / 直播场景的深度联动仍在持续完善。详见 [项目状态与边界](#项目状态与边界)。

## 目录

- [功能一览](#功能一览)
- [系统架构](#系统架构)
- [技术栈](#技术栈)
- [仓库结构](#仓库结构)
- [快速开始](#快速开始)
- [配置说明](#配置说明)
- [接口地图](#接口地图)
- [测试](#测试)
- [构建与发布](#构建与发布)
- [部署](#部署)
- [设计系统](#设计系统)
- [文档索引](#文档索引)
- [项目状态与边界](#项目状态与边界)
- [安全与隐私](#安全与隐私)
- [参与开发](#参与开发)
- [许可证](#许可证)

## 功能一览

| 模块 | 能力 |
|---|---|
| **群聊主页** | 群卡片 / 列表双布局、动态封面轮播、未读与语音 / 直播 / 桌游状态角标；宽屏为 Discord 风格服务器栏 + 频道侧栏 + 内容区三列布局 |
| **群内场景** | 聊天、语音、直播、帖子、桌游五个子场景；子群切换、群资料、群公告、成员角色、禁言、入群申请 / 邀请、退出 / 解散 |
| **私聊与消息中心** | 一对一私聊、会话置顶 / 隐藏、未读聚合、好友申请、群申请 / 邀请审批、全站红点 |
| **富消息** | 文本、图片、语音、视频、文件、表情包、引用回复、@ 提及、戳一戳、分享卡片；已读回执、限时撤回、typing 状态、幂等发送 |
| **语音房** | 频道创建 / 加入 / 离开、LiveKit 多人语音、成员 presence 心跳、房内文字消息、静音与音量控制、断线重连 |
| **直播** | SRS RTMP 推流、HLS / HTTP-FLV 播放、开播控制台、实时弹幕（WebSocket）、观众列表、宽屏侧栏 / 窄屏覆盖层、迷你播放器与全屏 |
| **帖子与收藏** | 信息流、帖子详情、评论、图片 / 视频、可见性（公开 / 好友 / 群成员）、收藏与取消收藏 |
| **桌游** | 桌游室创建 / 列表 / 加入 / 离开与成员管理；玩法本体尚未实现 |
| **搜索与个人页** | 用户、群聊、帖子、直播、语音房、桌游室六类聚合搜索；我的发帖、直播间、正在玩的桌游、收藏页 |
| **爱莉接入** | 爱莉 profile 绑定、DSH 主动拨入的 WebSocket 通道、入站 outbox 序号、ack / resume、回复幂等落库 |
| **发布更新** | 客户端更新清单、Windows 覆盖更新、Android 安装包更新、iOS 安装页跳转；发布脚本与服务端 manifest |
| **多端** | 响应式 Web SPA；Flutter Windows / Android / iOS 客户端；Ayla CLI（DSH 插件 / MCP / 交互式 REPL） |

## 系统架构

```mermaid
flowchart LR
    subgraph Clients[客户端]
        W[Web SPA<br/>React 18]
        F[Flutter<br/>Windows / Android / iOS]
        C[Ayla CLI<br/>DSH / MCP / REPL]
    end

    subgraph Edge[入口]
        N[Nginx / FRP]
    end

    subgraph App[Ayla 后端]
        A[Django + Channels<br/>REST / WebSocket]
    end

    subgraph Data[数据与媒体]
        DB[(MySQL 8 / SQLite)]
        R[(Redis 7)]
        S[(MinIO / S3)]
    end

    subgraph Media[实时媒体]
        LK[LiveKit SFU<br/>语音]
        SRS[SRS 5<br/>直播推流 / 拉流]
    end

    E[Elysium / DSH]

    W --> N
    F --> N
    C --> N
    N --> A
    A --> DB
    A --> R
    A --> S
    A --> LK
    A --> SRS
    A <-->|/ws/elysia-bridge/| E
```

- **REST + WebSocket 同源**：除健康检查外，所有业务接口收敛在 `/api/v1` 下；实时通道走 `/ws/`。
- **媒体面与业务面分离**：语音媒体走 LiveKit SFU，直播媒体走 SRS；Django 只负责鉴权、状态与 token / 地址签发。
- **爱莉通道**：DSH 主动拨入 `/ws/elysia-bridge/`，后端按 outbox 序号投递用户消息；爱莉回复经同一通道幂等落库并广播到聊天 WebSocket。
- **多端同构**：Web 是第一视觉基准；Flutter 按同一路由、状态机与视觉 token 复刻；CLI 复用同一套 REST / WS 契约。

## 技术栈

| 层 | 技术 |
|---|---|
| **后端** | Python 3.11+、Django 5.2、Django REST Framework、Channels 4、Daphne、SimpleJWT |
| **数据** | MySQL 8（生产）/ SQLite（本地默认）、Redis 7（缓存 / channel layer / presence）、MinIO / S3 |
| **实时** | WebSocket（Channels + Redis channel layer）、JWT 鉴权、心跳与断线补发 |
| **语音** | LiveKit 自托管 SFU；客户端使用 LiveKit WebRTC，媒体走单 UDP 端口（FRP 穿透场景） |
| **直播** | SRS 5：RTMP 推流、HLS / HTTP-FLV 播放、HTTP API 状态查询 |
| **Web** | React 18.3、Vite 5.4、TypeScript 5.6、Zustand 4.5、React Router 6、Framer Motion、hls.js |
| **Flutter** | Flutter 3.47、Dart 3.9+、Riverpod、go_router、dio、media_kit / video_player、livekit_client |
| **CLI** | Python 3.11+、httpx / websockets；同时提供 DSH bundle 与 stdio MCP server |
| **部署** | Docker Compose、Nginx、FRP；前端静态产物由 Nginx 直出 |

Web 端没有使用 UI 组件库或 Tailwind：全部界面为手写 React 组件 + CSS 变量。视觉 token、组件配方与动效纪律集中在本仓库的 [设计规范](docs/design.md)。

## 仓库结构

```text
Ayla/
├── backend/                 # Django 后端：REST / WebSocket / 桥接 / 媒体 / 发布清单
│   ├── apps/                # accounts chat media emoji elysia_bridge voice live
│   │                        # posts boardgame search favorites releases common
│   ├── config/              # settings / asgi / urls
│   ├── tests/               # 契约测试
│   ├── launcher.py          # 一键启动（自动迁移 + 端口检查）
│   └── README.md            # 后端接口、配置与测试详情
├── web/                     # React + Vite + TypeScript 响应式 SPA
│   ├── src/                 # pages / components / stores / hooks / ws / livekit / player
│   └── README.md            # 前端路由、状态、组件与契约细节
├── flutter/                 # Flutter 多端客户端（Windows / Android / iOS）
│   ├── lib/                 # pages / widgets / state / core / player / audio / theme
│   ├── third_party/         # 有意的 vendor 补丁（flutter_webrtc / media_kit_video）
│   └── README.md            # 构建、运行与平台说明
├── cli/                     # Ayla CLI（Git 子模块：dsh-trickster-contraption）
├── docs/                    # 设计、计划、架构、运维、报告与发版记录
├── deploy/                  # 生产部署手册与脱敏示例配置
├── design/brand/            # Ayla 品牌标识与 SVG 源文件
├── nginx/                   # 本地拉流入口的 Nginx 配置
├── scripts/                 # publish_release.py 客户端发布工具
├── docker-compose.yml       # MySQL / Redis / MinIO / SRS / Nginx 本地编排
├── srs.conf                 # SRS 本地配置
└── start_ayla.bat           # Windows 后端一键启动
```

> `certs/`、`.env`、`backend/runtime/`、`node_modules/`、`flutter/build/` 等为本地生成或运行时目录，已在 `.gitignore` 中排除。

## 快速开始

### 环境要求

| 工具 | 版本 | 用途 |
|---|---|---|
| Python | 3.11+（开发机实际使用 3.13） | 后端 / CLI |
| Node.js | 20+（Web；建议 22）；24.9+（CLI 的 DSH 插件） | Web 前端 / CLI 插件 |
| npm | 随 Node.js | Web 依赖与脚本 |
| Flutter | 3.47+ | Windows / Android / iOS 客户端 |
| Docker Desktop / Docker Engine | 含 Compose 插件 | Redis / MinIO / SRS 等基础设施 |
| mkcert | 任意较新版本 | Web 本地 HTTPS（麦克风需要安全上下文） |
| OBS / ffmpeg | 可选 | 直播推流测试 |

### 1. 获取代码

```bash
git clone --recurse-submodules https://github.com/TriSeTide/Ayla.git
cd Ayla
```

如果克隆时没有带子模块：

```bash
git submodule update --init --recursive
```

### 2. 启动基础设施

聊天与账号的最小闭环只需要 Redis：

```bash
docker compose up -d redis
```

需要媒体上传 / 直播时，再启动 MinIO / SRS：

```bash
docker compose up -d minio srs
```

> 本地开发默认使用 SQLite，不需要启动 MySQL。生产环境再按 [部署手册](deploy/部署运行手册.md) 切换到 MySQL 8。
>
> 语音房依赖 LiveKit，Compose 不包含 LiveKit 服务；本地如需验证语音，请按 [LiveKit 单 UDP 端口方案](docs/operations/livekit-单udp端口方案.md) 启动或配置 `LIVEKIT_*` 环境变量。

### 3. 启动后端

Windows（PowerShell）：

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
python launcher.py
```

macOS / Linux：

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
python launcher.py
```

- 默认地址：`http://127.0.0.1:8100`
- 启动器会自动执行数据库迁移，并检查端口占用（不会偷偷起第二个实例）
- 健康检查：`GET http://127.0.0.1:8100/api/v1/health/live/`
- Windows 也可以直接双击仓库根目录的 `start_ayla.bat`（需先创建好 `backend/.venv`）
- 默认使用 SQLite + 本机 Redis；如启用 MinIO，请让 `.env` 的 `S3_ACCESS_KEY` / `S3_SECRET_KEY` 与 Compose 的 MinIO 账号一致

### 4. 启动 Web

Vite 开发服务器默认使用 HTTPS，因为手机端访问麦克风需要安全上下文。首次运行先生成本地证书：

```powershell
# 在仓库根目录执行（certs/ 已被 gitignore）
New-Item -ItemType Directory -Force certs
mkcert -cert-file certs/cert.pem -key-file certs/key.pem localhost 127.0.0.1 "::1" 192.168.1.10
```

然后：

```powershell
cd web
npm install
npm run dev
```

- 打开 `https://localhost:5173`
- 开发代理：`/api` → `http://127.0.0.1:8100`，`/ws` → `ws://127.0.0.1:8100`，`/minio` → MinIO
- 如证书不存在，Vite 会读取 `certs/key.pem` / `certs/cert.pem` 失败；这是有意的安全上下文要求

### 5. 运行 Flutter 客户端

```powershell
cd flutter
flutter pub get
flutter run -d windows
```

Android 真机 / 模拟器：

```powershell
flutter devices
flutter run -d <device-id>
```

- 未传 `AYLA_API_BASE` 时，Windows / iOS 模拟器默认连 `http://127.0.0.1:8100`，Android 模拟器默认连 `http://10.0.2.2:8100`
- 真机调试需要让客户端连到开发机局域网地址：

```powershell
flutter run -d <device-id> --dart-define=AYLA_API_BASE=http://<开发机局域网IP>:8100
```

### 6. 使用 Ayla CLI

```powershell
cd cli
python -m pip install -e .
ayla --help
ayla login
ayla
```

CLI 同时提供：

- `ayla`：常驻交互式 REPL
- `ayla exec "..."`：一次性命令
- `ayla mcp`：stdio MCP server
- DSH 插件包 `@elysium/trickster-contraption`

详见 [cli/README.md](cli/README.md)。

## 配置说明

### 后端（`backend/.env`）

完整变量与默认值见 [backend/.env.example](backend/.env.example) 和 [backend/README.md](backend/README.md)。本地开发只需要关注：

| 变量 | 默认 | 说明 |
|---|---|---|
| `DEBUG` | `true` | 生产必须为 `false` |
| `SECRET_KEY` | 开发占位值 | 生产必须显式设置 |
| `ALLOWED_HOSTS` | `*` | 生产按域名收紧 |
| `DB_ENGINE` / `DB_NAME` / `DB_*` | SQLite | 生产切 MySQL 8 |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` | Channel layer / 缓存 / presence |
| `JWT_ACCESS_MINUTES` / `JWT_REFRESH_DAYS` | 30 / 7 | access / refresh 有效期 |
| `EMAIL_*` | console backend | 注册验证码邮件；生产配置 SMTP |
| `S3_STORAGE_BACKEND` / `S3_*` | `s3` / 本机 MinIO | 媒体对象存储 |
| `LIVEKIT_API_KEY` / `LIVEKIT_API_SECRET` / `LIVEKIT_WS_URL` | 空 | 语音房与媒体 token |
| `SRS_API_URL` / `SRS_RTMP_URL` / `SRS_PLAY_URL` | 本机 SRS | 直播状态查询与地址 |
| `LIVE_PULL_BASE_URL` / `LIVE_PULL_HOST` / `LIVE_PULL_PORT` | 空 / 部署值 | 直播拉流实际入口（按部署网络调整） |
| `AYLA_RELEASES_DIR` / `AYLA_RELEASES_PUBLIC_BASE` | `runtime/releases` / `/releases` | 客户端更新清单目录与下载前缀 |

### Web（`web/.env`）

| 变量 | 默认 | 说明 |
|---|---|---|
| `VITE_API_BASE_URL` | 空 | 生产 API 根地址；留空走 Vite 同源代理 |
| `VITE_WS_BASE_URL` | 空 | 生产 WebSocket 根地址 |
| `VITE_DEV_PROXY_TARGET` | `http://127.0.0.1:8100` | 仅开发用代理目标 |

### Flutter

| 变量 / 参数 | 默认 | 说明 |
|---|---|---|
| `AYLA_API_BASE` | `http://127.0.0.1:8100`（Android 模拟器 `10.0.2.2`） | 编译期注入的服务根地址，不含 `/api/v1` |
| `AYLA_UPDATE_CHANNEL` | `stable` | 客户端更新渠道（`stable` / `beta`） |

发布构建示例：

```powershell
flutter build windows --release --dart-define=AYLA_API_BASE=https://<backend-host>
```

### CLI

| 变量 | 默认 | 说明 |
|---|---|---|
| `AYLA_BASE_URL` | 本机后端 | REST API 根地址，包含 `/api/v1` |
| `AYLA_CONFIG_DIR` | 用户配置目录 | 隔离的 CLI 配置目录，便于多账号 / 测试 |

## 接口地图

所有 REST 接口以 `/api/v1` 为前缀，除健康检查外均使用 JWT 鉴权：

| 前缀 | 域 |
|---|---|
| `/auth/`、`/me/`、`/users/`、`/friends/` | 注册 / 登录 / 邮箱验证码 / 资料 / 好友 / 用户搜索 |
| `/chat/conversations/` | 私聊、群聊、子群、消息、已读、撤回、typing、群管理、申请 / 邀请 |
| `/media/` | 三步上传、媒体 descriptor、原文件 / 缩略图 / 波形 |
| `/emoji/` | 表情包、收藏、群表情包、检索 |
| `/voice/` | 语音频道、加入 / 离开 / 心跳、成员、房内文字、媒体 token |
| `/live/` | 直播频道、开播 / 下播、状态、观众、弹幕 |
| `/posts/` | 帖子信息流、详情、评论、浏览记录 |
| `/boardgame/` | 桌游室、加入 / 离开、成员管理 |
| `/search/` | 用户 / 群 / 帖子 / 直播 / 语音 / 桌游聚合搜索 |
| `/favorites/` | 收藏列表、状态、取消收藏 |
| `/elysia/` | 爱莉 profile、通道健康与探测 |
| `/updates/` | 客户端更新检查 |

WebSocket 通道：

| 路径 | 用途 |
|---|---|
| `/ws/presence/?token=<jwt>` | 在线状态与心跳 |
| `/ws/chat/?token=<jwt>` | 会话订阅、消息、已读、撤回、typing、断线补发 |
| `/ws/voice/?token=<jwt>` | 语音频道状态广播 |
| `/ws/live/<channel_id>/?token=<jwt>` | 直播弹幕 |
| `/ws/elysia-bridge/?token=<jwt>` | DSH ↔ Ayla 的爱莉通道 |

## 测试

测试均可在没有真实 MySQL / Redis / MinIO 的情况下运行：

```powershell
# 后端（pytest + Django 测试 settings：内存 SQLite / InMemory channel layer / FakeStorage）
cd backend
.\.venv\Scripts\python.exe -m pytest

# Web（Vitest + jsdom；Windows 下默认串行）
cd ../web
npm test
npm run build

# Flutter（widget / 状态机测试）
cd ../flutter
flutter test

# CLI
cd ../cli
python -m pytest
```

## 构建与发布

### Web

```powershell
cd web
npm run build
```

产物在 `web/dist/`。生产环境将 `dist/` 发布到 Nginx 静态根；API / WS 走同源反向代理。

### Flutter 客户端

客户端发布由 [scripts/publish_release.py](scripts/publish_release.py) 统一完成：构建 → 上传产物 → 原子替换 manifest → 可选地更新服务器后端。

```powershell
python scripts/publish_release.py all --version 1.2.4 --build <build-number> --notes-file docs/releases-1.2.4.md --platforms windows,android
```

- Windows：生成 zip 覆盖更新包，客户端下载校验后通过用户态脚本覆盖并重启
- Android：生成 APK，走系统安装器
- iOS：打开 `install_url`（`itms-services://`），受 Apple 签名与分发限制
- 更新检查接口：`GET /api/v1/updates/check/`
- 完整流程、服务器目录与回滚方法见 [客户端发布与更新](docs/operations/客户端发布与更新.md)

### 后端

生产后端由 `daphne config.asgi:application` 承载；发布脚本的 `deploy-backend` 子命令会通过 git bundle 更新服务器代码并重建 `backend` 容器。手工部署与容器细节见 [部署运行手册](deploy/部署运行手册.md)。

## 部署

生产环境采用半容器化部署：Nginx 终结 TLS 并直出 Web 静态文件，Daphne 提供 REST / WebSocket，MySQL / Redis / MinIO / SRS / LiveKit 作为独立服务运行，公网入口通过 FRP 与 Cloudflare 组合暴露。

```text
Browser / Flutter / CLI
        │ HTTPS / WSS
        ▼
      Nginx
        ├── /               → web/dist
        ├── /api, /ws       → Daphne :8100
        ├── /minio          → MinIO
        ├── /live           → SRS
        └── /releases       → 客户端安装包与 manifest

Daphne ── MySQL / Redis / SRS / LiveKit
```

部署相关的实际域名、证书与密钥只存在于服务器环境，不进入仓库。配置模板与已知坑位见：

- [deploy/README.md](deploy/README.md)
- [部署运行手册](deploy/部署运行手册.md)
- [LiveKit 单 UDP 端口方案](docs/operations/livekit-单udp端口方案.md)

## 设计系统

Ayla 的视觉主题是 **「千禧冰樱 / Y2K Frost」**：冰蓝到樱花粉的极光渐变、磨砂玻璃卡片、hot pink 身份辉光，以及克制的 200–500ms 动效。

- 唯一事实源：[docs/design.md](docs/design.md)
- 关键色：冰蓝 `#BDD4E9`、樱粉 `#FCD8FF`、辉光 `#F796FF`、主文字 `#465B92`
- 字体：Fredoka（展示）、Nunito（正文）、Space Grotesk（时间与数据）
- 宽屏与窄屏是一等公民的两种形态：`≤768px` 为底部五 tab 的窄屏布局，`>768px` 为 TopNav + 三列桌面布局
- 组件材质与交互参考 Auroraqua-UI（固定版本见 design.md §0），但颜色、字体、气泡、在线光环全部保留 Ayla 自己的 token

修改任何 Web 界面或 Flutter 页面前，请先阅读设计规范；不要从截图或记忆里自由发挥。

## 文档索引

| 文档 | 内容 |
|---|---|
| [docs/design.md](docs/design.md) | 视觉设计规范（token / 组件 / 布局 / 动效 / 可访问性） |
| [backend/README.md](backend/README.md) | 后端接口、数据模型、环境变量与契约测试 |
| [web/README.md](web/README.md) | Web 前端路由、状态、组件、WS 协议与历史里程碑 |
| [docs/flutter/06-开发步骤.md](docs/flutter/06-开发步骤.md) | Flutter 复刻开发步骤与验收点 |
| [docs/flutter/01-web现状盘点.md](docs/flutter/01-web现状盘点.md) | Web 页面 / 组件 / API / WS 的事实基线 |
| [docs/architecture/](docs/architecture/) | 媒体存储、分页、语音切换、失败恢复等架构决策 |
| [docs/operations/](docs/operations/) | 部署、证书、客户端发布、媒体过期、LiveKit 等运维手册 |
| [deploy/README.md](deploy/README.md) | 生产部署拓扑、端口、证书与常见坑位 |
| [docs/releases-1.2.4.md](docs/releases-1.2.4.md) | 最新客户端版本更新说明 |
| [cli/README.md](cli/README.md) | Ayla CLI / MCP / DSH 插件说明 |

> 模块 README 保留了各阶段里程碑记录；涉及当前运行行为时，以源码与 `docs/operations/` 中的最新手册为准。

## 项目状态与边界

| 能力 | 状态 |
|---|---|
| 账号、好友、群聊、私聊、消息、媒体、表情包 | 可用 |
| Web 双形态（窄屏 / 宽屏） | 可用，日常迭代 |
| Flutter Windows / Android | 可用；发布走统一更新清单 |
| Flutter iOS | 工程与页面已落地；构建 / 分发依赖 macOS / Xcode 与 Apple 签名 |
| 语音房 | LiveKit 媒体面已接通；特定 FRP 隧道部署下仍有丢包与音质治理工作 |
| 直播 | SRS 推流 / HLS / HTTP-FLV / 弹幕可用 |
| 桌游 | 房间框架可用，玩法本体未实现 |
| 爱莉桥接 | DSH ↔ Ayla 通道已接通；爱莉在语音 / 直播场景的深度联动仍在推进 |
| CLI | 可用；作为 Git 子模块独立发版 |

### 已知边界

- **不生成爱莉的内容**：应用只投影她自己的意识实例经通道投递的消息；应用代码不伪造爱莉的第一人称发言。
- **不保存爱莉的记忆 / 人格**：这些属于 Elysium；Ayla 只保存应用内身份映射与对话投影。
- **桌游不是完整游戏**：当前只有房间、成员和加入 / 离开生命周期，具体玩法与 AI 玩家未接入。
- **iOS 不自签**：客户端只能打开 `install_url`，实际安装受 Apple 签名与设备管理策略约束。
- **生产域名已脱敏**：仓库中的部署示例使用 `example.com` 等占位值；真实配置只在服务器。

## 安全与隐私

- **JWT**：access + refresh 双令牌，refresh 轮换；WebSocket 握手同样校验 JWT。
- **对象级权限**：会话成员、群角色、媒体访问权、收藏 / 帖子可见性均在服务端校验，越权返回 403 / 404，不泄露资源存在性。
- **媒体**：MinIO / S3 私有对象；按需签名访问；上传做 MIME、文件头、大小与哈希校验；聊天媒体有独立的过期与清理策略。
- **直播**：`stream_key` 仅频道 owner 可见，观众只拿到播放地址。
- **密钥**：`.env`、`certs/`、`backend/runtime/`、服务 credential 均被 `.gitignore` 排除；请勿把真实密码、token、证书或服务器地址提交到仓库。

## 参与开发

1. **先读规范**：Web / Flutter 的所有视觉改动以 [docs/design.md](docs/design.md) 为准；Flutter 侧同时遵循 [Flutter 开发步骤](docs/flutter/06-开发步骤.md) 中的平台与验收纪律。
2. **保持契约**：前端只通过 Ayla 后端的 `/api/v1` 与 `/ws/` 访问数据；不要绕过后端直连 Elysium。
3. **改完即测**：至少运行受影响端的测试与构建；跨端改动同时检查 Web 与 Flutter 的窄屏 / 宽屏两种形态。
4. **不要提交本地状态**：`.env`、`certs/`、`node_modules/`、`flutter/build/`、`backend/runtime/` 都不属于源码。
5. **文档同步**：接口、部署或发布流程变化时，同步更新对应 README / operations 文档。

## 许可证

本仓库目前未附带开源许可证文件。除非仓库维护者另行书面授权，默认保留所有权利；引用、分发或商用前请先联系维护者。
