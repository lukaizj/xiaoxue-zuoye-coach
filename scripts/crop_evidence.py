#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
证据截图裁剪 + 坐标定位工具
============================
按百分比坐标从作业照片裁出证据图，并可叠加"百分比网格"用于定位错误位置。

为什么要有网格模式：红笔标注的坐标是相对百分比，靠肉眼估百分之多少很容易偏。
先用 --grid 出一张带网格的预览，看图读出目标所在的百分比区间，再按该区间裁图、
按该区间配 marks，一次就能套准。

坐标用哪种：
    网格只有 10% 一格，精度不够做红笔圈（差 2% 圈就偏出字外）。
    **精确定位请用 --px 传原图像素**：先 --px 粗裁一块放大发给视觉模型，
    让它在局部图上直接报像素，再把局部偏移加回来。像素比百分比好读、好核对。

用法：
    # 1) 出网格预览（只做粗定位，不产出证据图）
    python crop_evidence.py --src 照片.jpg --grid

    # 2) 按原图像素裁证据图（推荐）
    python crop_evidence.py --src 照片.jpg --px 540,680,700,760 --out 证据/xxx.png --scale 2

    # 3) 按百分比裁证据图（0-100，老用法）
    python crop_evidence.py --src 照片.jpg --box 8,50,100,78 --out 证据/xxx.png --scale 2

    # 4) 整页直接转成可标注尺寸
    python crop_evidence.py --src 照片.jpg --out 证据/整页.png

参数：
    --src     原图路径
    --px      x1,y1,x2,y2 原图像素（推荐）
    --box     x1,y1,x2,y2 百分比（0-100），缺省 = 整图
    --out     输出路径，缺省 = <src>_crop.png
    --scale   放大倍数，缺省 2（保证手写字高 ≥60px）
    --width   输出目标宽度（优先于 --scale）
    --grid    叠加百分比网格（每 10% 一条线），输出 <src>_grid.jpg
"""
import argparse
import json
import os
import sys

try:
    from PIL import Image, ImageDraw, ImageFont
    _PIL_OK = True
except ImportError:          # 云端沙箱等环境可能没有 Pillow
    Image = ImageDraw = ImageFont = None
    _PIL_OK = False

_FONTS = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "/System/Library/Fonts/PingFang.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def _font(px):
    for p in _FONTS:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, px)
            except Exception:
                continue
    return ImageFont.load_default()


def draw_grid(im):
    g = im.copy()
    d = ImageDraw.Draw(g)
    W, H = g.size
    f = _font(max(18, W // 55))
    for i in range(1, 10):
        x, y = int(W * i / 10), int(H * i / 10)
        d.line([(x, 0), (x, H)], fill=(0, 160, 255), width=max(2, W // 500))
        d.line([(0, y), (W, y)], fill=(0, 160, 255), width=max(2, W // 500))
        d.text((x + 4, 4), str(i * 10), fill=(0, 90, 200), font=f)
        d.text((4, y + 2), str(i * 10), fill=(0, 90, 200), font=f)
    return g


def _record_scale(out, crop_w, src_w):
    """把「裁剪宽 / 原图全宽」落盘到同目录 scale.json。
    日报/汇总渲染时用它换算显示宽度，保证小截图不被拉伸放大（字体失真的根因）。"""
    side = os.path.join(os.path.dirname(os.path.abspath(out)), "scale.json")
    data = {}
    if os.path.exists(side):
        try:
            data = json.load(open(side, encoding="utf-8"))
        except Exception:
            data = {}
    data[os.path.basename(out)] = {"crop_w": int(crop_w), "src_w": int(src_w)}
    with open(side, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def main():
    if not _PIL_OK:
        print("此脚本需要 Pillow：pip install pillow")
        return 2
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--box", default=None, help="x1,y1,x2,y2 百分比（0-100）")
    ap.add_argument("--px", default=None, help="x1,y1,x2,y2 原图像素（推荐：视觉模型报像素最准）")
    ap.add_argument("--out", default=None)
    ap.add_argument("--scale", type=float, default=2.0)
    ap.add_argument("--width", type=int, default=0)
    ap.add_argument("--grid", action="store_true")
    a = ap.parse_args()

    im = Image.open(a.src).convert("RGB")
    W, H = im.size
    crop_w_px = W          # 记录裁剪在原图中的像素宽，供 scale.json 使用

    if a.grid:
        g = draw_grid(im)
        if g.width > 1400:
            g = g.resize((1400, round(g.height * 1400 / g.width)), Image.LANCZOS)
        out = a.out or (os.path.splitext(a.src)[0] + "_grid.jpg")
        g.save(out, quality=88)
        print("grid:", out, g.size)
        print("原图尺寸:", W, H)
        return

    if a.px:
        vals = [int(round(float(v))) for v in a.px.split(",")]
        if len(vals) != 4:
            print("--px 需要 4 个值：x1,y1,x2,y2")
            return 2
        x1, y1, x2, y2 = vals
        if not (0 <= x1 < x2 <= W and 0 <= y1 < y2 <= H):
            print("--px 超出图片范围（原图 %dx%d）：%s" % (W, H, vals))
            print("提示：坐标顺序是 x1,y1,x2,y2，左上到右下；不要把宽高当成 x2,y2")
            return 2
        im = im.crop((x1, y1, x2, y2))
        crop_w_px = x2 - x1
        print("crop(px):", im.size)
    elif a.box:
        x1, y1, x2, y2 = [float(v) for v in a.box.split(",")]
        if max(x1, y1, x2, y2) > 100:
            print("⚠ --box 是百分比（0-100），你传的值超过 100，像是像素坐标。")
            print("  → 改用 --px %s" % a.box)
            return 2
        box = (int(W * x1 / 100), int(H * y1 / 100), int(W * x2 / 100), int(H * y2 / 100))
        im = im.crop(box)
        crop_w_px = box[2] - box[0]
        print("crop:", im.size)

    if a.width:
        im = im.resize((a.width, round(im.height * a.width / im.width)), Image.LANCZOS)
    elif a.scale and a.scale != 1:
        im = im.resize((round(im.width * a.scale), round(im.height * a.scale)), Image.LANCZOS)

    out = a.out or (os.path.splitext(a.src)[0] + "_crop.png")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    im.save(out)
    _record_scale(out, crop_w_px, W)
    print("saved:", out, im.size)
    if im.width < 1200:
        print("⚠ 宽度 %dpx < 1200px：小字可能被压糊，加 --scale 或 --width" % im.width)


if __name__ == "__main__":
    sys.exit(main())
