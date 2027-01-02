# Cookies vs Zombies · 曲奇挂机 · 灾变纪元

以烘焙世界为背景的点击挂机游戏。**当前版本 v1.1.5（可玩先行版）**，完整目标形态是**肉鸽类挂机冲塔**：主角击败僵尸，曲奇（Cookies）是世界观货币，冲塔过程中获取原材料烘焙蛋糕。

- 在线游玩：<https://slfftz2011.github.io/Cookies.vs.Zombies/>
- 下载发布：<https://github.com/slfftz2011/Cookies.vs.Zombies/releases>
- 问题反馈：<https://github.com/slfftz2011/Cookies.vs.Zombies/issues>

> 目标形态包含**点击 / 等待 / 反应力 / 瞄准**四类操作。当前 v1.1.5 只实现了“点击”；“等待”目前只是自动收益，尚未构成主动玩法；反应力、瞄准与冲塔局内循环属于后续版本，见文末规划。

## 当前可玩内容

- **点击收集**：点击大曲奇获取曲奇，可升级点击收益与声望（声望提供自动收益）。
- **商店与背包**：达到 10 级解锁；商店 3 排共 24 件道具，可堆叠提升点击收益；背包可分解道具返还 60% 曲奇，背包格随等级扩充。
- **随机事件**：曲奇雨、烘焙灵感（点击 +40%）、烤箱故障（损失 12% 曲奇）、小偷光顾、酵母枯萎（自动收益 -30%）。随机事件对所有玩家**固定开启**；10 级前只触发正面事件，触发负面事件后 5 分钟内不再抽到负面，小偷优先偷叠了 2 个以上的道具堆。
- **关于页**：显示版本与简介，支持一键**检查更新**（读取 GitHub 最新正式版）、**获取最新版本**（前往发布页），并提供仓库与问题反馈链接。
- **存档管理**：页面底部“存档管理”可查看存档摘要、**下载存档文件**、**复制存档文本**、**导入存档文件**、**重置存档**（4 秒内二次点击确认）。导入内容经过白名单清洗，非法或过期数据会被过滤。
- **自动存档**：每 15 秒以及切后台、关闭页面时保存；Android 原生端同时写 Capacitor Preferences，读取时按保存时间取较新的一份。
- **多端发布**：GitHub Pages 网页版、Android APK、Windows / Windows 7 桌面安装包（由 GitHub Actions 构建并发布到同一个 Release）。

## 普通玩家与作弊说明

**普通玩家目前完全没有作弊功能。** 公开版本（网页 / APK / 桌面）不包含任何可用的作弊入口：

- 不存在全局 `isDev` 变量，也没有任何运行时开关；在控制台设置 `window.isDev = true` 或改写 `window.isDevMode` 均无效。
- `handleCommand`（指令入口）与 `isDevMode` 以只读、不可配置属性暴露，控制台无法覆盖。
- 随机事件固定开启，普通玩家没有关闭入口，`/event stop|start|clear` 会被拒绝并提示锁定。

本地开发调试时，可在页面加载前通过本地文件注入一次性标记开启作弊指令（该文件已被 `.gitignore` 忽略，不会进入公开构建）：

1. 复制 `www/dev.example.js` 为 `www/dev.js`；
2. 在 `www/index.html` 中、`commands.js` 之前临时加入 `<script src="./dev.js"></script>`；
3. 刷新页面后 `window.__CVZ_DEV__` 会被 `commands.js` 读取并立即删除，随后可使用下方作弊指令；
4. 调试完成后删除 `dev.js` 并移除该 script 标签。

### 指令表

| 指令 | 权限 | 说明 |
| --- | --- | --- |
| `/help` | 普通玩家 | 查看可用指令；普通版只显示通用指令并注明作弊未开启 |
| `/event stop`、`/event start`、`/event clear` | 仅作弊模式 | 关闭 / 开启随机事件调试开关、清除临时事件效果；普通玩家会被提示“随机事件当前为锁定开启状态，无法关闭” |
| `/event happen <0~4>` | 仅作弊模式 | 立即触发指定 ID 的事件 |
| `/cookie set\|add\|remove <数量>` | 仅作弊模式 | 设置 / 增减曲奇 |
| `/shop lock\|unlock <层数>` | 仅作弊模式 | 锁定 / 解锁商店排数 |
| `/level click\|rep set\|add\|remove <数值>` | 仅作弊模式 | 调整点击 / 声望等级 |
| `/good give\|clear <商品ID> <数量>` | 仅作弊模式 | 给予 / 清除道具 |
| `/attribute click\|auto add\|mul <数值> <UUID>`、`/attribute remove <UUID>` | 仅作弊模式 | 添加 / 移除永久收益 |

## 如何游玩

1. 点击大曲奇获得曲奇；
2. 用曲奇点击“升级点击”提高单次收益，“提升声望”提高每秒自动收益；
3. 达到 10 级后解锁商店与背包：商店每排最后一件道具会解锁下一排；背包里可分解不想要的道具；
4. 留意聊天区的随机事件播报；
5. 点击页面顶部“关于 · v1.1.5”可查看版本、检查更新或前往发布页下载最新版；
6. 点击页面底部“存档管理”可导出备份、导入存档或重置进度。

## 本地运行

纯静态网页，无需打包；但建议通过 HTTP 服务打开（直接双击 `file://` 时部分浏览器会限制本地存储 / 网络请求）。样式由 Tailwind CLI 在**构建期**生成，产物 `www/tailwind.build.css` 已提交，克隆后可直接运行：

```bash
python3 -m http.server 8765 --directory www
# 浏览器打开 http://127.0.0.1:8765/
```

修改了 `www/index.html`、`www/*.js` 里的样式类或 `tailwind.config.js` 主题后，需要重新生成 CSS（首次先安装开发依赖）：

```bash
npm install          # 安装 tailwindcss 与 eslint（仅开发需要）
npm run build:css    # 生成 www/tailwind.build.css（压缩）
npm run watch:css    # 开发时监听改动自动重建
```

页面图标同样在构建期裁剪：`scripts/build_fontawesome.py` 会扫描 `www/index.html` 与 `www/*.js` 中用到的 `fa-*` 图标，从 `vendor/font-awesome/4.7.0/` 的全量源生成只含这些字形的 `www/font-awesome.min.css` 与 `www/fonts/fontawesome-webfont.woff2`（约 108KB → 8KB）。**新增或更换图标后需要重新生成并提交产物**，否则 CI 会失败：

```bash
npm run build:icons  # 需要 python3 与 pip install fonttools brotli
npm run check:icons  # 只校验产物是否与源码同步，不改文件
```

## 项目结构

```
.
├─ www/                     # 游戏本体（纯原生 HTML/CSS/JS，无打包步骤）
│  ├─ index.html            # 页面结构与弹窗
│  ├─ config.js             # 应用元信息（APP_VERSION、仓库地址等）
│  ├─ data.js               # 初始状态、反篡改 Proxy、商店数据
│  ├─ utils.js              # 工具函数、UI 渲染、tooltip
│  ├─ game.js               # 点击、购买、升级逻辑
│  ├─ events.js             # 随机事件、事件锁定策略、buff 清理
│  ├─ commands.js           # 作弊指令（闭包私有，仅本地 dev.js 可开启）
│  ├─ about.js              # 关于页、版本比较、检查更新
│  ├─ save.js               # 存档清洗、导入/导出/复制/重置与存档管理弹窗
│  ├─ main.js               # 启动、存档读写、生命周期绑定
│  ├─ sytle.css             # 自定义样式（文件名沿用历史拼写）
│  ├─ tailwind.input.css    # Tailwind 输入（@tailwind 指令）
│  ├─ tailwind.build.css    # 构建期生成的样式（已提交，勿手改）
│  ├─ font-awesome.min.css / fonts/   # 构建期生成的 Font Awesome 子集（勿手改）
│  └─ dev.example.js        # 本地作弊开启示例（不会被页面默认加载）
├─ capacitor.config.json    # Capacitor 配置（appId: com.slfftz.cvz）
├─ tailwind.config.js       # Tailwind 扫描范围与主题（颜色 / 字体）
├─ eslint.config.js         # ESLint 扁平配置（`npm run lint`）
├─ scripts/                 # 构建脚本（build_fontawesome.py：图标子集扫描与生成）
├─ vendor/font-awesome/     # Font Awesome 4.7.0 全量源（构建用，不参与打包）
├─ package.json             # 版本号、npm 脚本与依赖（Tailwind / ESLint / Capacitor）
├─ tests/                   # Playwright 回归脚本（见 tests/README.md）
├─ .github/workflows/       # APK / 桌面 / Win7 / Pages 流水线 + checks 校验
├─ .github/ISSUE_TEMPLATE/  # Issue 模板；另有 PULL_REQUEST_TEMPLATE.md
├─ CHANGELOG.md
├─ CONTRIBUTING.md
├─ LICENSE
└─ README.md
```

## 构建与发布

### Android APK

由 `.github/workflows/build-apk.yml` 在推送 `v*` 标签时自动构建：

- `npx cap add android` 生成 Android 工程，`npx cap sync android` 同步 `www/`；
- 将 `APP_VERSION` 写入 `versionName`，把 `1.1.0` 映射为递增的 `versionCode`（`major * 10000 + minor * 100 + patch`）；
- 从仓库 Secrets 读取 `KEYSTORE_BASE64`、`KEYSTORE_PASSWORD`、`KEY_ALIAS`、`KEY_PASSWORD`，注入固定 release 签名；
- 使用 `./gradlew assembleRelease` 构建正式包（不再构建 debug 包），并用 `jarsigner` 与 `apksigner` 校验 v1 / v2 签名；
- 产物命名为 `Cookies vs Zombies <version>.apk` 并上传 Release。

**签名一致性**：正式版与预发布版都使用同一份 secrets keystore 的 release 签名，可与历史版本覆盖安装；`package.json`、`www/config.js` 的 `APP_VERSION` 与 tag 基础版本在构建前校验一致。桌面 MSI 由 Pake 生成，目前未做 Windows 代码签名。

本地构建安卓工程（需要本机已安装 Android SDK、JDK 与密钥文件，并把 `my-release.jks` 放到 `android/app/`）：

```bash
npm install
npx cap add android
npm run sync
cd android && ./gradlew assembleRelease
```

### 桌面端

- `.github/workflows/build-desktop.yml`：使用 `pake-cli` 打包 Windows 安装包；
- `.github/workflows/build-desktop-win7.yml`：使用 Rust 1.77.2 + `pake-cli@1` 构建 Windows 7 兼容安装包。

两个工作流都从线上地址 `https://slfftz2011.github.io/Cookies.vs.Zombies/` 加载页面，文件名带版本号。

### 发布流程

1. 同步版本号：修改 `package.json` 的 `version` 与 `www/config.js` 的 `APP_VERSION`，并更新 `CHANGELOG.md`；
2. 提交到 `master`；
3. 打标签并推送：`git tag vX.Y.Z && git push origin vX.Y.Z`（预发布用 `vX.Y.Z-pre.N` / `vX.Y.Z-rc.N`）；
4. 四条流水线并行执行：Android APK、Desktop、Desktop (Win7)、Jekyll Pages；
5. 三条构建流水线把产物上传到同一个 GitHub Release；带 `-` 的标签自动标记为 prerelease；Pages 自动部署 `www/`。

`APP_VERSION` 同时驱动关于页显示的版本号与“检查更新”的比较基准。

### 检查更新

关于页打开时自动请求 `https://api.github.com/repos/slfftz2011/Cookies.vs.Zombies/releases/latest`（GitHub 公共 API，未认证请求有限流）：

- 返回最新正式版标签后与当前 `APP_VERSION` 比较，显示“已是最新版本”或“发现新版本”，并在有新版本时列出 Android / Windows 7 / Windows 下载入口；
- 网络不可用或接口限流时提示失败，并保留“获取最新版本”链接前往发布页。

## 存档说明

- 网页端：`localStorage` 的 `cvz_save`；
- Android 原生端：额外写入 Capacitor Preferences，读取时比较 `savedAt` 取较新的一份；
- 应用内“存档管理”：
  - **下载存档文件**：导出当前进度为 `cookies-vs-zombies-save-YYYYMMDD-HHmmss.json`；
  - **复制存档文本**：把同一份 JSON 复制到剪贴板（移动端/剪贴板不可用时自动回退）；
  - **导入存档文件**：读取 `.json` 存档并覆盖当前进度，文件上限 512KB；导入前按白名单清洗字段，过期 buff、超上限数量、非法商品都会被处理，`cheatFlag` 不会被恢复，普通模式事件仍锁定开启；
  - **重置存档**：清空本地与原生存储并回到初始状态（500 曲奇），4 秒内二次点击确认后生效；
- 旧存档兼容：读档与导入共用同一套清洗逻辑（`www/save.js` 的 `sanitizeSaveData` / `applySaveData`），缺失字段回落默认值。

## 音效与背景音乐

游戏音效与背景音乐全部由 Web Audio 实时合成（`www/sfx.js`），不引入任何外部音频文件，天然满足 CSP。底栏提供「音效 / 音乐」开关，状态随存档持久化；受浏览器自动播放策略限制，首次交互后音频才会真正出声。

## 存档格式

存档 payload 会被编码为 `CVZ1.<base64>.<fnv1a校验和>`（`www/savecodec.js`：XOR 混淆 + Base64 + FNV-1a 32 位校验和）后写入 `localStorage`、原生 Preferences 与导出文件，不再是明文 JSON；被随手篡改的编码存档在读档时会被拒绝。旧版本明文存档仍可正常读取，下一次保存时自动转为新格式。**这只是防直接阅读 / 防随手改的混淆编码，不是密码学意义上的加密。**

## 内容安全策略（CSP）

页面在 `www/index.html` 的 head 中声明 CSP，收紧到最小必要范围：

- `script-src 'self'`：禁止内联脚本、内联事件属性（`onclick="…"`）与 `eval`，事件绑定全部用 `addEventListener`；
- `style-src 'self' 'unsafe-inline'`：允许内联 style 属性（页面与 JS 动态样式需要）；
- `font-src 'self'` / `img-src 'self' data:`：只允许同源字体与图片；
- `connect-src 'self' https://api.github.com ipc://localhost http://ipc.localhost`：只放行“检查更新”的 GitHub API 与桌面壳 IPC 地址；
- `object-src 'none'`、`base-uri 'self'`、`form-action 'none'`。

新增外部请求域名或内联脚本 / 事件属性前需先同步修改该 CSP；`tests/test_v114.py` 会校验 CSP 在桌面与移动端不产生违规。

## 自动化测试

回归脚本位于 `tests/`，默认访问 `http://127.0.0.1:8765/`（先启动本地服务）：

```bash
python3 -m http.server 8765 --directory www &
for t in tests/test_*.py; do python3 "$t" || break; done
```

可用 `CVZ_BASE_URL` 指定被测地址、`CVZ_REPO` 指定仓库根目录（默认取脚本所在目录的上一级）。运行环境需要 Python 3.11+ 与 Playwright Chromium。

代码检查与样式校验（`npm run lint` 与 `checks.yml` 工作流）：

```bash
npm run lint                       # ESLint 检查 www/*.js（全局脚本结构，关闭 no-undef / no-unused-vars）
npm run build:css                  # 重新生成构建期 CSS
git diff --exit-code www/tailwind.build.css   # CI 会校验提交的 CSS 与源码一致
npm run check:icons                # 校验图标子集与源码一致（CI 同样会运行）
```

## 版本规划

- **v1.1.x**：可玩先行版（当前 v1.1.5）——修复稳定性、安全与发布一致性问题，补齐文档、关于页、检查更新、存档管理，并把 Tailwind 运行时改为构建期 CSS、补上 ESLint、把 Font Awesome 裁剪为图标子集、加上 CSP，并加入 Web Audio 合成音效与存档编码；
- **v1.2.x**：肉鸽冲塔玩法基座——存档 schema 与迁移、数值公式配置化、仓库 / 行囊分离、事件数据化；
- **v1.3.x**：一局冲塔——楼层、失败掉层（普通 -1、Boss -5）与丢失物品、等待 / 反应力 / 瞄准玩法；
- **后续**：局外成长、烘焙蛋糕产出循环与更多内容。

## 许可证

本项目采用 [MIT License](./LICENSE)。
