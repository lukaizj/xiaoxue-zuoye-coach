# -*- coding: utf-8 -*-
"""
证据截图红笔标注工具
====================
模拟老师红笔批改：在作业截图上画红圈、红勾、下划线和红字批注。

用法：
    from annotate import annotate
    annotate(src, out, marks)

marks 每项是一个 dict：
    {"kind": "circle",  "box": (x1, y1, x2, y2), "label": "少 s → bars", "side": "below"}
    - kind:   circle 实线红圈(确认错误) | dashed 橙色虚线圈(待核对)
              check 红勾(本步正确) | underline 红下划线 | text 纯批注
    - box:    相对百分比坐标 (0-100)，基于整张图
    - label:  批注文字，可省略
    - side:   批注放圈的 above(默认)/below/below_left

坐标约定：全部用 0-100 的相对百分比，换算成像素由本函数负责，
这样换图、换分辨率都不用重调。
"""
import os

try:
    from PIL import Image, ImageDraw, ImageFont
    _PIL_OK = True
except ImportError:          # 云端沙箱等环境可能没有 Pillow
    Image = ImageDraw = ImageFont = None
    _PIL_OK = False

_RED = (214, 40, 40)
_ORANGE = (230, 126, 0)

_FONT_PATHS = [
    "C:/Windows/Fonts/msyh.ttc",     # 微软雅黑
    "C:/Windows/Fonts/simhei.ttf",   # 黑体
    "C:/Windows/Fonts/simsun.ttc",   # 宋体
]


def _font(px):
    for p in _FONT_PATHS:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, px)
            except Exception:
                continue
    return ImageFont.load_default()


def _dashed_ellipse(d, box, color, width, dash=14, gap=9):
    """虚线椭圆：用于"待核对"，和确认错误的实线圈区分开。"""
    import math
    x1, y1, x2, y2 = box
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    rx, ry = (x2 - x1) / 2, (y2 - y1) / 2
    # 椭圆周长近似
    per = math.pi * (3 * (rx + ry) - math.sqrt((3 * rx + ry) * (rx + 3 * ry)))
    n = max(8, int(per / (dash + gap)))
    for i in range(n):
        a0 = 2 * math.pi * i / n
        a1 = a0 + 2 * math.pi * dash / (dash + gap) / n * (n / max(1, n)) * (dash + gap) / dash
        a1 = a0 + 2 * math.pi * (dash / (dash + gap)) / n * n / n
        a1 = a0 + (2 * math.pi / n) * (dash / (dash + gap)) * (n / n)
        a1 = a0 + (2 * math.pi / n) * (dash / (dash + gap))
        # 归一化到整圈
        steps = 6
        for s in range(steps):
            b0 = a0 + (a1 - a0) * s / steps
            b1 = a0 + (a1 - a0) * (s + 1) / steps
            p0 = (cx + rx * math.cos(b0), cy + ry * math.sin(b0))
            p1 = (cx + rx * math.cos(b1), cy + ry * math.sin(b1))
            d.line([p0, p1], fill=color, width=width)


def annotate(src, out, marks, max_width=1100, pad=1.0):
    if not _PIL_OK:
        print("  ! 未安装 Pillow，跳过红笔标注（pip install pillow 后可用）")
        return None
    im = Image.open(src).convert("RGB")
    W, H = im.size
    scale = min(1.0, max_width / W) if max_width else 1.0
    if scale < 1.0:
        im = im.resize((int(W * scale), int(H * scale)), Image.LANCZOS)
        W, H = im.size

    d = ImageDraw.Draw(im)
    lw = max(3, int(W * 0.005))          # 线宽
    fpx = max(18, int(W * 0.020))        # 批注字号（随图宽缩放）
    font = _font(fpx)

    def P(box):
        x1, y1, x2, y2 = box
        return (W * x1 / 100, H * y1 / 100, W * x2 / 100, H * y2 / 100)

    for m in marks:
        kind = m["kind"]
        box = P(m["box"])
        color = _ORANGE if kind == "dashed" else _RED
        label = m.get("label", "")
        side = m.get("side", "above")

        if kind in ("circle", "dashed"):
            pad_x = (lw * 2 + W * 0.006) * pad
            pad_y = (lw * 2 + H * 0.012) * pad
            ebox = (box[0] - pad_x, box[1] - pad_y * 0.5, box[2] + pad_x, box[3] + pad_y * 0.5)
            if kind == "circle":
                d.ellipse(ebox, outline=color, width=lw)
            else:
                _dashed_ellipse(d, ebox, color, max(2, lw - 2))
            anchor_x = box[0]
            if label:
                tw = d.textlength(label, font=font)
                lx = min(max(2, anchor_x), W - tw - 4)
                if side == "above":
                    ly = max(1, box[1] - pad_y * 0.5 - fpx * 1.25)
                elif side == "below_left":
                    ly = min(H - fpx * 1.4, box[3] + pad_y * 0.5 + fpx * 0.15)
                    lx = max(2, box[0] - (box[2]-box[0]))
                else:  # below
                    ly = min(H - fpx * 1.4, box[3] + pad_y * 0.5 + fpx * 0.15)
                d.text((lx, ly), label, fill=color, font=font,
                       stroke_width=max(1, fpx // 12), stroke_fill=(255, 255, 255))
        elif kind == "check":
            x1, y1, x2, y2 = box
            p1 = (x1, (y1 + y2) / 2)
            p2 = ((x1 + x2) / 2 - (x2-x1)*0.05, y2)
            p3 = (x2, y1)
            d.line([p1, p2], fill=color, width=lw + 1)
            d.line([p2, p3], fill=color, width=lw + 1)
            if label:
                tw = d.textlength(label, font=font)
                lx = min(x2 + lw, W - tw - 4)
                ly = min(max(1, y1), H - fpx * 1.4)
                d.text((lx, ly), label, fill=color, font=font,
                       stroke_width=max(1, fpx // 12), stroke_fill=(255, 255, 255))
        elif kind == "underline":
            d.line([(box[0], box[3]), (box[2], box[3])], fill=color, width=lw)
            if label:
                tw = d.textlength(label, font=font)
                lx = min(max(2, box[0]), W - tw - 4)
                ly = min(H - fpx * 1.4, box[3] + fpx * 0.2)
                d.text((lx, ly), label, fill=color, font=font,
                       stroke_width=max(1, fpx // 12), stroke_fill=(255, 255, 255))
        elif kind == "text":
            x1, y1 = box[0], box[1]
            d.text((W * x1 / 100 if x1 <= 100 else x1, H * y1 / 100 if y1 <= 100 else y1),
                   label, fill=color, font=font,
                   stroke_width=max(1, fpx // 12), stroke_fill=(255, 255, 255))

    d.ellipse  # noqa  (占位保持 Draw 热路径)
    out = out or src.rsplit(".", 1)[0] + "_marked.png"
    im.save(out)
    return out


if __name__ == "__main__":
    # 自检：无参数时不做事
    print("annotate: import 后调用 annotate(src, out, marks)")
