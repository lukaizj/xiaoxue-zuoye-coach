#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一次出全部产物：证据图 + 整页标注 + 验收小图
=============================================
为什么有这个脚本：过去要先裁图、再标注、再回看整页大图，每轮都在缩略图上
目测百分比，偏了再改，一个班次的批改能烧掉十几次视觉读图。根因是坐标单位
不统一——视觉模型看局部图报像素最准，脚本却只吃百分比。

本脚本只认一种坐标：**原图像素**。给一份 JSON，一次吐三类产物：
    1) 每题证据图（干净原题 + 带红笔标注各一张）
    2) 整页标注图
    3) N 张验收小图（横向切带，宽度压到 900px，回看成本低）

用法：
    python scripts/mark_all.py marks.json
    python scripts/mark_all.py marks.json --scale 2 --bands 3

marks.json：
{
  "src": "作业.jpg",
  "out_dir": "错题档案/证据/2026-2027_四年级上",
  "prefix": "E-20261103",
  "marks": [
    {"id": "01", "px": [540, 680, 700, 760], "kind": "circle",  "label": "AC 键选错"},
    {"id": "02", "px": [120, 1200, 400, 1290], "kind": "dashed", "label": "待核对", "side": "below"}
  ]
}

坐标怎么来（关键，别再目测百分比）：
    先用 crop_evidence.py --px 把可疑区域裁出来放大发给视觉模型，
    让它在这个**局部图**上直接报像素，再用局部图的偏移量换算回原图像素：
        原图 x = 局部裁剪起点 x + 局部图内 x
    局部图 1:1 不缩放时，报出来的像素可以直接相加，误差最小。

坐标含义：px 框就是**最终红圈的范围**，脚本不会再向外扩（pad=0），
所以你圈多大、画出来就多大，不会出现"看着对、圈偏了"。
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from PIL import Image
    _PIL_OK = True
except ImportError:
    Image = None
    _PIL_OK = False


def _pct(px, w, h):
    """原图像素框 → annotate 需要的百分比框。"""
    x1, y1, x2, y2 = px
    return (x1 * 100.0 / w, y1 * 100.0 / h, x2 * 100.0 / w, y2 * 100.0 / h)


def _record_scales(out_dir, recs):
    """把每张产出图的「裁剪宽/原图全宽」合并写进 scale.json。
    日报/汇总按这个比例决定显示宽度：截图占原卷多少，就显示多大，
    小图不会被拉伸放大（否则字体比例失真，家长看排版会觉得乱）。"""
    import json as _json
    side = os.path.join(out_dir, "scale.json")
    data = {}
    if os.path.exists(side):
        try:
            data = _json.load(open(side, encoding="utf-8"))
        except Exception:
            data = {}
    for fname, (crop_w, src_w) in recs.items():
        data[fname] = {"crop_w": int(crop_w), "src_w": int(src_w)}
    with open(side, "w", encoding="utf-8") as f:
        _json.dump(data, f, ensure_ascii=False, indent=1)


def build(src, out_dir, prefix, marks, bands=3, scale=2.0, band_width=900, pad_px=12):
    from annotate import annotate

    im = Image.open(src).convert("RGB")
    W, H = im.size
    os.makedirs(out_dir, exist_ok=True)
    made = []
    scale_recs = {}   # 文件名 -> (裁剪宽 px, 原图全宽 px)

    # ---- 1) 整页标注（保持原尺寸，后面所有裁剪都从这张图上取，只画一次）----
    norm = []
    for m in marks:
        box = _pct(m["px"], W, H)
        norm.append({"kind": m.get("kind", "circle"), "box": box,
                     "label": m.get("label", ""), "side": m.get("side", "above")})
    full_path = os.path.join(out_dir, "整页-标注.png")
    annotate(src, full_path, norm, max_width=None, pad=0)
    marked = Image.open(full_path).convert("RGB")
    made.append(("整页标注", full_path))
    scale_recs["整页-标注.png"] = (W, W)

    # ---- 2) 每题证据图：干净原题 + 标注版 ----
    for m in marks:
        mid = str(m.get("id") or len(made))
        x1, y1, x2, y2 = m["px"]
        box = (max(0, x1 - pad_px), max(0, y1 - pad_px),
               min(W, x2 + pad_px), min(H, y2 + pad_px))
        if box[2] - box[0] < 4 or box[3] - box[1] < 4:
            print("  ! %s 坐标框太小或越界，跳过：%s" % (mid, m["px"]))
            continue
        for tag, canvas in (("", im), ("-marked", marked)):
            piece = canvas.crop(box)
            if scale and scale != 1:
                piece = piece.resize((round(piece.width * scale), round(piece.height * scale)),
                                     Image.LANCZOS)
            p = os.path.join(out_dir, "%s-%s%s.png" % (prefix, mid, tag))
            piece.save(p)
            made.append(("证据图 %s%s" % (mid, tag), p))
            scale_recs["%s-%s%s.png" % (prefix, mid, tag)] = (box[2] - box[0], W)

    # ---- 3) 验收小图：横向切带，压到 band_width，只回看这个 ----
    for i in range(max(1, bands)):
        y0 = int(H * i / bands)
        y1 = int(H * (i + 1) / bands)
        strip = marked.crop((0, y0, W, y1))
        if strip.width > band_width:
            strip = strip.resize((band_width, round(strip.height * band_width / strip.width)),
                                 Image.LANCZOS)
        p = os.path.join(out_dir, "验收-%d.png" % (i + 1))
        strip.save(p)
        made.append(("验收 %d/%d" % (i + 1, bands), p))

    _record_scales(out_dir, scale_recs)
    return W, H, made


def main():
    if not _PIL_OK:
        print("此脚本需要 Pillow：pip install pillow")
        return 2
    ap = argparse.ArgumentParser()
    ap.add_argument("plan", help="marks.json 路径")
    ap.add_argument("--scale", type=float, default=2.0, help="证据图放大倍数，默认 2")
    ap.add_argument("--bands", type=int, default=3, help="验收小图切几条，默认 3")
    ap.add_argument("--band-width", type=int, default=900, help="验收小图宽度，默认 900")
    ap.add_argument("--pad-px", type=int, default=12, help="证据图四周留白像素，默认 12")
    a = ap.parse_args()

    with open(a.plan, encoding="utf-8") as f:
        plan = json.load(f)
    marks = plan.get("marks") or []
    if not marks:
        print("marks 为空，无事可做")
        return 1
    for m in marks:
        if "px" not in m:
            print("每条 mark 必须有 px（原图像素），第 %s 条没有" % m.get("id"))
            return 1

    src = plan["src"]
    out_dir = plan.get("out_dir") or os.path.dirname(os.path.abspath(src))
    prefix = plan.get("prefix") or "E"
    W, H, made = build(src, out_dir, prefix, marks, a.bands, a.scale, a.band_width, a.pad_px)

    print("原图 %dx%d，产出 %d 个文件 → %s" % (W, H, len(made), out_dir))
    for name, p in made:
        print("  %-14s %s" % (name, os.path.basename(p)))
    print()
    print("下一步：只看「验收-*.png」（每个约 %dpx 宽，读图成本低），"
          "别再看整页大图。都对就直接进日报。" % a.band_width)
    return 0


if __name__ == "__main__":
    sys.exit(main())
