// 作弊模式示例（公开版默认不加载，避免出现 404）。
// 需要调试作弊指令时，任选一种方式开启：
//   1) 浏览器控制台执行：window.isDev = true
//   2) 或在 www/ 下新建 dev.js（已被 .gitignore 忽略，不会提交），内容写 `window.isDev = true;`，
//      并临时在 index.html 的 commands.js 之前加一行 <script src="./dev.js"></script>
// 公开构建（GitHub Pages / APK / 桌面版）请保持 isDev 关闭。
// 开启后：/event stop|start|clear、/cookie 等作弊指令可用；事件区的调试开关按钮会显示出来
// （普通玩家下随机事件固定开启，不显示该按钮；在运行时开启 isDev 后需刷新或执行 updateEventBadge()）。
window.isDev = true;
