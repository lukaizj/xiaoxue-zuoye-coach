#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
作业照片预检（Check Image）
============================
判读之前先跑一遍。坏图、糊图、太小的图直接在这里拦住，
给出家长能看懂的一句话建议 —— 而不是让后面的脚本抛异常。

用法:
    python scripts/check_image.py 照片1.jpg [照片2.png ...]
    python scripts/check_image.py 照片.jpg --fix          # 顺便把 EXIF 方向转正
    python scripts/check_image.py 照片.jpg --json         # 机器可读结果
    python scripts/check_image.py 照片.jpg --min-side 800 # 自定义清晰度门槛

退出码:
    0 = 全部可用（可能有提醒）
    1 = 至少一张不可用，需要重拍/重传，不要往下判读

判据（都在这里写死，避免每次凭感觉）:
    尺寸    长边 < 700px             → 不可用（放大后字迹糊成一片）
    尺寸    长边 < 1200px            → 提醒（小字可能读不准，建议重拍近一点）
    清晰    Laplacian 方差 < 25      → 不可用（失焦/手抖，笔画结构已丢失）
    清晰    Laplacian 方差 < 100     → 提醒
    空白    方差 < 3                → 不可用（这张图里没看到字迹）
    亮度    平均亮度 < 45 或 > 228  → 提醒（过暗/过曝，会吞掉铅笔浅痕）
    比例    长宽比 > 4             → 提醒（多半是长截图，不是整页作业）
    完整    打不开 / 0 字节 / 只剩半张（JPEG 截断）→ 不可用
    方向    EXIF Orientation ≠ 1    → 提醒（可用 --fix 转正）
"""
import argparse
import json
import os
import struct
import sys

OK = "[OK]  "
WARN = "[WARN]"
FAIL = "[FAIL]"

MIN_SIDE_HARD = 700      # 长边低于此值：不可用
MIN_SIDE_SOFT = 1200     # 长边低于此值：提醒
BLUR_HARD = 25.0         # Laplacian 方差低于此值：不可用
BLUR_SOFT = 100.0        # 低于此值：提醒
BLANK = 3.0              # 方差低于此值：几乎没有字迹
DARK = 45.0
BRIGHT = 228.0
ASPECT_MAX = 4.0

MAGIC = [
    (b"\xff\xd8\xff", "JPEG"),
    (b"\x89PNG\r\n\x1a\n", "PNG"),
    (b"RIFF", "WEBP"),          # 需再看 8-12 字节
    (b"GIF8", "GIF"),
    (b"BM", "BMP"),
    (b"II*\x00", "TIFF"),
    (b"MM\x00*", "TIFF"),
]


def sniff(path):
    """不依赖 Pillow 先看一眼文件头，能识别出'这根本不是图片'和'文件被截断'。"""
    try:
        with open(path, "rb") as f:
            head = f.read(16)
    except OSError as e:
        return None, "读不到文件：%s" % e
    if len(head) < 12:
        return None, "文件只有 %d 字节，传输不完整" % os.path.getsize(path)
    for sig, name in MAGIC:
        if head.startswith(sig):
            if name == "WEBP" and head[8:12] != b"WEBP":
                return None, "扩展名像 WebP，但文件内容不是"
            return name, None
    # HEIC/HEIF：iPhone 默认格式
    if b"ftyp" in head[:12]:
        return "HEIF", None
    return None, "文件内容不是常见图片格式（可能被改过扩展名，或上传时被截断）"


def header_size(path, kind):
    """无 Pillow 时的兜底：从文件头直接读尺寸（JPEG/PNG）。"""
    try:
        with open(path, "rb") as f:
            data = f.read(200000)
        if kind == "PNG" and len(data) > 24:
            w, h = struct.unpack(">II", data[16:24])
            return w, h
        if kind == "JPEG":
            i = 2
            while i < len(data) - 9:
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return w, h
                if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                seg = struct.unpack(">H", data[i + 2:i + 4])[0]
                i += 2 + seg
    except Exception:
        pass
    return None, None


def blur_score(im):
    """Laplacian 方差：把图缩到 700px 宽后求二阶差分方差，再裁掉边框。
    有字的清晰图 > 1000，重度失焦 < 20，空白页 ≈ 0。
    标定方法见文件头；只依赖 Pillow，不需要 numpy。"""
    from PIL import ImageFilter, ImageStat
    g = im.convert("L")
    if g.width > 700:
        g = g.resize((700, max(1, round(g.height * 700 / g.width))))
    k = ImageFilter.Kernel((3, 3), [-1, -1, -1, -1, 8, -1, -1, -1, -1], scale=1, offset=0)
    f = g.filter(k)
    # 边缘一圈没有被卷积，会被当成高频噪声，必须裁掉
    f = f.crop((3, 3, max(4, f.width - 3), max(4, f.height - 3)))
    return float(ImageStat.Stat(f).var[0])


def check_one(path, args):
    r = {"path": path, "name": os.path.basename(path), "verdict": "ok", "issues": [], "facts": {}}
    blockers, warns, tips = [], [], []

    if not os.path.exists(path):
        r["verdict"] = "fail"
        r["issues"].append({"level": "fail", "code": "missing", "msg": "找不到这个文件，检查路径或重新上传"})
        return r
    size = os.path.getsize(path)
    r["facts"]["bytes"] = size
    if size == 0:
        r["verdict"] = "fail"
        r["issues"].append({"level": "fail", "code": "empty", "msg": "文件是空的（0 字节），上传中断了，请重发一次"})
        return r
    if size < 8 * 1024:
        warns.append("文件只有 %.0f KB，不像是作业照片，确认没传错文件" % (size / 1024.0))

    kind, err = sniff(path)
    if err:
        r["verdict"] = "fail"
        r["issues"].append({"level": "fail", "code": "not_image", "msg": err})
        return r
    r["facts"]["format"] = kind

    try:
        from PIL import Image
    except ImportError:
        w, h = header_size(path, kind)
        if w and h:
            r["facts"]["width"], r["facts"]["height"] = w, h
            if max(w, h) < args.min_side:
                warns.append("尺寸 %d×%d 偏小，缺少 Pillow 无法进一步判断清晰度，建议直接重拍" % (w, h))
        warns.append("未安装 Pillow：只做了文件头检查，没做模糊/亮度检测（pip install pillow 可开启）")
        r["verdict"] = "warn" if warns else "ok"
        r["issues"] += [{"level": "warn", "code": "no_pillow", "msg": w_} for w_ in warns]
        return r

    try:
        im = Image.open(path)
        im.load()
    except Exception as e:
        r["verdict"] = "fail"
        r["issues"].append({
            "level": "fail", "code": "corrupt",
            "msg": "图片打不开（%s）。多半是上传中断或文件损坏，请把原图重新发一次" % str(e)[:60],
        })
        return r

    w, h = im.size
    r["facts"]["width"], r["facts"]["height"] = w, h
    r["facts"]["mode"] = im.mode

    if max(w, h) < MIN_SIDE_HARD:
        blockers.append("分辨率只有 %d×%d，放大后字迹是糊的，判读必错。请拿近一点重拍，或发原图不要用微信压缩过的" % (w, h))
    elif max(w, h) < args.min_side:
        warns.append("分辨率 %d×%d 偏低，小字（如 7/1、a/o）可能读不准，重拍能省一次返工" % (w, h))

    ratio = max(w, h) / float(min(w, h))
    r["facts"]["aspect"] = round(ratio, 2)
    if ratio > ASPECT_MAX:
        warns.append("长宽比 %.1f 像长截图而不是整页作业，确认没有裁掉题目" % ratio)

    if args.blur:
        try:
            b = blur_score(im)
            r["facts"]["blur_variance"] = round(b, 2)
            if b < BLANK:
                blockers.append("这张图里几乎没有检测到字迹（可能是空白页或拍糊了），换一张或重拍")
            elif b < BLUR_HARD:
                blockers.append("画面太模糊（清晰度 %.1f），失焦或手抖。请把手机放稳、对着作业停 1 秒再拍" % b)
            elif b < BLUR_SOFT:
                warns.append("清晰度偏低（%.1f），浅铅笔字和小数点可能丢失，建议重拍" % b)
        except Exception as e:
            warns.append("清晰度检测失败（%s），按可用处理" % str(e)[:40])

    try:
        from PIL import ImageStat
        mean = ImageStat.Stat(im.convert("L")).mean[0]
        r["facts"]["brightness"] = round(mean, 1)
        if mean < DARK:
            warns.append("画面偏暗（亮度 %.0f），铅笔浅痕和橡皮擦痕会看不见，判读会漏错。开灯或调亮屏幕再拍" % mean)
        elif mean > BRIGHT:
            warns.append("画面过曝（亮度 %.0f），反光处字迹会消失，换个角度避开台灯直射" % mean)
    except Exception:
        pass

    try:
        exif = im.getexif()
        orient = exif.get(274) if exif else None
        if orient and orient != 1:
            r["facts"]["orientation"] = orient
            warns.append("照片方向被相机记反了（EXIF=%s），判读前要转正；加 --fix 我帮你转" % orient)
            if args.fix:
                from PIL import ImageOps
                fixed = ImageOps.exif_transpose(im)
                out = os.path.splitext(path)[0] + "_rotated.png"
                fixed.save(out)
                r["facts"]["fixed_to"] = out
                tips.append("已转正另存：%s" % out)
    except Exception:
        pass

    r["issues"] += [{"level": "fail", "code": "too_small_or_blurry", "msg": m} for m in blockers]
    r["issues"] += [{"level": "warn", "code": "quality", "msg": m} for m in warns]
    r["issues"] += [{"level": "info", "code": "tip", "msg": m} for m in tips]
    r["verdict"] = "fail" if blockers else ("warn" if warns else "ok")
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+")
    ap.add_argument("--min-side", type=int, default=MIN_SIDE_SOFT)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--fix", action="store_true", help="EXIF 方向不对时另存转正副本")
    ap.add_argument("--no-blur", dest="blur", action="store_false", help="跳过清晰度检测（大图省时间）")
    a = ap.parse_args()

    results = [check_one(p, a) for p in a.images]

    if a.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print("=" * 60)
        print("作业照片预检 · %d 张" % len(results))
        print("=" * 60)
        for r in results:
            icon = {"ok": OK, "warn": WARN, "fail": FAIL}[r["verdict"]]
            f = r["facts"]
            dim = "%d×%d" % (f["width"], f["height"]) if f.get("width") else "尺寸未知"
            extra = ""
            if f.get("blur_variance") is not None:
                extra += " · 清晰度 %.1f" % f["blur_variance"]
            if f.get("brightness") is not None:
                extra += " · 亮度 %.0f" % f["brightness"]
            print("\n%s %s  (%s, %.0f KB%s)" % (icon, r["name"], dim, f.get("bytes", 0) / 1024.0, extra))
            for it in r["issues"]:
                mark = {"fail": "  ✗", "warn": "  !", "info": "  ·"}[it["level"]]
                print("%s %s" % (mark, it["msg"]))

        fails = [r for r in results if r["verdict"] == "fail"]
        warns = [r for r in results if r["verdict"] == "warn"]
        print("\n" + "-" * 60)
        if fails:
            print("结论: %d 张不可用，先解决再判读 —— 不要用糊图硬判，那是误判的主要来源。" % len(fails))
        elif warns:
            print("结论: 可以判读，但有 %d 张有隐患；若判读结果出现 ⚠，优先怀疑这几张。" % len(warns))
        else:
            print("结论: 全部可用，开始判读。")

    sys.exit(1 if any(r["verdict"] == "fail" for r in results) else 0)


if __name__ == "__main__":
    main()
