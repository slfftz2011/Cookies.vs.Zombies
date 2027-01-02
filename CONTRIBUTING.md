# 参与开发 / Contributing

欢迎提交问题反馈、功能建议与 Pull Request。提交前请先阅读本文件与 [README](./README.md)。

## 开发环境

- 浏览器：Chrome / Edge / Safari / Firefox 较新版本；
- 本地服务：Python 3（`python3 -m http.server`）或其他任意静态文件服务器；
- 自动化测试（可选）：Python 3.11+、Playwright（Chromium）。

```bash
# 1. 启动本地静态服务（无需安装依赖、无需构建）
python3 -m http.server 8765 --directory www
# 浏览器打开 http://127.0.0.1:8765/

# 2. 运行回归测试（另开终端）
pip install playwright && playwright install chromium
python3 tests/test_v111.py      # 全部脚本默认访问 http://127.0.0.1:8765/
```

也可以在测试中指定被测地址与仓库路径：

```bash
CVZ_BASE_URL=http://127.0.0.1:8765/ CVZ_REPO=/path/to/repo python3 tests/test_v111.py
```

## 目录与代码约定

| 位置 | 说明 |
| --- | --- |
| `www/data.js` | 初始状态（`createDefaultState`）、反篡改 Proxy、商店数据 |
| `www/utils.js` | 数值格式化、tooltip、UI 渲染 |
| `www/game.js` | 点击、购买、升级、飘字逻辑 |
| `www/events.js` | 随机事件、事件锁定策略、buff 清理 |
| `www/commands.js` | 指令处理，作弊状态闭包私有 |
| `www/about.js` | 关于页、版本比较、检查更新 |
| `www/save.js` | 存档清洗、导入/导出、重置 |
| `www/main.js` | 启动、存档读写、生命周期绑定 |
| `www/config.js` | 应用元信息（版本号、仓库地址等） |
| `www/dev.example.js` | 本地开启作弊的示例，不会被公开构建加载 |
| `tests/` | Playwright 回归脚本 |
| `scripts/` | 构建脚本（`build_fontawesome.py` 图标子集扫描与生成） |
| `vendor/font-awesome/` | Font Awesome 4.7.0 全量源，仅用于生成子集，不参与打包 |
| `.github/workflows/` | APK / Windows / Windows 7 / Pages 流水线 |

约定：

- 项目是**纯原生 HTML/CSS/JS**，无打包步骤；新增脚本直接放到 `www/` 并在 `index.html` 中按顺序引入。
- 状态改动遵守反篡改设计：敏感字段（`cookies`、`clickValue` 等）只能通过 `modifyState`、`setState(key, value, 'system'|'command'|'init')` 修改，禁止直接赋值。
- 渲染外部/用户文本一律使用 `textContent`，不要拼 `innerHTML`；远端链接只允许指向本仓库 GitHub 地址。
- 普通玩家不应获得作弊入口；新增作弊能力必须位于 `commands.js` 的 `isDev` 隔离内，并补充对应测试。
- 版本号三处保持一致：`package.json` 的 `version`、`www/config.js` 的 `APP_VERSION`、`www/index.html` 的静态版本占位；发布标签 `vX.Y.Z` 也需一致，CI 会校验。
- 存档一律通过 `encodeSavePayload`（`www/savecodec.js`）编码后落盘，不要直接写明文 JSON；新增存档字段记得同步 `sanitizeSaveData` 白名单。
- 页面受 CSP 限制（`www/index.html`）：脚本必须外链、事件用 `addEventListener` / DOM 属性绑定，不要写内联脚本、内联事件属性或 `eval`；新增外部请求域名前先更新 CSP 的 `connect-src`（并同步 `tests/test_v114.py`）。
- 图标只可用 Font Awesome 4.7.0 中存在的类；新增或更换图标后运行 `npm run build:icons` 并提交生成的 `www/font-awesome.min.css` 与 `www/fonts/fontawesome-webfont.woff2`（CI 会运行 `npm run check:icons` 校验）。
- 提交前至少保证 `node --check www/*.js` 无错误，并跑通 `tests/` 下的回归脚本。

## 本地调试作弊模式

公开版本不包含作弊入口。本地开发时：

1. 复制 `www/dev.example.js` 为 `www/dev.js`；
2. 在 `www/index.html` 里、`commands.js` 之前临时加入 `<script src="./dev.js"></script>`；
3. 刷新页面后可使用 `/help` 列出的作弊指令与事件调试开关；
4. 提交前删除 `dev.js` 并移除该 script 标签（`dev.js` 已被 `.gitignore` 忽略）。

## 提交与 PR

- 一个 PR 尽量聚焦一件事（修复一个问题或新增一个功能）。
- 提交信息建议使用前缀：`fix:`、`feat:`、`docs:`、`test:`、`chore:`、`release:`。
- PR 描述中写清：改了什么、为什么改、如何验证（测试脚本与结果）、是否影响存档兼容性。
- 涉及界面的改动请同时检查桌面端（1280 宽）与移动端（390 宽），确保无横向溢出、无控制台报错。
- 涉及存档结构的改动需向前兼容：旧存档读入后缺失字段使用默认值，非法字段被过滤。

## 发布流程

1. 同步版本号：`package.json`、`www/config.js`（`APP_VERSION`）、`www/index.html` 静态版本占位，补充 `CHANGELOG.md`；
2. 更新 `README.md` 中与版本相关的说明（如有必要）；
3. 提交到 `master`；
4. 打标签并推送：`git tag -a vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z`（预发布用 `vX.Y.Z-pre.N` / `vX.Y.Z-rc.N`，会自动标记为 prerelease）；
5. 等待五条流水线（APK / Windows / Windows 7 / Pages / Checks）全部成功，并核对 Release 产物与线上 Pages。
