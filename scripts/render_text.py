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
import json
import random
import hashlib
import argparse
from datetime import datetime, timezone
from PIL import ImageFont
import handwriting_core as hc


def parse_md(path):
    """返回 (标题, [(类型, 文本)])，类型 h=小标题 p=正文 gap=空行间隔"""
    title, blocks = None, []
    for raw in open(path, encoding="utf-8").read().splitlines():
        s = raw.strip()
        if not s:
            # 空行 -> 段落间隔（连续空行只记一次，文件开头不计）
            if blocks and blocks[-1][0] != "gap":
                blocks.append(("gap", ""))
            continue
        if s.startswith(">") or s == "---":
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


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_receipt(output, pages, args, input_path):
    """写导出回执：逐页像素哈希（可复现基准）+ 首页复查图；PDF 自带创建时间，不作复现依据。"""
    base = output[:-4] if output.lower().endswith(".pdf") else output
    preview_path = base + ".review.png"
    pages[0].resize((pages[0].width // 2, pages[0].height // 2)).save(preview_path)
    receipt = {
        "schema": 1,
        "tool": "handwriting-render",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "input": {"path": os.path.abspath(input_path), "sha256": sha256_file(input_path)},
        "params": {
            "seed": args.seed, "font": os.path.abspath(args.font),
            "fallback": os.path.abspath(args.fallback),
            "size": args.size, "line_height": args.line_height,
            "title_size": args.title_size, "margins": args.margin, "dpi": hc.DPI,
            "loose": args.loose, "enum_mix": args.enum_mix,
        },
        "output": {
            "path": os.path.abspath(output), "sha256": sha256_file(output),
            "pages": len(pages),
        },
        "pages": [
            {"page": i + 1, "width": p.width, "height": p.height,
             "pixel_sha256": hashlib.sha256(p.tobytes()).hexdigest()}
            for i, p in enumerate(pages)
        ],
        "preview": {"path": os.path.abspath(preview_path), "scale": 0.5},
    }
    receipt_path = base + ".receipt.json"
    with open(receipt_path, "w", encoding="utf-8") as f:
        json.dump(receipt, f, ensure_ascii=False, indent=2)
    print(f"回执：{receipt_path}（首页复查图：{preview_path}）")


def draw_title(canvas, title, y_px, font_path, size_pt, loose=1.0):
    size_px = size_pt * hc.Z
    font = ImageFont.truetype(font_path, int(round(size_px)))
    tw = sum(hc.char_w(font, c, size_px) for c in title)
    x = (hc.PAGE_W - tw) / 2 + random.uniform(-5, 5) * hc.Z * loose
    for ch in title:
        cw = hc.char_w(font, ch, size_px)
        hc.draw_char(canvas, ch, x + cw / 2, y_px + size_px * 0.6, font, size_px)
        x += cw + random.uniform(-0.5, 0.5)
    return y_px + size_px * 1.4


def fix_widow(lines):
    """避免末行只剩一个字（手写稿里的'孤字'）：把上一行末字拉下来。
    若末字是标点则不处理，避免违反行首禁则。"""
    if len(lines) >= 2 and len(lines[-1]) == 1 and len(lines[-2]) >= 3:
        ch = lines[-2][-1]
        if ch not in hc.NO_START:
            lines[-2], lines[-1] = lines[-2][:-1], ch + lines[-1]
    return lines


ENUM_NUM = {'①': '1', '②': '2', '③': '3', '④': '4', '⑤': '5',
            '⑥': '6', '⑦': '7', '⑧': '8', '⑨': '9', '⑩': '10'}
ENUM_FORMS = ['{}. ', '{}、', '({}) ', '（{}）', '{} ']


def pick_enum_form(p):
    """条目的编号风格：None=保持 ①，否则为一条内统一的写法（真人在一条里不会混着写）"""
    return random.choice(ENUM_FORMS) if random.random() < p else None


def apply_enum(line, form):
    if form and len(line) > 1 and line[0] in ENUM_NUM:
        return form.format(ENUM_NUM[line[0]]) + line[1:]
    return line


def ragged(lines, p=0.35):
    """行末参差：真人常在一行没写满时提前换行。随机把某行末尾 1~2 个字挤到下一行。"""
    for k in range(len(lines) - 1):
        if random.random() < p and len(lines[k]) > 8:
            n = random.randint(1, 2)
            while n > 0 and lines[k][-n] in hc.NO_START:   # 挤到下行行首的不能是标点
                n -= 1
            if n <= 0:
                continue
            lines[k], lines[k + 1] = lines[k][:-n], lines[k][-n:] + lines[k + 1]
    return lines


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
    ap.add_argument("--fallback", default=hc.FONT_FALLBACK,
                    help="缺字兜底字体路径（换日文主字体时建议改为 Jason8）")
    ap.add_argument("--loose", type=float, default=1.0,
                    help="手写松散度：0=工整如排版，1=正常手写，1.5=很随手")
    ap.add_argument("--enum-mix", type=float, default=0.35,
                    help="行首编号换写法的概率（①→1./1、/(1)），0=关闭")
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--receipt", action="store_true",
                    help="同时写出导出回执 JSON 与首页复查图")
    args = ap.parse_args()

    hc.seed_all(args.seed)
    hc.init_cmaps(args.font, args.fallback)
    left, right, top, bottom = args.margin
    max_w = hc.PAGE_W_PT - left - right
    max_y = (hc.PAGE_H_PT - bottom) * hc.Z

    title, blocks = parse_md(args.input)
    size_px = args.size * hc.Z
    font = ImageFont.truetype(args.font, int(round(size_px)))
    indent_px = size_px * 2
    line_h = args.line_height * hc.Z

    pages, img = [], hc.new_page()
    hc.PAGE_TILT = random.uniform(-3.0, 3.0)
    y = top * hc.Z + size_px * 0.85
    if title:
        y = draw_title(img, title, top * hc.Z, args.font, args.title_size,
                       max(0.0, args.loose)) + 12 * hc.Z + size_px * 0.85

    L = max(0.0, args.loose)   # 松散度系数
    drift = 0.0               # 整页左边距的缓慢漂移（真人一页写下来会越写越偏）
    enum_form = None          # 当前条目的编号写法，遇空行条目时重抽
    enum_shift = (0.0, 0.0)   # 当前条目编号的姿态偏移（有的条目编号整体偏上/偏左）
    page_trend = random.uniform(-0.05, 0.05) * L   # 整页行距越写越紧/越松
    page_lh_base = 1.0 + random.uniform(-0.035, 0.035) * L   # 每页整体疏密不同

    def newpage():
        nonlocal img, y, drift, page_trend, page_lh_base
        pages.append(img)
        img = hc.new_page()
        hc.PAGE_TILT = random.uniform(-3.0, 3.0)
        y = top * hc.Z + size_px * 0.85
        drift = 0.0
        page_trend = random.uniform(-0.05, 0.05) * L   # 整页行距越写越紧/越松
        page_lh_base = 1.0 + random.uniform(-0.035, 0.035) * L

    for bi, (kind, text) in enumerate(blocks):
        if kind == "gap":
            # 条目间隔：按真实手写"（9ffe96472c...jpg），条目之间几乎不空，段落之间才空半行
            if random.random() < 0.25:
                g = random.uniform(0.0, 0.12)
            else:
                g = random.uniform(0.15, 0.45)
            y += line_h * g
            enum_form = pick_enum_form(args.enum_mix * min(L, 1.5))   # 新条目重抽编号风格
            enum_shift = (random.uniform(-0.10, 0.10) * size_px * min(L, 1.5),
                          random.uniform(-0.07, 0.06) * size_px * min(L, 1.5))
            continue
        # 逐行排版：段落可跨页，避免整段跳页留下大片空白
        wrapped = hc.wrap_paras([text], font, max_w * hc.Z,
                                0 if kind == "h" else size_px * 1.1, size_px)[0]
        if kind == "p":
            wrapped = ragged(wrapped, p=0.45 * min(L, 1.4))   # 行末参差
        wrapped = fix_widow(wrapped)
        # 段落级：这一段整体行距略紧或略松、左边距整体偏一点，段内保持一致
        prog = (y - top * hc.Z) / max(1.0, max_y - top * hc.Z)   # 本页写到哪了
        para_lh = line_h * page_lh_base * (1.0 + page_trend * (prog - 0.5) * 2
                                           + random.uniform(-0.05, 0.05) * L)
        para_dx = random.uniform(-5.0, 5.0) * hc.Z * min(L, 1.5)
        # 段级墨色：这一段笔压一致，整段偏深或偏淡
        hc.INK_BIAS = int(random.uniform(-4.5, 4.5) * min(L, 1.6))
        for i, line in enumerate(wrapped):
            if y + line_h > max_y:
                # 本段只剩最后一行时允许稍微压到页脚，避免孤行被甩到新页
                if not (i == len(wrapped) - 1 and y + line_h <= max_y + line_h * 0.7):
                    newpage()
            # 整页左边距缓慢游走：每行只挪一丁点，连成片才像手写
            drift += random.uniform(-0.45, 0.45) * hc.Z * L
            drift = max(-3.2 * hc.Z * L, min(3.2 * hc.Z * L, drift))
            ind = 0.0
            if kind == "p" and i == 0:
                # 笔记不是文章：缩进小、忽有忽无，多数几乎不缩，偶尔才缩一下
                if random.random() < 0.12:
                    ind = size_px * random.uniform(0.8, 1.4)
                else:
                    ind = size_px * random.uniform(0.0, 0.55)
            x = left * hc.Z + ind + drift + para_dx + random.uniform(-0.9, 0.9) * hc.Z
            shown = apply_enum(line, enum_form) if kind == "p" else line
            shift = enum_shift if (kind == "p" and line and line[0] in ENUM_NUM) else (0.0, 0.0)
            hc.draw_text_line(img, shown, x, y, font, size_px, head_shift=shift)
            y += para_lh + random.uniform(-0.7, 0.9) * hc.Z
        # 同一条目内的下一行紧贴着写（间距交给 gap 去拉开条目）
        if not (bi + 1 < len(blocks) and blocks[bi + 1][0] == "gap"):
            y += line_h * random.uniform(0.0, 0.06)
    pages.append(img)

    hc.save_pdf(pages, args.output)
    print(f"完成：{args.output}（{len(pages)} 页）")
    if args.receipt:
        write_receipt(args.output, pages, args, args.input)


if __name__ == "__main__":
    main()
