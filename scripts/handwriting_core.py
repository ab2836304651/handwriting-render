# -*- coding: utf-8 -*-
"""
手写体渲染核心引擎
把文字逐字绘制成"像真人手写"的效果：整页统一倾斜 + 单字微差 + 弹性变形 + 随机墨色。
所有坐标单位：pt（1/72 英寸），内部按 DPI 转像素。
"""
import os
import math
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
# 段级墨色偏置：真人写一段时笔压基本一致，段与段之间才变化（由调用方设置）
INK_BIAS = 0


def seed_all(seed):
    """同时播种 random 与 numpy：弹性变形用 np.random，只播 random 会导致同 seed 出图不同。"""
    random.seed(seed)
    np.random.seed(seed)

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
    """字符占宽：空格压缩到 0.28 字宽（手写中日期等通常不空格）。
    必须用"实际会渲染该字的字体"量宽——主字体缺字时其 .notdef 宽度可能为 0，
    直接量会把兜底字挤成一团重叠。"""
    if ch == " ":
        return size_px * 0.28
    return _font_for(ch, font, size_px).getlength(ch)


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


ENUM_DIGIT = {0x2460 + i: str(i + 1) for i in range(10)}   # ①..⑩
ENUM_DIGIT[0x24EA] = '0'


def _is_enum(ch):
    """圈数字/带点数字（①②…⑩、❶…、⒈…）：真人手写的编号大小位置最不统一"""
    o = ord(ch)
    return (0x2460 <= o <= 0x24FF) or (0x2776 <= o <= 0x2793) or (0x2488 <= o <= 0x249B)


def _paint_enum(g, gd, cp, size_px, font, S):
    """不用字体字形，手画圈 + 数字：椭圆可扁可圆、圈不闭口、线有粗细、数字大小偏心。"""
    ink = max(0, min(255, random.randint(INK_MIN, INK_MAX) + INK_BIAS))
    c = S / 2
    if random.random() < 0.18:                         # 大部分圈正常，偶尔一个大/小的
        rx = size_px * random.uniform(0.33, 0.55)
    else:
        rx = size_px * random.uniform(0.39, 0.47)
    ry = rx * random.uniform(0.78, 1.20)               # 圈可扁可长
    tilt = math.radians(random.uniform(-20, 20))       # 椭圆整体歪一点
    start = random.uniform(0, 360)
    gap = random.uniform(10, 42)                       # 缺口大小（手写圈很少完全封口）
    end = start + 360 - gap
    w = max(1, int(round(size_px * random.uniform(0.042, 0.075))))   # 线粗细不一
    pts = []
    n = 56
    for k in range(n + 1):
        a = math.radians(start + (end - start) * k / n)
        j = 1 + random.uniform(-0.045, 0.045)          # 手抖
        x, y = rx * j * math.cos(a), ry * j * math.sin(a)
        xr = x * math.cos(tilt) - y * math.sin(tilt)
        yr = x * math.sin(tilt) + y * math.cos(tilt)
        pts.append((c + xr, c + yr))
    gd.line(pts, fill=(ink, ink, ink, 255), width=w, joint="curve")
    # 偶尔补一笔：缺口处再接一小段弧，像人画圈时一笔没接上又添了一下
    if random.random() < 0.12:
        mid = math.radians(start + 360 - gap * random.uniform(0.25, 0.75))
        seg = math.radians(random.uniform(8, 26))
        w2 = max(1, int(round(w * random.uniform(0.7, 1.1))))
        pts2 = []
        for k in range(9):
            a = mid - seg / 2 + seg * k / 8
            j = 1 + random.uniform(-0.05, 0.05)
            x, y = rx * j * math.cos(a), ry * j * math.sin(a)
            xr = x * math.cos(tilt) - y * math.sin(tilt)
            yr = x * math.sin(tilt) + y * math.cos(tilt)
            pts2.append((c + xr, c + yr))
        gd.line(pts2, fill=(ink, ink, ink, 255), width=w2, joint="curve")
    # 圈里的数字：大小不一、位置偏心
    digit = ENUM_DIGIT[cp]
    dsize = size_px * random.uniform(0.50, 0.68)
    try:
        dfont = ImageFont.truetype(font.path, int(round(dsize)))
    except Exception:
        dfont = font
    db = gd.textbbox((0, 0), digit, font=dfont)
    dw, dh = db[2] - db[0], db[3] - db[1]
    dx = c - dw / 2 - db[0] + random.uniform(-0.06, 0.06) * size_px
    dy = c - dh / 2 - db[1] + random.uniform(-0.07, 0.05) * size_px
    # 描边一像素给数字加粗，否则细笔画在 300dpi 下会被抗锯齿吃掉
    gd.text((dx, dy), digit, font=dfont, fill=(ink, ink, ink, 255),
            stroke_width=max(1, int(size_px * 0.018)), stroke_fill=(ink, ink, ink, 255))


def draw_char(canvas, ch, cx, cy, font, size_px,
              rot_jitter=0.8, scale_lo=0.97, scale_hi=1.03,
              baseline_jitter=2.0, warp=0.3):
    """把单字渲染成独立图层，微旋转/缩放/变形/深浅后贴回画布"""
    dy_bias = 0.0
    hand_circle = _is_enum(ch) and ord(ch) in ENUM_DIGIT
    if hand_circle:
        # 编号：手画圈本身已带随机，外层只再做整体歪/飘
        rot_jitter, scale_lo, scale_hi, baseline_jitter = 6.0, 0.88, 1.12, 5.5
        cx += random.uniform(-0.10, 0.10) * size_px
        warp = max(warp, 0.35)
        dy_bias = -size_px * 0.045
    font = _font_for(ch, font, size_px)
    S = int(size_px * 2.4)
    g = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(g)
    if hand_circle:
        _paint_enum(g, gd, ord(ch), size_px, font, S)
    else:
        bbox = gd.textbbox((0, 0), ch, font=font)
        gw, gh = bbox[2] - bbox[0], bbox[3] - bbox[1]
        if gw <= 0 or gh <= 0:
            return
        ox = (S - gw) // 2 - bbox[0]
        oy = (S - gh) // 2 - bbox[1]
        v = max(0, min(255, random.randint(INK_MIN, INK_MAX) + INK_BIAS))
        gd.text((ox, oy), ch, font=font, fill=(v, v, v, 255))
    if warp > 0:
        g = elastic_warp(g, strength=warp)
    ang = PAGE_TILT + random.uniform(-rot_jitter, rot_jitter)
    g = g.rotate(ang, resample=Image.BICUBIC, expand=False)
    sc = random.uniform(scale_lo, scale_hi)
    ns = max(1, int(S * sc))
    g = g.resize((ns, ns), Image.BICUBIC)
    dy = random.uniform(-baseline_jitter, baseline_jitter) + dy_bias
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


def draw_text_line(canvas, line, x, y, font, size_px, head_shift=(0.0, 0.0)):
    """逐字画一整行（y 为字中心）。head_shift 只作用于行首字符（编号位置姿态）"""
    wave = 0.0
    for i, ch in enumerate(line):
        dx, dy = head_shift if i == 0 else (0.0, 0.0)
        wave += random.uniform(-0.22, 0.22)        # 行内基线平缓起伏，字不钉在直线上
        wave = max(-1.1, min(1.1, wave))
        cw = char_w(font, ch, size_px)
        draw_char(canvas, ch, x + cw / 2 + dx, y + dy + wave, font, size_px)
        x += cw + random.uniform(-1.6, 2.0)   # 字距不均：写快了会粘连、慢了会拉开
        if _is_enum(ch):
            # 编号后面的间距忽紧忽松（有时贴着一个字，有时拉开半格）
            x += random.uniform(-0.06, 0.32) * size_px
        elif ch in PUNCT_AFTER:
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
