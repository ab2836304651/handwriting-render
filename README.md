# handwriting-render · 手写体渲染

把 Markdown 或纯文本渲染成**看起来是真人手写**的 A4 文档，或把文字填进 PDF 表格模板。

不是"换个手写字体"就完事——真人写字有整体倾斜、运笔不稳、墨色深浅、行距呼吸。这个引擎把这些逐字做了出来。

## 效果

- 逐字微旋转（±0.8°）+ 整页统一倾斜（±1.5°）
- 逐字微缩放（0.97~1.03）、基线抖动（±1.5px）
- 弹性变形：笔画有轻微运笔扭曲，不是字库那种完美字形
- 随机墨色（深灰 12~46，接近中性笔，纯黑一眼是打印）
- 行首禁则、标点后留气口、首行缩进
- 缺字自动用第二款字体兜底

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

参数：`--size 15 --line-height 19.5 --margin 85 71 95 75 --seed 42 --font 路径`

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

## 字体

- 主：清松 JasonHandwriting8（OFL）
- 兜底：YShi Written SC（OFL）

详见 `fonts/FONTS-LICENSE.md`。

## 使用须知

排版工具，请确保提交形式符合所在学校/单位的要求；内容中的事实务必真实。

## License

代码 MIT。字体各自遵循 SIL OFL 1.1。
