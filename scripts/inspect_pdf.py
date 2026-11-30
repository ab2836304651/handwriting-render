# -*- coding: utf-8 -*-
"""
查看 PDF 模板的坐标结构，辅助写 fill_template.py 的字段 JSON。

用法：
    python inspect_pdf.py 模板.pdf
    python inspect_pdf.py 模板.pdf --page 2

输出每页的文本块 bbox 与表格线坐标（单位 pt，原点左上角）。
"""
import sys
import argparse
import fitz


def main():
    ap = argparse.ArgumentParser(description="查看 PDF 模板坐标")
    ap.add_argument("pdf")
    ap.add_argument("--page", type=int, help="只看某一页（1 开始）")
    args = ap.parse_args()

    doc = fitz.open(args.pdf)
    for i, page in enumerate(doc):
        if args.page and i + 1 != args.page:
            continue
        r = page.rect
        print(f"=== 第 {i+1} 页 {r.width:.1f} x {r.height:.1f} pt ===")
        for b in page.get_text("dict")["blocks"]:
            for l in b.get("lines", []):
                txt = "".join(s["text"] for s in l["spans"]).strip()
                if txt:
                    x0, y0, x1, y1 = l["bbox"]
                    print(f"  文本 [{txt[:24]}] bbox=({x0:.1f}, {y0:.1f}, {x1:.1f}, {y1:.1f})")
        xs, ys = set(), set()
        for d in page.get_drawings():
            for item in d["items"]:
                if item[0] == "l":
                    p1, p2 = item[1], item[2]
                    if abs(p1.y - p2.y) < 0.5:
                        ys.add(round(p1.y, 1))
                    if abs(p1.x - p2.x) < 0.5:
                        xs.add(round(p1.x, 1))
                elif item[0] == "re":
                    rr = item[1]
                    xs |= {round(rr.x0, 1), round(rr.x1, 1)}
                    ys |= {round(rr.y0, 1), round(rr.y1, 1)}
        if xs:
            print(f"  竖线 X: {sorted(xs)}")
        if ys:
            print(f"  横线 Y: {sorted(ys)}")


if __name__ == "__main__":
    main()
