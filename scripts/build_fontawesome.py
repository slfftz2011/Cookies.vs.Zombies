#!/usr/bin/env python3
"""构建 Font Awesome 4.7 子集。

扫描 www/ 下的 HTML 与脚本，收集实际使用的 `fa-*` 图标类，
从 vendor/font-awesome/4.7.0 的全量 CSS + woff2 裁剪出：

    www/font-awesome.min.css
    www/fonts/fontawesome-webfont.woff2

只保留 woff2 这一种字体格式（页面没有 eot / woff / ttf / svg 文件）。

用法：
    python3 scripts/build_fontawesome.py           # 生成产物
    python3 scripts/build_fontawesome.py --check   # 校验产物是否与源码一致，不写文件

依赖：fonttools、brotli（仅生成时需要）。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WWW = ROOT / "www"
VENDOR = ROOT / "vendor" / "font-awesome" / "4.7.0"
SRC_CSS = VENDOR / "font-awesome.min.css"
SRC_FONT = VENDOR / "fonts" / "fontawesome-webfont.woff2"

OUT_CSS = WWW / "font-awesome.min.css"
OUT_FONT = WWW / "fonts" / "fontawesome-webfont.woff2"
OUT_FONT_URL = "./fonts/fontawesome-webfont.woff2?v=4.7.0"

# `.fa-name:before{content:"\f005"}`，以及带别名的 `.fa-name:before,.fa-alias:before{...}`
ICON_RULE_RE = re.compile(
    r"((?:\.fa-[a-z0-9-]+:before,?)+)\{content:\"\\([0-9a-f]{4})\"\}"
)
CLASS_RE = re.compile(r"^\.fa-([a-z0-9-]+):before$")

# 非图标的功能类 / 尺寸类，扫描时忽略，不属于图标。
AUX_CLASSES = {
    "fw", "ul", "li", "border", "inverse", "spin", "pulse",
    "lg", "2x", "3x", "4x", "5x",
    "pull-left", "pull-right", "stack", "stack-1x", "stack-2x",
    "flip-horizontal", "flip-vertical", "rotate-90", "rotate-180", "rotate-270",
}

# 与图标无关的前缀（Tailwind 工具类 `fa-*` 不存在，但避免误判）
SCAN_FILES = sorted(
    [WWW / "index.html"] + [p for p in WWW.glob("*.js")]
)


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def parse_icon_map(css_text: str) -> dict[str, str]:
    """从全量 CSS 中解析 {图标名: 码点十六进制}。"""
    mapping: dict[str, str] = {}
    for classes, code in ICON_RULE_RE.findall(css_text):
        for part in classes.split(","):
            m = CLASS_RE.match(part)
            if m:
                mapping[m.group(1)] = code
    return mapping


def extract_base_rule(css_text: str) -> str:
    """取出 `.fa{...}` 基础规则原文。"""
    m = re.search(r"\.fa\{[^}]*\}", css_text)
    if not m:
        raise SystemExit("全量 CSS 中找不到 .fa 基础规则")
    return m.group(0)


def scan_used_icons(icon_map: dict[str, str]) -> dict[str, str]:
    """扫描 www 下页面与脚本，返回实际用到的 {图标名: 码点}。"""
    used: dict[str, str] = {}
    unknown: dict[str, list[str]] = {}
    pattern = re.compile(r"\bfa-([a-z0-9-]+)\b")

    for path in SCAN_FILES:
        text = path.read_text(encoding="utf-8")
        for name in pattern.findall(text):
            if name in AUX_CLASSES:
                continue
            if name in icon_map:
                used[name] = icon_map[name]
            else:
                unknown.setdefault(name, []).append(rel(path))

    if unknown:
        lines = [
            f"  未在 Font Awesome 4.7 中找到的类: fa-{name}（{', '.join(sorted(set(files)))}）"
            for name, files in sorted(unknown.items())
        ]
        raise SystemExit("发现无法识别的 fa-* 类：\n" + "\n".join(lines))
    if not used:
        raise SystemExit("未扫描到任何 fa-* 图标类")
    return used


def build_css(base_rule: str, used: dict[str, str]) -> str:
    header = (
        "/*! Font Awesome 4.7.0 图标子集（仅打包实际使用的 "
        f"{len(used)} 个图标）\n"
        " *  由 scripts/build_fontawesome.py 自动生成，请勿手工编辑。\n"
        " *  原始项目: http://fontawesome.io - License: Font SIL OFL 1.1, CSS MIT\n"
        " */\n"
    )
    font_face = (
        "@font-face{font-family:'FontAwesome';"
        f"src:url('{OUT_FONT_URL}') format('woff2');"
        "font-weight:normal;font-style:normal;font-display:block}"
    )
    rules = "".join(
        f'.fa-{name}:before{{content:"\\{code}"}}'
        for name, code in sorted(used.items())
    )
    return f"{header}{font_face}{base_rule}{rules}\n"


def write_font(unicodes: list[int], dst: Path) -> None:
    from fontTools import subset
    from fontTools.ttLib import TTFont

    options = subset.Options()
    options.flavor = "woff2"
    options.with_zopfli = False
    # 图标字体不需要 OpenType 排版特性与 hinting
    options.layout_features = []
    options.hinting = False
    options.desubroutinize = True
    options.name_IDs = ["*"]
    options.notdef_outline = True
    options.recalc_bounds = True
    options.drop_tables += ["FFTM", "DSIG"]

    font = subset.load_font(str(SRC_FONT), options)
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(unicodes=unicodes)
    subsetter.subset(font)
    dst.parent.mkdir(parents=True, exist_ok=True)
    subset.save_font(font, str(dst), options)

    # 回读确认码点齐全
    check = TTFont(str(dst))
    cmap = check.getBestCmap() or {}
    missing = [u for u in unicodes if u not in cmap]
    check.close()
    if missing:
        raise SystemExit(
            "子集字体缺少码点: " + ", ".join(f"U+{u:04X}" for u in missing)
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 Font Awesome 子集")
    parser.add_argument(
        "--check", action="store_true", help="只校验产物，不写入文件"
    )
    args = parser.parse_args()

    if not SRC_CSS.exists() or not SRC_FONT.exists():
        raise SystemExit(
            "缺少 vendor 源文件，需要 "
            f"{rel(SRC_CSS)} 与 {rel(SRC_FONT)}"
        )

    css_text = SRC_CSS.read_text(encoding="utf-8")
    icon_map = parse_icon_map(css_text)
    if len(icon_map) < 600:
        raise SystemExit(f"全量 CSS 解析异常，仅得到 {len(icon_map)} 个图标")

    used = scan_used_icons(icon_map)
    base_rule = extract_base_rule(css_text)
    css = build_css(base_rule, used)

    if args.check:
        problems = []
        if not OUT_CSS.exists() or OUT_CSS.read_text(encoding="utf-8") != css:
            problems.append(f"{rel(OUT_CSS)} 与源码使用情况不一致")
        if not OUT_FONT.exists():
            problems.append(f"缺少 {rel(OUT_FONT)}")
        committed = OUT_CSS.read_text(encoding="utf-8") if OUT_CSS.exists() else ""
        urls = re.findall(r"url\(['\"]?([^'\")]+)['\"]?\)", committed)
        if not urls:
            problems.append("CSS 中没有 @font-face 字体地址")
        for url in urls:
            if ".woff2" not in url:
                problems.append(f"CSS 引用了非 woff2 字体: {url}")
            target = WWW / url.split("?")[0].lstrip("./")
            if not target.exists():
                problems.append(f"CSS 引用的字体文件不存在: {url}")
        if any(ext in committed for ext in (".eot", ".woff?", ".ttf", ".svg")):
            problems.append("CSS 仍残留 eot / woff / ttf / svg 引用")

        # 有 fonttools 时进一步核对字体字形，没有则跳过（不阻塞 CI）
        if OUT_FONT.exists():
            try:
                from fontTools.ttLib import TTFont
            except ImportError:
                print("提示: 未安装 fonttools，跳过字形码点校验", file=sys.stderr)
            else:
                font = TTFont(str(OUT_FONT))
                cmap = font.getBestCmap() or {}
                font.close()
                need = {int(code, 16) for code in used.values()}
                lack = sorted(need - set(cmap))
                if lack:
                    problems.append(
                        "子集字体缺少码点: "
                        + ", ".join(f"U+{u:04X}" for u in lack)
                    )

        if problems:
            for p in problems:
                print(p, file=sys.stderr)
            print("请运行: python3 scripts/build_fontawesome.py", file=sys.stderr)
            return 1
        print(
            f"图标子集已同步：{len(used)} 个图标，"
            f"CSS {OUT_CSS.stat().st_size} 字节，"
            f"字体 {OUT_FONT.stat().st_size} 字节"
        )
        return 0

    OUT_CSS.write_text(css, encoding="utf-8", newline="\n")
    write_font(sorted({int(code, 16) for code in used.values()}), OUT_FONT)
    print(
        f"已生成 {len(used)} 个图标的子集："
        f"{rel(OUT_CSS)} {OUT_CSS.stat().st_size} 字节，"
        f"{rel(OUT_FONT)} {OUT_FONT.stat().st_size} 字节"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
