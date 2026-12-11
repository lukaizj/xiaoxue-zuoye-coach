#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
作业日报生成器（通用引擎）
==========================
把一份结构化 JSON 渲染成「A4 打印 + 手机自适应」的单文件 HTML 日报。
版式、配色、区块顺序全部由本引擎决定，调用方只提供内容。
证据图以 base64 内嵌 → 日报是自包含单文件，发给谁都不断图。

用法:
    python build_daily.py data.json [--out-dir 目录]

data.json:
{
  "root": "工作区绝对路径",          // 证据图相对此目录；缺省 = 当前目录
  "out_dir": "可选输出目录",          // 缺省 = root
  "marks": {                         // 可选，红笔标注配置（见 annotate.py）
    "错题档案/证据/x.png": [
      {"kind": "circle", "box": [33,50,46,92], "label": "少 s -> bars", "side": "above"}
    ]
  },
  "days": [ {单份日报数据} ],           // 字段说明见 references/archive-schema.md
  "img_min_pct": 18                    // 可选：截图最小显示宽度（%容器宽）。
}                                      // 截图默认按「裁剪占原照比例」等比显示（读 scale.json），
                                       // 小图不再拉伸放大；低于下限的抬到下限保证可读。

截图显示尺寸怎么来的（重要）：
    mark_all.py / crop_evidence.py 裁图时会把每张图的 crop_w/src_w 写进同目录
    scale.json；本脚本据此让截图「占原卷多少就显示多少」。旧截图没有 scale.json
    时自动兜底：只缩小不放大（width:auto, max-width:100%）。
"""
import base64
import json
import os
import sys


CSS = """
* { box-sizing: border-box; }
:root {
  --ink: #1F1F1D; --muted: #6B6A64; --faint: #94918A;
  --line: #E3E0D9; --wash: #F6F5F1;
  --accent: #1D4E6F; --accent-soft: #E8F0F5;
  --red: #A93A2C; --red-soft: #FDF9F7; --red-line: #E8CFC8;
  --green: #2D6A4F; --amber: #8A5A16;
}
html { -webkit-font-smoothing: antialiased; }
body {
  margin: 0; background: #ECEAE5; color: var(--ink);
  font-family: "PingFang SC", "HarmonyOS Sans SC", "Microsoft YaHei", system-ui, sans-serif;
  font-size: 10.5pt; line-height: 1.72;
}
.page {
  width: 210mm; min-height: 297mm; padding: 16mm;
  margin: 0 auto; background: #fff;
  box-shadow: 0 1px 5px rgba(0,0,0,.1);
  position: relative; display: flex; flex-direction: column;
}
.rh { display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 1.5px solid var(--ink); padding-bottom: 3mm; margin-bottom: 6mm; }
.rh .l .k { font-size: 7.5pt; letter-spacing: .2em; color: var(--faint); margin-bottom: 1mm; }
.rh .l h1 { font-size: 17pt; font-weight: 600; margin: 0; letter-spacing: -.01em; }
.rh .r { text-align: right; font-size: 8.5pt; color: var(--muted); line-height: 1.8; }
.rh .r b { color: var(--ink); font-weight: 600; font-size: 10pt; }
.rh .r .id { font-family: ui-monospace, "SF Mono", Consolas, monospace; font-size: 8pt; color: var(--faint); letter-spacing: .04em; }

.brief { font-size: 9.5pt; color: var(--muted); margin-bottom: 7mm; }
.brief b { color: var(--ink); font-weight: 600; }

.sect { font-size: 8.5pt; letter-spacing: .16em; color: var(--accent); font-weight: 600; margin: 0 0 3mm; padding-bottom: 1.5mm; border-bottom: 1px solid var(--line); }

.wrong-box { border: 1px solid var(--red-line); background: var(--red-soft); padding: 4mm 5mm; margin-bottom: 4mm; }
.wrong-box .t { font-size: 7.2pt; letter-spacing: .16em; color: var(--red); margin-bottom: 2mm; }
.wrong-box h3 { font-size: 11.5pt; margin: 0 0 2.5mm; font-weight: 600; }
.pair { font-size: 9.5pt; color: var(--muted); margin-bottom: 3mm; }
.pair s { color: var(--red); }
.pair b { color: var(--green); font-weight: 600; }
.ev-img-wrap { margin: 0 0 3mm; }
/* 截图等比显示：宽度由内联 style（裁剪占原图比例）决定；
   没有 scale 数据的旧图走 auto——只缩小不放大，杜绝小图拉伸导致字体失真 */
.ev-img-wrap img { display: block; width: auto; max-width: 100%; margin: 0 auto;
                   border: 1px solid var(--line); }
.ev-img-wrap .cap { font-size: 7.2pt; color: var(--faint); text-align: center; margin-top: 1mm; letter-spacing: .08em; }
.why { font-size: 9.2pt; line-height: 1.72; color: var(--muted); }
.why b { color: var(--ink); }
.say { background: var(--accent-soft); padding: 3mm 4mm; font-size: 9.2pt; color: #173D56; line-height: 1.72; margin: 2.5mm 0 1.5mm; }
.say::before { content: "你可以这样说："; display: block; font-size: 7.2pt; letter-spacing: .1em; color: var(--accent); margin-bottom: 1mm; }
.tip { font-size: 8.2pt; color: var(--faint); margin-bottom: 2.5mm; }
.extra { font-size: 9pt; color: var(--muted); line-height: 1.72; border-top: 1px dashed var(--red-line); padding-top: 2.5mm; margin-top: 3mm; }
.extra b { color: var(--ink); }

.verify { border: 1px solid #EEDFC0; background: #FDFAF3; padding: 4mm 5mm; }
.verify .t { font-size: 7.2pt; letter-spacing: .16em; color: var(--amber); margin-bottom: 2mm; }
.verify ol { margin: 0; padding-left: 0; list-style: none; counter-reset: v; }
.verify li { counter-increment: v; position: relative; padding-left: 6mm; font-size: 9.2pt; color: var(--muted); line-height: 1.72; margin-bottom: 2mm; }
.verify li::before { content: counter(v); position: absolute; left: 0; top: .5mm; font-size: 8pt; color: var(--amber); font-weight: 600; }
.verify li b { color: var(--ink); }
.verify li .pos { color: var(--amber); font-weight: 600; }
.verify .foot-note { font-size: 8pt; color: var(--faint); margin-top: 1mm; }

.alerts { margin-top: 6mm; font-size: 8.5pt; color: var(--amber); border-top: .6px solid var(--line); padding-top: 2mm; }
.note { margin-top: 5mm; font-size: 8.5pt; color: var(--muted); border-top: .6px solid var(--line); padding-top: 2mm; line-height: 1.7; }
.note b { color: var(--ink); }

.cause { margin-top: 7mm; }
.cause table { width: 100%; border-collapse: collapse; font-size: 9pt; }
.cause th { text-align: left; font-weight: 600; font-size: 7.8pt; color: var(--muted); padding: 1.8mm 2mm; border-bottom: 1px solid var(--ink); letter-spacing: .02em; }
.cause td { padding: 2.4mm 2mm; border-bottom: .6px solid var(--line); vertical-align: top; color: var(--muted); }
.cause td:first-child { color: var(--ink); font-weight: 600; width: 26%; }
.cause td.n { width: 12%; }
.cause .sum { font-size: 8.5pt; color: var(--faint); margin-top: 2.5mm; }

.foot { margin-top: auto; font-size: 7pt; color: var(--faint); display: flex; justify-content: space-between; border-top: .6px solid var(--line); padding-top: 2mm; }
/* ── 打印（A4 纸质）：边距交给 @page，禁止跨页切断卡片，图片限高 ── */
@media print {
  @page { size: A4; margin: 14mm 12mm; }
  html, body { background: #fff; margin: 0; padding: 0; }
  /* 关键：不用 flex 容器分页（flex 子项在分页处会被裁掉/错位），改为普通块流 */
  .page { width: auto; min-height: 0; padding: 0; margin: 0; box-shadow: none; display: block; }

  /* 卡片允许跨页（填满页面），但卡内的图、小节标题永远不切 */
  .verify, .cause, .note, .alerts, .cause table, .cause tr, .cause tbody {
    break-inside: avoid; page-break-inside: avoid;
  }

  /* 标题不与它的正文分离：位置行、小节标题、错题标题都要跟着正文走 */
  .rh, .sect, .wrong-box .t, .wrong-box h3, .cause th, .verify .t {
    break-after: avoid; page-break-after: avoid;
  }

  /* 图片：连同图注一起不被切页；限高，避免一张图吃掉整页 */
  .ev-img-wrap { break-inside: avoid; page-break-inside: avoid; margin-bottom: 4mm; }
  .ev-img-wrap img { width: auto; max-width: 100%; max-height: 80mm; object-fit: contain; }

  .foot { margin-top: 8mm; break-inside: avoid; page-break-inside: avoid; }
  p, li, td { orphans: 2; widows: 2; }
}
/* ── 移动端（手机看日报）：取消 A4 固定版式，改为流式自适应 ── */
@media screen and (max-width: 900px) {
  body { background: #fff; font-size: 15px; line-height: 1.75; }
  .page { width: auto; min-height: 0; padding: 18px 15px 26px; margin: 0; box-shadow: none; display: block; }
  .rh { flex-direction: column; align-items: stretch; gap: 3px; padding-bottom: 10px; margin-bottom: 16px; }
  .rh .l h1 { font-size: 20px; line-height: 1.35; }
  .rh .r { text-align: left; display: flex; flex-wrap: wrap; gap: 4px 14px; align-items: baseline; }
  .brief { margin-bottom: 18px; }
  .wrong-box { padding: 14px 14px 16px; margin-bottom: 14px; }
  .wrong-box h3 { font-size: 17px; line-height: 1.45; }
  .ev-img-wrap img { width: auto; max-width: 100%; }
  .say { padding: 10px 12px; }
  table { font-size: 14px; }
  .foot { margin-top: 22px; }
}
"""

PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>__CSS__</style>
</head>
<body>
<div class="page">
  <div class="rh">
    <div class="l">
      <div class="k">作业日报</div>
      <h1>__H1__</h1>
    </div>
    <div class="r">
      <b>__DATE_CN__</b><br>
      判定 __N_BLANK__ 空<br>
      <span class="id">__DOC_ID__</span>
    </div>
  </div>

  <div class="brief">__BRIEF__</div>

  <div class="sect">错题 __ERR_TOTAL__ / __ERR_TOTAL__</div>
__WRONG_BLOCKS__
__VERIFY__
__CAUSE__
__ALERTS__
__NOTE__
  <div class="foot"><span>作业日报 · 只放需要你做的事</span><span>档案与图谱：需要时导出</span></div>
</div>
</body>
</html>
"""

WRONG_BLOCK = """  <div class="wrong-box">
    <div class="t">__LOC__</div>
    <h3>__HEAD__</h3>

__IMG_BLOCK__

    <div class="pair">
      __PAIR__
    </div>

    <div class="why">
      <b>为什么错：</b>__WHY__
    </div>

    <div class="say">
      __SAY__
    </div>
    <div class="tip">__TIP__</div>
__EXTRA__
  </div>
"""


def b64(path):
    """内嵌图：先缩到印刷够用的宽度再压成 JPEG，避免日报变成几 MB。
    文件不存在时返回空串（render 会整块跳过图片区），不让整份日报崩掉。"""
    if not path or not os.path.exists(path):
        print("  ! 证据图缺失，跳过:", path)
        return ""
    try:
        from PIL import Image
        import io
        im = Image.open(path)
        if im.width > 1100:
            im = im.resize((1100, round(im.height * 1100 / im.width)), Image.LANCZOS)
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=86, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except ImportError:
        # 没有 Pillow（如云端沙箱）：直接内嵌原图，不压缩。日报会大些，但图不丢。
        print("  ! 未安装 Pillow，证据图按原图内嵌:", path)
        mime = "image/png" if path.lower().endswith(".png") else "image/jpeg"
        with open(path, "rb") as f:
            return "data:%s;base64,%s" % (mime, base64.b64encode(f.read()).decode())

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from annotate import annotate  # 红笔标注工具（同目录）
except Exception as _e:            # 导入失败不应让日报生成整体崩掉
    annotate = None
    print("  ! 红笔标注不可用（%s），证据图将输出原图" % _e)


def ensure_marked(img_rel, marks_map, root):
    """有标注配置的证据图 -> 生成/复用 *_marked.png，返回新相对路径。"""
    if not img_rel:
        return img_rel
    marks = (marks_map or {}).get(img_rel)
    src_path = os.path.join(root, img_rel)
    if not marks or not os.path.exists(src_path):
        return img_rel
    out_rel = img_rel.rsplit(".", 1)[0] + "_marked.png"
    out_path = os.path.join(root, out_rel)
    ok = annotate(src_path, out_path, marks) if annotate else None
    return out_rel if (ok and os.path.exists(out_path)) else img_rel


def scale_pct(img_rel, root, min_pct=18.0):
    """证据图的等比显示宽度（占容器宽度的百分比）。

    依据：裁图脚本落盘的 scale.json，记录每张截图「裁剪宽 / 原照片全宽」。
    显示宽 = 该比例 × 容器宽 → 截图在日报里呈现与原卷相同的缩放倍率，
    大裁剪和小裁剪字体大小一致，小图不再被拉伸放大。

    min_pct 是可读性下限：比例过小的截图至少显示到 min_pct，避免小到看不清。
    找不到 scale 数据（旧图）返回 None，CSS 兜底为「只缩小、不放大」。
    """
    if not img_rel:
        return None
    p = os.path.join(root, img_rel.replace("\\", "/"))
    side = os.path.join(os.path.dirname(p), "scale.json")
    if not os.path.exists(side):
        return None
    try:
        m = json.load(open(side, encoding="utf-8"))
    except Exception:
        return None
    base = os.path.basename(p)
    rec = m.get(base)
    if rec is None and base.endswith("_marked.png"):
        # 标注版与干净版同框裁出，复用干净版的比例
        rec = m.get(base[:-len("_marked.png")] + ".png")
    if not rec or not rec.get("src_w"):
        return None
    pct = float(rec["crop_w"]) / float(rec["src_w"]) * 100.0
    return "%.1f%%" % max(min_pct, min(100.0, pct))


def render(d, root, marks_map=None, min_pct=18.0):
    blocks = []
    for e in d["errors"]:
        img = ensure_marked(e.get("image"), marks_map, root)
        src = b64(os.path.join(root, img)) if img else ""
        if src:
            pct = scale_pct(img, root, min_pct)
            style = ' style="width:%s"' % pct if pct else ""
            img_block = (
                '    <div class="ev-img-wrap">\n'
                '      <img src="%s" alt="错题原图：%s"%s>\n'
                '      <div class="cap">▲ 错题截图 · 红笔标注 · 摄于 %s</div>\n'
                '    </div>\n\n'
            ) % (src, e["head"], style, d["date_cn"])
        else:
            img_block = ""
        extra = '    <div class="extra">%s</div>\n' % e["extra"] if e.get("extra") else ""
        b = WRONG_BLOCK
        for k, v in [
            ("__LOC__", e["loc"]), ("__HEAD__", e["head"]), ("__IMG_BLOCK__", img_block),
            ("__DATE_CN__", d["date_cn"]), ("__PAIR__", e["pair"]),
            ("__WHY__", e["why"]), ("__SAY__", e["say"]), ("__TIP__", e.get("tip", "")),
            ("__EXTRA__", extra),
        ]:
            b = b.replace(k, v)
        blocks.append(b)

    verify = ""
    if d.get("verify"):
        li = "".join(
            '      <li><span class="pos">%s</span> —— <b>%s</b><br>%s</li>\n' % (v["pos"], v["q"], v["body"])
            for v in d["verify"]
        )
        verify = (
            '  <div class="sect" style="margin-top:9mm">待你核对 %d 处</div>\n'
            '  <div class="verify">\n    <div class="t">照片看不清，需要你翻本子确认</div>\n'
            '    <ol>\n%s    </ol>\n'
            '    <div class="foot-note">%s</div>\n  </div>\n'
        ) % (len(d["verify"]), li, d.get("verify_note", "核完告诉我结果，我更新错题档案。"))

    cause = ""
    if d.get("cause"):
        rows = "".join(
            '        <tr><td>%s</td><td class="n">%s</td><td>%s</td></tr>\n' % (c[0], c[1], c[2])
            for c in d["cause"]
        )
        cause = (
            '  <div class="cause">\n    <div class="sect">错因汇总</div>\n    <table>\n'
            '      <thead><tr><th>错因</th><th class="n">数量</th><th>涉及</th></tr></thead>\n'
            '      <tbody>\n%s      </tbody>\n    </table>\n'
            '    <div class="sum">%s</div>\n  </div>\n'
        ) % (rows, d["cause_sum"])

    alerts = '  <div class="alerts">%s</div>\n' % d["alerts"] if d.get("alerts") else ""

    note = '  <div class="note">%s</div>\n' % d["note"] if d.get("note") else ""

    out = PAGE
    for k, v in [
        ("__CSS__", CSS), ("__TITLE__", d["title"]), ("__H1__", d["h1"]),
        ("__DATE_CN__", d["date_cn"]), ("__N_BLANK__", str(d["n_blank"])),
        ("__DOC_ID__", d["doc_id"]), ("__BRIEF__", d["brief"]),
        ("__ERR_TOTAL__", str(len(d["errors"]))), ("__WRONG_BLOCKS__", "".join(blocks)),
        ("__VERIFY__", verify), ("__CAUSE__", cause), ("__ALERTS__", alerts), ("__NOTE__", note),
    ]:
        out = out.replace(k, v)
    return out


def filename_of(d):
    """文件名严格由大标题派生：四年级上 · 数学 · A / B -> 四年级上-数学-A-B-20261103.html"""
    base = d["title"].replace(" · ", "-").replace(" / ", "-").replace(" ", "")
    return "%s-%s.html" % (base, d["date_cn"].replace("-", ""))


def save(d, root, out_dir, marks_map=None, min_pct=18.0):
    path = os.path.join(out_dir, filename_of(d))
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(d, root, marks_map, min_pct))
    print("written:", path, os.path.getsize(path) // 1024, "KB")
    return path


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    data_path = sys.argv[1]
    data = json.load(open(data_path, encoding="utf-8"))
    root = data.get("root") or os.getcwd()
    out_dir = data.get("out_dir") or root
    os.makedirs(out_dir, exist_ok=True)
    marks = data.get("marks") or {}
    min_pct = float(data.get("img_min_pct", 18))
    for d in data["days"]:
        save(d, root, out_dir, marks, min_pct)


if __name__ == "__main__":
    main()
