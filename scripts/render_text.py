# -*- coding: utf-8 -*-
"""
把 Markdown / 纯文本渲染成手写体 A4 PDF。

用法：
    python render_text.py 输入.md 输出.pdf
    python render_text.py 输入.md 输出.pdf --size 15 --line-height 19.5
    python render_text.py 输入.md 输出.pdf --font fonts/自定义.ttf --seed 42

Markdown 约定：
    # 一级标题        -> 页面顶部居中大标题（只取第一个）
    ## / ### / **粗体** -> 小标题（顶格，不缩进）
    其他行            -> 正文段落（首行缩进两字）
"""
import os
import re
import sys
import random
import argparse
from PIL import ImageFont
import handwriting_core as hc


def parse_md(path):
    """返回 (标题, [(类型, 文本)])，类型 h=小标题 p=正文"""
    title, blocks = None, []
    for raw in open(path, encoding="utf-8").read().splitlines():
        s = raw.strip()
        if not s or s.startswith(">") or s == "---":
            continue
        if s.startswith("#") and not s.startswith("###"):
            if title is None:
                title = s.lstrip("#").strip()
            continue
        if s.startswith("### "):
            blocks.append(("h", s[4:].strip()))
        elif s.startswith("**") and s.endswith("**"):
            blocks.append(("h", s.strip("*")))
        else:
            blocks.append(("p", s.replace("**", "")))
    return title, blocks


def measure(paras, font_path, max_w_pt, size_pt, line_h_pt):
    size_px = size_pt * hc.Z
    font = ImageFont.truetype(font_path, int(round(size_px)))
    lines = hc.wrap_paras(paras, font, max_w_pt * hc.Z, size_px * 2, size_px)
    n = sum(len(l) for l in lines)
    return n * line_h_pt * hc.Z + len(paras) * line_h_pt * hc.Z * 0.35


def draw_title(canvas, title, y_px, font_path, size_pt):
    size_px = size_pt * hc.Z
    font = ImageFont.truetype(font_path, int(round(size_px)))
    tw = sum(hc.char_w(font, c, size_px) for c in title)
    x = (hc.PAGE_W - tw) / 2
    for ch in title:
        cw = hc.char_w(font, ch, size_px)
        hc.draw_char(canvas, ch, x + cw / 2, y_px + size_px * 0.6, font, size_px)
        x += cw + random.uniform(-0.5, 0.5)
    return y_px + size_px * 1.4


def main():
    ap = argparse.ArgumentParser(description="渲染手写体 A4 PDF")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--size", type=float, default=15, help="正文字号 pt")
    ap.add_argument("--line-height", type=float, default=19.5, help="行高 pt")
    ap.add_argument("--title-size", type=float, default=22, help="标题字号 pt")
    ap.add_argument("--margin", type=float, nargs=4, default=[85, 71, 95, 75],
                    metavar=("左", "右", "上", "下"), help="页边距 pt")
    ap.add_argument("--font", default=hc.FONT_MAIN, help="主字体路径")
    ap.add_argument("--seed", type=int, default=20261130)
    args = ap.parse_args()

    random.seed(args.seed)
    hc.init_cmaps(args.font)
    left, right, top, bottom = args.margin
    max_w = hc.PAGE_W_PT - left - right
    max_y = (hc.PAGE_H_PT - bottom) * hc.Z

    title, blocks = parse_md(args.input)
    size_px = args.size * hc.Z
    font = ImageFont.truetype(args.font, int(round(size_px)))
    indent_px = size_px * 2
    line_h = args.line_height * hc.Z

    pages, img = [], hc.new_page()
    hc.PAGE_TILT = random.uniform(-1.5, 1.5)
    y = top * hc.Z + size_px * 0.85
    if title:
        y = draw_title(img, title, top * hc.Z, args.font, args.title_size) + 12 * hc.Z + size_px * 0.85

    def newpage():
        nonlocal img, y
        pages.append(img)
        img = hc.new_page()
        hc.PAGE_TILT = random.uniform(-1.5, 1.5)
        y = top * hc.Z + size_px * 0.85

    for kind, text in blocks:
        # 逐行排版：段落可跨页，避免整段跳页留下大片空白
        wrapped = hc.wrap_paras([text], font, max_w * hc.Z,
                                0 if kind == "h" else indent_px, size_px)[0]
        for i, line in enumerate(wrapped):
            if y + line_h > max_y:
                newpage()
            x = left * hc.Z + (indent_px if (kind == "p" and i == 0) else 0) + random.uniform(-3, 3)
            hc.draw_text_line(img, line, x, y, font, size_px)
            y += line_h + random.uniform(-1.0, 1.0)
        y += line_h * 0.15
    pages.append(img)

    hc.save_pdf(pages, args.output)
    print(f"完成：{args.output}（{len(pages)} 页）")


if __name__ == "__main__":
    main()
