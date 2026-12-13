# -*- coding: utf-8 -*-
"""
把文字手写填充进 PDF 模板（表格、表单、手册封面等）。

用法：
    python fill_template.py 模板.pdf 字段.json 输出.pdf [--seed 42]

字段 JSON 格式（坐标单位 pt，原点在页面左上角）：
{
  "font": "可选的字体路径，默认用内核内置主字体",
  "fields": [
    {"page": 1, "type": "block", "box": [x0, y0, x1, y1],
     "text": "第一段\n\n第二段", "size": 15, "line_height": 19.5},
    {"page": 2, "type": "field", "box": [x0, y0, x1, y1],
     "text": "2026年9月14日", "size": 11, "max_lines": 2},
    {"page": 1, "type": "line", "box": [x0, y0, x1, y1],
     "text": "2026.9.14", "size": 11, "align": "center"}
  ]
}

type 说明：
  block  —— 多段正文，自动换行、首行缩进、行首禁则（表格大格用）
  field  —— 单/多行短字段，垂直居中（时间、地点、项目等小格用）
  line   —— 单行填空（封面横线用，align 可选 center/left）

坐标怎么量：先跑 inspect_pdf.py 看模板的文本块与线条坐标。
"""
import os
import re
import sys
import json
import random
import argparse
import fitz
from PIL import Image
import handwriting_core as hc


def draw_block(img, field, font_path):
    paras = [p.strip().replace("\n", "")
             for p in re.split(r"\n\s*\n", field["text"]) if p.strip()]
    y_end, y_lim = hc.render_block(
        img, paras, field["box"], font_path,
        field.get("size", 15), field.get("line_height", 19.5))
    return y_end <= y_lim


def main():
    ap = argparse.ArgumentParser(description="手写填充 PDF 模板")
    ap.add_argument("template")
    ap.add_argument("fields_json")
    ap.add_argument("output")
    ap.add_argument("--seed", type=int, default=20261130)
    args = ap.parse_args()

    hc.seed_all(args.seed)
    spec = json.load(open(args.fields_json, encoding="utf-8"))
    font_path = spec.get("font", hc.FONT_MAIN)
    hc.init_cmaps(font_path)

    doc = fitz.open(args.template)
    result, warnings = [], []
    for idx, page in enumerate(doc):
        pno = idx + 1
        hc.PAGE_TILT = random.uniform(-1.5, 1.5)
        pix = page.get_pixmap(dpi=hc.DPI)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        for f in spec["fields"]:
            if f.get("page") != pno:
                continue
            t = f.get("type", "field")
            if t == "block":
                if not draw_block(img, f, font_path):
                    warnings.append(f"第{pno}页 block 可能溢出：{f['text'][:20]}...")
            elif t == "field":
                ok = hc.draw_field(img, f["text"], f["box"], font_path,
                                   f.get("size", 11), f.get("max_lines", 2),
                                   f.get("align", "left"))
                if not ok:
                    warnings.append(f"第{pno}页 field 放不下：{f['text'][:20]}...")
            elif t == "line":
                hc.draw_line(img, f["text"], f["box"], font_path,
                             f.get("size", 11), f.get("align", "center"))
        result.append(img)
        print(f"P{pno} 完成")

    hc.save_pdf(result, args.output)
    print(f"输出：{args.output}（{len(result)} 页）")
    if warnings:
        print("⚠ 警告：")
        for w in warnings:
            print("  -", w)


if __name__ == "__main__":
    main()
