# 回归测试

这些脚本使用 Playwright（Chromium）对本地静态服务上的游戏做端到端回归，覆盖存档、事件、飘字、关于页/检查更新、作弊隔离、构建期 CSS / 图标子集、CSP、存档编码与音效开关。

## 准备

```bash
pip install playwright
playwright install chromium

# 在仓库根目录启动静态服务（测试默认访问此地址）
python3 -m http.server 8765 --directory www
```

## 运行

```bash
# 全部脚本（任一失败时可查看末尾的 FAIL 行）
for t in tests/test_*.py; do echo "== $t"; python3 "$t" || break; done
```

可用环境变量覆盖默认配置：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `CVZ_BASE_URL` | `http://127.0.0.1:8765/` | 被测游戏的访问地址根路径 |
| `CVZ_REPO` | 仓库根目录（脚本所在目录的上一级） | 仓库文件检查读取的根目录 |

## 脚本说明

| 脚本 | 覆盖内容 |
| --- | --- |
| `test_bufffix.py` | 限时 buff 以绝对到期时间失效，刷新/读档/缺少 `expireTime` 不再永久生效 |
| `test_p0_batch.py` | 移动端先看说明再购买、tooltip 单例、XSS 转义、`touches` 判空、工作流并发等 |
| `test_save.py` | 存档双写、按 `savedAt` 取新、页面隐藏/关闭/原生暂停立即保存 |
| `test_event.py` | 随机事件触发与开关、10 级前只出正面、负面冷却、小偷优先偷多件堆 |
| `test_pre3.py` | 资源引用 404、`/help` 与指令权限、开发说明 |
| `test_pre4.py` | 普通玩家事件锁定开启、旧存档恢复、作弊模式保留调试开关 |
| `test_v110.py` | 关于页、检查更新/下载入口、原生外链、作弊隔离、文档与工作流配置 |
| `test_v111.py` | 点击漂浮文字定位（桌面/移动/键盘/连续点击）、存档摘要/导出/复制/导入/重置、导入清洗与安全 |
| `test_v112.py` | Tailwind 构建期 CSS 替代运行时（体积、无警告、主题色/任意值/动态类名生效）、ESLint 配置与 CI 校验 |
| `test_v113.py` | Font Awesome 子集化（体积、仅 woff2、只含实际使用图标）、`fa-box-open` 修复、字体加载与桌面/移动端图标渲染 |
| `test_v114.py` | CSP 指令与页面无内联脚本/事件属性/`eval`、正常流程 0 违规、检查更新放行 GitHub API、外部 `fetch` 与内联脚本/`onclick` 被拦截、桌面与移动端验证 |
| `test_v115.py` | CSS 加载顺序修复（图标字号恢复）、存档 CVZ1 编码落盘 / 篡改拒绝 / 旧明文兼容 / 导出导入、音效与音乐开关持久化 |

说明：`test_v110.py` 从 `package.json` 读取当前版本作为断言基准，发版升级版本号后无需修改测试。
