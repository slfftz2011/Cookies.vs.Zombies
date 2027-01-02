# Font Awesome 4.7.0（构建源）

这里保存 Font Awesome 4.7.0 的**完整**未裁剪文件，仅作为构建源的留档，不参与 APK / 桌面端 / Pages 打包：

- `font-awesome.min.css`：官方 `font-awesome.min.css` 原文件（30,994 字节）
- `fonts/fontawesome-webfont.woff2`：官方 woff2 字体（77,160 字节）

页面实际加载的是由 `scripts/build_fontawesome.py` 从全量文件裁剪出来的子集：

- `www/font-awesome.min.css`
- `www/fonts/fontawesome-webfont.woff2`

只保留 `www/index.html` 与 `www/*.js` 中真正用到的图标字形，并去掉页面并不存在的
eot / woff / ttf / svg 字体格式引用。

重新生成：

```bash
python3 scripts/build_fontawesome.py
```

依赖 `fonttools` 与 `brotli`（`pip3 install fonttools brotli`）。只校验产物是否与源码同步、不改文件：

```bash
python3 scripts/build_fontawesome.py --check
```

来源：<https://fontawesome.com/v4/>（Font Awesome 4.7.0 by @davegandy）
许可：字体 SIL OFL 1.1，CSS MIT License。
