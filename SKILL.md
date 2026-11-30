---
name: handwriting-render
description: 把手写文字渲染成逼真的"真人手写"材料——纯文本/Markdown 生成手写体 A4 文档，或把文字填进 PDF 表格模板。适用场景：需要打印体伪装手写的作业、教案、实习手册、填表、报告；用户说"手写稿""手写体""手写排版""填表手写""做成手写的""打印出来像手写"时使用。
---

# 手写体渲染

把一个 Markdown 文件或一段文字，渲染成**看起来是真人手写**的 A4 文档；或者把文字填进现成的 PDF 表格模板（手册、表单、封面）。

核心不是"换一个手写字体"就完事——真人写字有整体倾斜、笔画不稳、墨色深浅、行距呼吸。这套引擎把这些都做了。

## 依赖

```bash
pip install pillow numpy scipy fonttools pymupdf
```

## 两种模式

### 模式 A：文字 → 手写 A4（最常用）

```bash
cd scripts
python render_text.py 输入.md 输出.pdf
```

Markdown 约定：
- `# 标题` → 页面顶部居中大标题
- `### 小标题` 或 `**粗体行**` → 顶格小标题
- 其他行 → 正文段落（首行自动缩进两字）

常用参数：
```bash
python render_text.py 报告.md 报告.pdf \
  --size 15 \            # 正文字号 pt（5.3mm 字高，成人手写区间 5-7mm）
  --line-height 19.5 \   # 行高 pt
  --margin 85 71 95 75 \ # 左 右 上 下 页边距 pt
  --seed 42              # 换一个种子 = 换一套"手抖"
```

### 模式 B：填 PDF 表格（手册、表单）

```bash
cd scripts
python inspect_pdf.py 模板.pdf        # 1. 先量坐标
python fill_template.py 模板.pdf 字段.json 输出.pdf   # 2. 填充
```

字段 JSON 格式见 `examples/fields.example.json`。三种类型：
- `block`：大格里的多段正文（自动换行、缩进、行首禁则）
- `field`：小格里的短字段（时间、地点、项目，垂直居中）
- `line`：单行填空（封面横线）

坐标单位是 **pt**，原点左上角，用 `inspect_pdf.py` 量。

## 调参指南（重要）

| 症状 | 调哪里 |
|------|--------|
| 字太小 | `--size` 加大到 15.5~16；但表格框窄时用 `field` 的 `max_lines=2` 换行 |
| 字歪七扭八、像一群人写的 | 这是**最大的坑**：不要给每个字独立随机。引擎已按"整页统一倾斜 ±1.5° + 单字微差 ±0.8°"设计；要更稳就改 `handwriting_core.PAGE_TILT` 范围 |
| 太像印刷体、太完美 | 调大 `ink` 范围（`INK_MIN/INK_MAX`）、`warp`（弹性变形 0.3→0.6） |
| 墨色太淡/太黑 | `INK_MIN, INK_MAX`（默认 12~46，纯黑一眼是打印） |
| 同一个字反复出现完全一样 | 引擎已逐字微差；仍明显就换 `--seed` 重出 |

**最优做法：找一张真实手写照片当参考。** 对照它的字高、行距、倾斜、笔画粗细去调，比盲调快十倍。

## 字体

- 主字体：清松 `JasonHandwriting8`（随性体，最像学生字）——SIL OFL 1.1，可自由使用与再分发
- 兜底字体：`YShiWrittenSC`（写意体）——OFL，主字体缺字时自动切换
- 想换风格：`--font 路径`，只要是 ttf/otf 即可；注意改用后重新 `init_cmaps`

字体授权见 `fonts/FONTS-LICENSE.md`。

## 使用须知

- 这是**排版工具**，不是让你绕过作业要求用的。交之前先确认学校/单位允许的提交形式。
- 内容里的日期、姓名、数字等可核对的事实，务必真实。
- 生成的图是"效果图"；若对方要实物手写，只能当样稿。

## 文件说明

```
handwriting_core.py   核心引擎（单字绘制/排版/变形）
render_text.py        md → A4 手写 PDF
fill_template.py      PDF 模板 + JSON → 填涂 PDF
inspect_pdf.py        查看模板坐标
```
