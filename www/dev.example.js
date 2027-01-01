// 本地开发作弊示例（公开版不会加载此文件，也不会出现 404）。
// 公开构建（GitHub Pages / APK / 桌面版）中，普通玩家完全没有作弊功能：
//   - 控制台执行 window.isDev = true 或改写 window.isDevMode 均无效；
//   - 只有页面加载时由本地开发文件提供的一次性标记才能开启作弊模式。
//
// 本地开启方式：
//   1) 复制本文件为 www/dev.js（已被 .gitignore 忽略，不会提交）；
//   2) 在 www/index.html 中、commands.js 之前临时加一行 <script src="./dev.js"></script>；
//   3) 刷新页面。dev.js 内容只需一行：
//        window.__CVZ_DEV__ = true;
//   4) 调试完成后移除 index.html 的这行引用并删除 dev.js。
//
// 开启后：/event stop|start|clear、/cookie 等作弊指令可用；事件区的调试开关按钮会显示出来
// （普通玩家下随机事件固定开启，不显示该按钮）。标记读取后会被立即删除，无法在页面加载后补开。
if (typeof window !== 'undefined') {
    window.__CVZ_DEV__ = true;
}
