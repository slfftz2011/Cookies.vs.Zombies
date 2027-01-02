# Changelog

本文件记录 Cookies vs Zombies 的主要版本变更，格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

## [1.1.5] - 2027-01-02

修复版本：恢复按钮图标尺寸、存档编码化（不再明文），并加入音效/背景音乐。

- **修复按钮图标变小**（v1.1.2 引入的回归）：`tailwind.build.css` 原排在 `font-awesome.min.css` 之前，Font Awesome 的 `.fa{font-size:inherit}` 以同优先级靠后覆盖了 Tailwind 工具类，导致主按钮大蛋糕图标（`text-[clamp(70px,28vw,160px)]`）从 160px 缩到 16px、背包空格子（`text-4xl`）缩到 16px。现调整为 Font Awesome → Tailwind 构建期 CSS → 站点样式的加载顺序，恢复 160px / 36px。
- **存档不再明文**：新增 `www/savecodec.js`，存档 payload 编码为 `CVZ1.<base64>.<fnv1a校验和>`（XOR 混淆 + Base64 + FNV-1a 32 位校验），`localStorage`、原生 Preferences 与导出文本均不再以明文 JSON 出现；被随手篡改的编码存档在读档时被拒绝。**注意：这是防直接阅读/防随手改的混淆编码，不是密码学意义上的加密。**
  - 兼容旧档：不带 `CVZ1.` 前缀的旧明文存档照常读取，下一次保存自动转为新格式。
  - 导出文件名从 `.json` 改为 `.cvzsave`；导入同时接受新编码与旧明文格式。
- **音效 / 背景音乐**：新增 `www/sfx.js`，全部用 Web Audio 合成（点击/购买/升级/失败/正面事件/负面事件 6 种音效 + 五声音阶琶音背景音乐），不引入任何外部音频文件（CSP 友好）。底栏新增「音效 / 音乐」开关，状态随存档持久化（`soundOn` / `musicOn`）；受浏览器自动播放策略限制，首次交互后音频才会真正出声。
- Font Awesome 子集更新为 41 个图标（CSS 2,037 字节 + woff2 6,236 字节）。
- 回归测试：新增 `tests/test_v115.py`（31 项），总断言增至 **495 项**（12 支脚本）；`test_v113.py` 子集断言改为按源码动态统计。

## [1.1.4] - 2027-01-02

安全加固版本：为页面加上内容安全策略（CSP），把脚本、样式、字体、图标与网络请求收紧到最小必要范围。

### Added

- **CSP meta**（`<meta http-equiv="Content-Security-Policy">`，`www/index.html` head，位于所有资源引用之前）：
  - `default-src 'self'`、`script-src 'self'`（无 `'unsafe-inline'` / `'unsafe-eval'`）、`style-src 'self' 'unsafe-inline'`（页面有内联 style 属性与 JS 设置样式）、`img-src 'self' data:`、`font-src 'self'`、`media-src 'self'`、`object-src 'none'`、`base-uri 'self'`、`form-action 'none'`；
  - `connect-src 'self' https://api.github.com ipc://localhost http://ipc.localhost`：仅放行“检查更新”使用的 GitHub 公共 API，并为 Pake/Tauri 桌面壳的 IPC 预留地址。
- 新增回归测试 `tests/test_v114.py`：校验 CSP 指令与页面无内联脚本 / 事件属性 / `eval`，并在浏览器中验证正常流程 0 违规、检查更新放行、外部 `fetch` 被拦截、动态内联脚本与内联 `onclick` 被拦截。

### Changed

- 桌面壳（Pake/Tauri）通过页面自身 CSP 运行：静态资源与页面的 `'self'` 同源，IPC 地址已在 `connect-src` 中显式列出；外链为普通跳转，不受 CSP 限制。
- README 与版本规划补充 CSP 说明；版本号同步至 1.1.4。

### Notes

- Android WebView 真机尚未验证：Capacitor 的桥接与插件调用由原生侧注入，不走页面 `script-src`，但建议作者在真机上确认“检查更新”与“获取最新版本”（Capacitor Browser）仍可用。

## [1.1.3] - 2027-01-02

工程优化版本：Font Awesome 从全量 108KB 裁剪为仅含实际使用图标的 8KB 子集，并修复了一个不存在的图标类。

### Changed

- **Font Awesome 子集化**：新增 `scripts/build_fontawesome.py`，扫描 `www/index.html` 与 `www/*.js` 中实际使用的 `fa-*` 图标，从 `vendor/font-awesome/4.7.0/` 的全量源裁出子集：
  - `www/font-awesome.min.css`：30,994 → 1,929 字节，只含 `.fa` 基础样式与 38 个图标规则；
  - `www/fonts/fontawesome-webfont.woff2`：77,160 → 5,992 字节，只保留对应字形；
  - `@font-face` 只保留 woff2 一种格式（移除页面并不存在的 eot / woff / ttf / svg 引用），并加上 `font-display:block`。
  - 两项合计约 108KB → 7.9KB（减少约 100KB）。
- `vendor/font-awesome/4.7.0/` 保留全量原始文件作为构建源（不参与 APK / 桌面端 / Pages 打包）。
- `package.json` 新增 `build:icons`、`check:icons` 脚本；`checks.yml` 增加图标子集校验步骤，路径过滤补充 `scripts/**` 与 `vendor/**`。

### Fixed

- 背包空闲格子图标从 `fa-box-open` 改为 `fa-square-o`：`fa-box-open` 属于 Font Awesome 5，4.7 中不存在，之前该位置实际渲染为空白。

### Added

- 新增回归测试 `tests/test_v113.py`：校验子集体积与引用、不存在的类已清理，以及桌面/移动端字体加载与图标渲染。

## [1.1.2] - 2027-01-02

工程优化版本：把 407KB 的 Tailwind 浏览器运行时换成构建期生成的 CSS，并补上 ESLint 与 CI 校验。

### Changed

- **Tailwind 改为构建期生成**：新增 `tailwind.config.js`（扫描 `www/index.html` 与 `www/*.js`，沿用原主题色与字体）与 `www/tailwind.input.css`，由 `npm run build:css` 输出压缩后的 `www/tailwind.build.css`（约 16KB，gzip 约 4KB）。
- 页面改为直接引用 `tailwind.build.css`，删除 `www/tailwind.min.js`（407KB）；控制台不再出现 Tailwind“不应在生产环境使用 CDN 脚本”的警告，首屏无需先解析 400KB JS 再生成样式。
- `www/config.js` 只保留应用元信息，主题配置移入 `tailwind.config.js`。
- `package.json` 脚本调整：`build` 改为 `npm run build:css`，新增 `build:css`、`watch:css`、`lint`；`devDependencies` 增加 `tailwindcss`、`eslint` 与 `globals`，并提交 `package-lock.json`。
- 发布流程文档补充 CSS 重建步骤；`checks.yml` 在推送/PR 时运行 `npm run lint`、重建 CSS 并校验提交的 `www/tailwind.build.css` 与源码一致。

### Added

- 新增 ESLint 9 扁平配置 `eslint.config.js`（针对“无打包全局脚本”结构关闭 `no-undef` / `no-unused-vars`，启用重复声明、重复键、不可达代码等规则）。
- 新增 `.github/workflows/checks.yml` 校验工作流。
- 新增回归测试 `tests/test_v112.py`：校验运行时已移除、体积、无警告、主题色 / 任意值 / JS 动态类名在桌面与移动端的计算样式。
- 主题配置从 `www/config.js` 迁移到仓库根目录的 `tailwind.config.js`。

## [1.1.1] - 2027-01-01

补丁版本：修复点击漂浮文字定位，新增应用内存档管理，补齐协作与测试文档。

### Added

- **存档管理**（页面底部“存档管理”按钮）：查看当前存档摘要，**下载存档文件**、**复制存档文本**、**导入存档文件**、**重置存档**。重置需在 4 秒内二次点击确认，避免误触。
- 导入存档统一经过白名单清洗：只接受合法的数值范围、存在的商品与合法 buff 字段；过期或残缺的限时效果会被丢弃，超叠加上限的数量收敛到 `maxStack`，未知字段忽略；`cheatFlag` 永不由存档恢复，普通模式导入后事件仍锁定开启。
- 新增 `CONTRIBUTING.md`、Issue 模板（问题反馈 / 功能建议）与 Pull Request 模板。
- 自动化回归测试脚本纳入仓库 `tests/` 目录，支持通过 `CVZ_BASE_URL`、`CVZ_REPO` 指定被测地址与仓库路径。

### Fixed

- **点击漂浮文字现在跟随点击位置上升**：修复移动端 `touchstart` 没有 `clientX/clientY` 导致文字固定在同一位置的问题；曲奇按钮建立自身定位上下文，文字以点击点为中心向上飘并淡出；键盘触发或无坐标事件回退到按钮中心。

### Changed

- 存档读取改走统一清洗逻辑（`sanitizeSaveData` / `applySaveData`），与导入共用同一套校验。
- 初始状态由 `createDefaultState()` 生成，重置存档与开始新档共用同一份默认值。

## [1.1.0] - 2027-01-01

首个面向普通玩家的可玩正式版（v1.1.0）。

### Added

- 应用内**关于页**：显示当前版本、玩法简介、MIT 许可、GitHub 仓库与问题反馈链接。
- 关于页支持**检查更新**与**获取最新版本**：读取 GitHub 最新正式版 Release 并与当前版本比较，发现新版本时列出 Android / Windows 7 / Windows 下载入口；网络或接口限流时给出提示并保留发布页链接。
- 新增 `www/config.js` 应用元信息（`APP_VERSION`、仓库地址等），关于页与构建校验共用同一版本号。
- 新增 `README.md`、`LICENSE`（MIT）、`CHANGELOG.md`。
- 新增解锁进度提示：未到 10 级时显示“当前 X 级，还差 N 级”。
- 新玩家首次进入时在聊天区显示新手指引。
- APK 构建改为正式 `assembleRelease` 包：`versionName` / `versionCode` 由 tag 自动写入，注入固定 release 签名，并在 CI 中用 `jarsigner` 与 `apksigner` 校验签名。
- CI 在构建前校验 `tag`、`package.json`、`www/config.js` 的版本号一致。

### Changed

- 随机事件对所有普通玩家**锁定开启**：不再显示事件开关按钮，旧存档里的关闭状态读档后自动恢复开启。
- 关于页版本号、Android `versionName`、桌面安装包文件名统一由版本配置驱动。
- 精简 Windows 7 工作流中重复的 Pake 构建步骤。
- 普通玩家指令仅保留 `/help` 并在其中注明作弊未开启。

### Security

- **移除全局 `var isDev` 可写开关**：控制台设置 `window.isDev = true` 不再解锁任何作弊功能。
- 作弊指令改为闭包私有状态，仅在页面加载时读取一次本地 `dev.js` 写入的 `window.__CVZ_DEV__` 标记，随后立即从 `window` 删除；页面加载完成后无法再开启。
- `handleCommand` 与 `isDevMode` 改为只读、不可配置属性，控制台无法覆盖。
- 公开版本（网页 / APK / 桌面）普通玩家没有任何作弊入口；本地开发开启方式见 `www/dev.example.js` 与 README。
- 普通模式下即使直接篡改 `gameState.eventEnabled`，事件也保持开启；存档保存时强制写入 `eventEnabled: true`。

### Earlier 1.1.0 prereleases

- **v1.1.0-pre.4（2027-01-01）**：随机事件锁定开启、隐藏开关按钮、`/event stop|start|clear` 仅作弊模式可用、旧存档读档恢复。
- **v1.1.0-pre.3（2027-01-01）**：删除 `capacitor.js` / `dev.js` 的 404 引用，新增 `dev.example.js`；`npm run sync` 去掉未定义的 `build:css`。
- **v1.1.0-pre.2（2027-01-01）**：事件 10 级前只出正面、负面事件 5 分钟冷却、小偷优先偷多件堆；事件开关持久化。
- **v1.1.0-pre.1（2027-01-01）**：存档可靠性——localStorage 同步写、`pagehide` / `visibilitychange` / 原生 pause 立即保存、双份存档按 `savedAt` 取新。
- **v1.1.0-rc.3 / rc.4（2027-01-01）**：限时 buff 按绝对到期时间失效；移动端商品先看说明再购买；tooltip 监听单例；聊天内容转义防 XSS；修复 `e.touches` 空值异常；发版去重与自动标记预发布。
- **v1.1.0-rc.1 / rc.2（2026-10-18）**：修复 Win7 与 Win8/10/11 构建产物重名覆盖、工作流整理。
- **v1.1.0-beta.1 ~ beta.3（2026-10-14 ~ 10-18）**：移动端悬浮球聊天与未读角标、设备检测、移除默认开启的作弊模式、反作弊来源校验修复。
- **v1.1.0-alpha.1 ~ alpha.3（2026-10-06）**：工作流与打包路径调整。
