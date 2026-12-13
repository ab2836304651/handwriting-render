# handwriting-render · 手写体渲染

把 Markdown 或纯文本渲染成**看起来是真人手写**的 A4 文档，或把文字填进 PDF 表格模板。

不是"换个手写字体"就完事——真人写字有整体倾斜、运笔不稳、墨色深浅、行距呼吸。这个引擎把这些逐字做了出来。

## 效果

- 逐字微旋转（±0.8°）+ 整页统一倾斜（±3°）
- 逐字微缩放（0.97~1.03）、基线抖动、行内基线平缓起伏、字距不均
- 弹性变形：笔画有轻微运笔扭曲，不是字库那种完美字形
- 随机墨色，**段级笔压一致**（一段偏深/偏淡，段与段之间才变）
- **松散度 `--loose`**：左边距慢漂、行距段间有疏密、缩进随手、行末参差——分层低频随机，不是逐行乱抖
- **编号 `--enum-mix`**：①～⑩ 不用字体字形，**笔画手绘椭圆**（可扁、不封口、偶尔补一笔），圈内数字大小偏心；条目之间还会换 `1.` / `1、` / `(1)` 等写法
- **日文材料**：日文字体当主字体 + 中文字体兜底（`--fallback`），日语行、中文行各用一支笔
- 缺字自动用兜底字体，量宽也走兜底字体（不会挤成一团）
- 同 `--seed` 逐像素可复现（random 与 numpy 同时播种）
- `--receipt` 生成导出回执：逐页像素哈希 + 首页复查图

## 安装

```bash
pip install pillow numpy scipy fonttools pymupdf
```

把整个 `handwriting-render` 文件夹放进：

- Claude Code：`~/.claude/skills/`
- 或任意位置，直接用命令行跑

## 快速开始

### 文字 → 手写 A4

```bash
cd scripts
python render_text.py ../examples/demo.md ../out/demo.pdf
```

参数：`--size 15 --line-height 19.5 --margin 85 71 95 75 --seed 42 --font 路径 --loose 1.5 --enum-mix 0.4`

日文 / 中日混排材料（日文字体当主字体、Jason8 兜底）：

```bash
python render_text.py 日文.md 日文.pdf \
  --font ../fonts/ZenKurenaido-Regular.ttf \
  --fallback ../fonts/JasonHandwriting8.ttf \
  --loose 1.5 --enum-mix 0.4
```

加 `--receipt` 会在 PDF 旁生成 `输出.receipt.json`（输入/参数/逐页像素哈希）和 `输出.review.png`（首页复查图）：

```bash
python render_text.py ../examples/demo.md ../out/demo.pdf --seed 42 --receipt
```

### 填 PDF 表格

```bash
cd scripts
python inspect_pdf.py 模板.pdf          # 量坐标
python fill_template.py 模板.pdf ../examples/fields.example.json 输出.pdf
```

字段 JSON 见 `examples/fields.example.json`。

## 调参

**最重要的一条**：找一张真实手写照片当参考，对照字高、行距、倾斜、笔画粗细去调，比盲调快十倍。

| 症状 | 调哪里 |
|------|--------|
| 字太小 | `--size` 15.5~16 |
| 歪七扭八像一群人写的 | 不要给每个字独立随机！引擎按"整页统一倾斜+单字微差"设计 |
| 太完美像印刷 | 调大 `INK_MIN/INK_MAX` 范围、`warp` |
| 墨色太淡 | `handwriting_core.INK_MIN/INK_MAX` |
| 排版太工整 | 调大 `--loose`（0=工整，1.5=随手）。注意：随机要**分层低频**，逐行独立乱抖反而一眼假 |
| 段间距太大 | 按真实手写对照量——条目之间通常只空 0~0.45 行，段落之间约半行 |
| 编号太齐 | `--enum-mix 0.4`（条目间换写法）+ `_paint_enum` 里的圈参数 |

## 字体

- 主：清松 JasonHandwriting8（OFL）
- 兜底：YShi Written SC（OFL）
- 日文：Zen Kurenaido（OFL）——假名与日文汉字齐全，中文缺字由 Jason8 兜底

三款均 SIL OFL 1.1，可自由使用与再分发。详见 `fonts/FONTS-LICENSE.md`。

## 使用须知

排版工具，请确保提交形式符合所在学校/单位的要求；内容中的事实务必真实。

## License

代码 MIT。字体各自遵循 SIL OFL 1.1。
