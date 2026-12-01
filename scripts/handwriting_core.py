# -*- coding: utf-8 -*-
"""
手写体渲染核心引擎
把文字逐字绘制成"像真人手写"的效果：整页统一倾斜 + 单字微差 + 弹性变形 + 随机墨色。
所有坐标单位：pt（1/72 英寸），内部按 DPI 转像素。
"""
import os
import random
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont

# ---------- 全局参数（可被调用方覆盖） ----------
DPI = 300
Z = DPI / 72.0
PAGE_W_PT, PAGE_H_PT = 595.0, 842.0     # A4
PAGE_W, PAGE_H = int(PAGE_W_PT * Z), int(PAGE_H_PT * Z)

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")
FONT_MAIN = os.path.join(FONT_DIR, "JasonHandwriting8.ttf")
FONT_FALLBACK = os.path.join(FONT_DIR, "YShiWrittenSC-Regular.ttf")

# 行首禁则：这些标点不允许出现在行首
NO_START = set("，。、；：？！）】》”’…—,.;:?!)")
# 标点后额外留白（模拟手写停顿）
PUNCT_AFTER = set("，。、；：？！,.;:?!")

# 墨色范围（RGB 深灰，纯黑一眼是打印）
INK_MIN, INK_MAX = 12, 46
# 字体缺失时的缓存
_MAIN_CMAP, _FALLBACK_CMAP, _FONT_CACHE = set(), set(), {}
# 每页统一倾斜角（真人一页之内写字方向基本一致）
PAGE_TILT = 0.0


# ---------- 字体与缺字兜底 ----------
def init_cmaps(main_path=FONT_MAIN, fallback_path=FONT_FALLBACK):
    global _MAIN_CMAP, _FALLBACK_CMAP
    _MAIN_CMAP = set(TTFont(main_path).getBestCmap())
    _FALLBACK_CMAP = set(TTFont(fallback_path).getBestCmap())


def _font_for(ch, font, size_px):
    """主字体缺字时切换到后备字体"""
    if not _MAIN_CMAP or ord(ch) in _MAIN_CMAP or ord(ch) not in _FALLBACK_CMAP:
        return font
    key = int(round(size_px))
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(FONT_FALLBACK, key)
    return _FONT_CACHE[key]


def char_w(font, ch, size_px):
    """字符占宽：空格压缩到 0.28 字宽（手写中日期等通常不空格）"""
    if ch == " ":
        return size_px * 0.28
    return font.getlength(ch)


# ---------- 单字绘制 ----------
def elastic_warp(g, strength=0.3, sigma=6):
    """轻微弹性变形。字形是单色的，只对 alpha 通道重采样，比 4 通道快约 4 倍"""
    arr = np.array(g)
    alpha = arr[:, :, 3].astype(np.float32)
    if alpha.max() == 0:
        return g
    h, w = alpha.shape
    dx = gaussian_filter(np.random.randn(h, w), sigma) * strength * 27
    dy = gaussian_filter(np.random.randn(h, w), sigma) * strength * 27
    yy, xx = np.mgrid[0:h, 0:w]
    a2 = map_coordinates(alpha, np.array([yy + dy, xx + dx]), order=1, mode="constant", cval=0)
    out = np.empty_like(arr)
    out[:, :, 0] = arr[:, :, 0]
    out[:, :, 1] = arr[:, :, 1]
    out[:, :, 2] = arr[:, :, 2]
    out[:, :, 3] = np.clip(a2, 0, 255).astype(np.uint8)
    return Image.fromarray(out)


def draw_char(canvas, ch, cx, cy, font, size_px,
              rot_jitter=0.8, scale_lo=0.97, scale_hi=1.03,
              baseline_jitter=1.5, warp=0.3):
    """把单字渲染成独立图层，微旋转/缩放/变形/深浅后贴回画布"""
    font = _font_for(ch, font, size_px)
    S = int(size_px * 2.4)
    g = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(g)
    bbox = gd.textbbox((0, 0), ch, font=font)
    gw, gh = bbox[2] - bbox[0], bbox[3] - bbox[1]
    if gw <= 0 or gh <= 0:
        return
    ox = (S - gw) // 2 - bbox[0]
    oy = (S - gh) // 2 - bbox[1]
    v = random.randint(INK_MIN, INK_MAX)
    gd.text((ox, oy), ch, font=font, fill=(v, v, v, 255))
    if warp > 0:
        g = elastic_warp(g, strength=warp)
    ang = PAGE_TILT + random.uniform(-rot_jitter, rot_jitter)
    g = g.rotate(ang, resample=Image.BICUBIC, expand=False)
    sc = random.uniform(scale_lo, scale_hi)
    ns = max(1, int(S * sc))
    g = g.resize((ns, ns), Image.BICUBIC)
    dy = random.uniform(-baseline_jitter, baseline_jitter)
    canvas.paste(g, (int(cx - ns / 2), int(cy + dy - ns / 2)), g)


# ---------- 排版 ----------
def wrap_paras(paras, font, max_w, indent_px, size_px):
    """按像素宽度分段换行，带首行缩进与行首禁则"""
    out = []
    for p in paras:
        lines, cur, w, first = [], "", 0.0, True
        for ch in p:
            limit = max_w - (indent_px if first else 0)
            cw = char_w(font, ch, size_px)
            if ch in PUNCT_AFTER:
                cw += size_px * 0.12
            if w + cw > limit and cur:
                if ch in NO_START:
                    cur += ch
                    lines.append(cur)
                    cur, w, first = "", 0.0, False
                    continue
                lines.append(cur)
                cur, w, first = ch, cw, False
            else:
                cur += ch
                w += cw
        if cur:
            lines.append(cur)
        out.append(lines)
    return out


def render_block(canvas, paras, box_pt, font_path, size_pt=15, line_h_pt=19.5,
                 indent_chars=2, top_pad_pt=4, left_pad_pt=4, para_gap=0.1):
    """在 pt 坐标框内渲染多段文字，返回 (最后 y 像素, 框底 y 像素)"""
    x0, y0, x1, y1 = [v * Z for v in box_pt]
    size_px = size_pt * Z
    font = ImageFont.truetype(font_path, int(round(size_px)))
    max_w = (x1 - x0) - left_pad_pt * Z - 14
    indent_px = size_px * indent_chars
    line_h = line_h_pt * Z
    y = y0 + top_pad_pt * Z + size_px * 0.85
    for lines in wrap_paras(paras, font, max_w, indent_px, size_px):
        for i, line in enumerate(lines):
            x = x0 + left_pad_pt * Z + random.uniform(-3, 3)
            if i == 0:
                x += indent_px
            for ch in line:
                cw = char_w(font, ch, size_px)
                draw_char(canvas, ch, x + cw / 2, y, font, size_px)
                x += cw + random.uniform(-0.8, 1.2)
                if ch in PUNCT_AFTER:
                    x += size_px * 0.12
            y += line_h + random.uniform(-1.0, 1.0)
        y += line_h * para_gap
    return y, y1


def auto_render_block(canvas, paras, box_pt, font_path,
                      sizes=(19.0, 18.5, 18.0, 17.5, 17.0, 16.5, 16.0,
                             15.5, 15.0, 14.5, 14.0),
                      lh_ratio=1.45, para_gap=0.1):
    """从大到小试字号，选第一个能装下的——让每个栏目尽量写满（真人写满格子也是这么做的）"""
    x0, y0, x1, y1 = [v * Z for v in box_pt]
    max_w = (x1 - x0) - 4 * Z - 14
    avail = (y1 - y0) - 8 * Z
    chosen = sizes[-1]
    for s in sizes:
        size_px = s * Z
        font = ImageFont.truetype(font_path, int(round(size_px)))
        lines = wrap_paras(paras, font, max_w, size_px * 2, size_px)
        n = sum(len(l) for l in lines)
        overhead = (4 + s * 0.85) * Z      # top_pad + 首行偏移
        jitter = n * 2.2                   # 逐行基线抖动的安全余量
        total = (overhead + n * s * lh_ratio * Z
                 + len(paras) * s * lh_ratio * Z * para_gap + jitter)
        if total <= avail:
            chosen = s
            break
    return render_block(canvas, paras, box_pt, font_path, chosen, chosen * lh_ratio,
                        para_gap=para_gap)


def draw_field(canvas, text, box_pt, font_path, size_pt=11, max_lines=2, align="left"):
    """单/多行字段（表格里的时间、地点等），自动换行并垂直居中"""
    x0, y0, x1, y1 = [v * Z for v in box_pt]
    size_px = size_pt * Z
    font = ImageFont.truetype(font_path, int(round(size_px)))
    max_w = (x1 - x0) - 10 * Z
    lines, cur, w = [], "", 0.0
    for ch in text:
        cw = char_w(font, ch, size_px)
        if w + cw > max_w and cur:
            if ch in NO_START:
                cur += ch
                lines.append(cur)
                cur, w = "", 0.0
                continue
            lines.append(cur)
            cur, w = ch, cw
        else:
            cur += ch
            w += cw
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        return False
    line_h = size_px * 1.22
    y = y0 + (y1 - y0 - len(lines) * line_h) / 2 + line_h * 0.55
    for line in lines:
        if align == "center":
            tw = sum(char_w(font, c, size_px) for c in line)
            x = x0 + (x1 - x0 - tw) / 2
        else:
            x = x0 + 3 * Z + random.uniform(-2, 2)
        for ch in line:
            cw = char_w(font, ch, size_px)
            draw_char(canvas, ch, x + cw / 2, y, font, size_px)
            x += cw + random.uniform(-0.8, 1.2)
        y += line_h
    return True


def draw_text_line(canvas, line, x, y, font, size_px):
    """逐字画一整行（y 为字中心）"""
    for ch in line:
        cw = char_w(font, ch, size_px)
        draw_char(canvas, ch, x + cw / 2, y, font, size_px)
        x += cw + random.uniform(-0.8, 1.2)
        if ch in PUNCT_AFTER:
            x += size_px * 0.12


def draw_line(canvas, text, box_pt, font_path, size_pt=11, align="center"):
    """单行文字（封面横线填空等）"""
    x0, y0, x1, y1 = [v * Z for v in box_pt]
    size_px = size_pt * Z
    font = ImageFont.truetype(font_path, int(round(size_px)))
    tw = sum(char_w(font, c, size_px) for c in text)
    x = x1 - (x1 - x0 - tw) / 2 - tw / 2 if align == "center" else x0 + random.uniform(1, 4)
    y = (y0 + y1) / 2 + size_px * 0.06
    for ch in text:
        cw = char_w(font, ch, size_px)
        draw_char(canvas, ch, x + cw / 2, y, font, size_px)
        x += cw + random.uniform(-0.6, 1.2)


# ---------- 页面 ----------
def new_page(color=(252, 251, 249)):
    return Image.new("RGB", (PAGE_W, PAGE_H), color)


def save_pdf(pages, path):
    pages[0].save(path, save_all=True, append_images=pages[1:], resolution=DPI)
    return path
