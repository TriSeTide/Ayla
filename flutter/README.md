# Ayla Flutter 客户端

Ayla 的 Flutter 多端客户端，以 `Ayla/web` 的 React 界面为视觉与交互基准，覆盖 Windows / Android / iOS。

> 视觉唯一事实源：[../docs/design.md](../docs/design.md)（千禧冰樱 / Y2K Frost）。
> 开发步骤与验收纪律：[../docs/flutter/06-开发步骤.md](../docs/flutter/06-开发步骤.md)。

## 技术栈

| 类别 | 技术 |
|---|---|
| 框架 | Flutter 3.47 / Dart 3.9+ |
| 状态 | flutter_riverpod |
| 路由 | go_router |
| HTTP | dio（401 刷新互斥 + 重放） |
| 实时 | web_socket_channel（chat / live / voice / presence 四通道） |
| 语音 | livekit_client + 平台音频栈 |
| 直播 | media_kit（Windows）/ video_player（Android / iOS） |
| 存储 | flutter_secure_storage、path_provider |
| 更新 | package_info_plus / crypto / archive / url_launcher |

## 目录

```text
flutter/
├── lib/
│   ├── main.dart              # 入口、主题、路由、预加载门
│   ├── router/                # go_router 路由表与守卫
│   ├── pages/                 # 登录、主页、群聊、语音、直播、帖子、桌游、消息、搜索、个人页
│   ├── widgets/               # 按域拆分的组件（chat / live / voice / posts / shell / base）
│   ├── state/                 # Riverpod providers / 目录与社交缓存
│   ├── core/                  # API、WS、媒体、存储、更新、平台能力
│   ├── audio/                 # 语音链路
│   ├── player/                # HLS 播放器
│   ├── theme/                 # token、字体、极光背景、页面转场
│   └── preview/               # 组件画布（视觉验收入口）
├── third_party/               # flutter_webrtc / media_kit_video 的本地补丁
├── test/                      # widget / 状态机 / 契约测试
└── pubspec.yaml
```

### 本地 vendor 补丁

`third_party/flutter_webrtc` 与 `third_party/media_kit_video` 不是随意拷贝的依赖，而是有明确原因的 Windows 补丁：

- `flutter_webrtc`：补上运行中切换音频输出设备的诊断回执，解决「日志显示已切耳机、声音仍在扬声器」的黑箱问题。
- `media_kit_video`：把进程级单例改为按 HWND 映射，支持 Windows 直播「脱离应用」的第二个 Flutter engine。

升级对应依赖时必须重新核对补丁；详见 `third_party/*/README-AYLA.md`。

## 环境要求

- Flutter 3.47+（`flutter --version` 自检）
- Windows 构建：Visual Studio 2022 + Desktop development with C++
- Android 构建：Android SDK 36 + JDK 17
- iOS 构建：macOS + Xcode（仅 macOS 可构建）
- 后端已启动；默认地址见下

## 运行

```powershell
cd flutter
flutter pub get
flutter run -d windows
```

Android：

```powershell
flutter devices
flutter run -d <device-id>
```

### API 地址

未传 `AYLA_API_BASE` 时：

- Windows / iOS 模拟器：`http://127.0.0.1:8100`
- Android 模拟器：`http://10.0.2.2:8100`

真机或远端构建需要显式注入：

```powershell
flutter run -d <device-id> --dart-define=AYLA_API_BASE=http://<开发机局域网IP>:8100
```

`AYLA_API_BASE` 只包含 origin，不包含 `/api/v1`；HTTP / WS / 媒体地址会从同一条 base 自动推导。

### 组件画布

视觉改动的验收入口是组件画布，不是 `@Preview`：

```powershell
flutter run -t lib/preview/component_gallery.dart -d windows
```

## 测试与静态检查

```powershell
# widget / 状态机 / 契约测试
flutter test

# 静态分析（当前 lib 下仍有 4 条既有 warning，暂不作为门禁）
dart analyze lib
```

## 构建

```powershell
# Windows
flutter build windows --release --dart-define=AYLA_API_BASE=https://<backend-host>

# Android
flutter build apk --release --dart-define=AYLA_API_BASE=https://<backend-host>

# iOS（仅 macOS）
flutter build ipa --release --dart-define=AYLA_API_BASE=https://<backend-host>
```

正式发版不要手工拷贝产物，使用仓库根目录的发布脚本：

```powershell
cd ..
python scripts/publish_release.py all --version 1.2.4 --build <build-number> --notes-file docs/releases-1.2.4.md --platforms windows,android
```

发版流程、manifest 契约、Windows 覆盖更新与 Android 安装器细节见
[../docs/operations/客户端发布与更新.md](../docs/operations/客户端发布与更新.md)。

## 平台注意

- **Windows**：自绘标题栏；直播支持独立置顶小窗；媒体播放使用 media_kit（mpv）。
- **Android**：语音播放使用 just_audio（系统 ExoPlayer），不使用 media_kit；返回键、安全区与前台保活按平台适配。
- **iOS**：语音播放使用 AVPlayer；直播全屏走原生播放器；构建与分发需要 Apple 签名。
- 宽屏元素按 125% 缩放设计，Windows 上看到的尺寸与 Web 端宽屏一致；不要以 100% 截图作为唯一视觉依据。

## 相关文档

- [Web 现状盘点](../docs/flutter/01-web现状盘点.md)
- [Flutter 开发步骤](../docs/flutter/06-开发步骤.md)
- [组件库清册](../docs/flutter/18-组件库清册.md)
- [客户端发布与更新](../docs/operations/客户端发布与更新.md)
- [设计规范](../docs/design.md)
