#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
环境自检（Preflight）
=====================
一条命令说清这台机器能不能跑本技能。本地电脑、云端沙箱通用。

用法:
    python scripts/preflight.py              # 只检查
    python scripts/preflight.py --init       # 检查 + 缺档案就从模板建立
    python scripts/preflight.py --root 目录  # 指定工作目录

检查项:
    1. Python 版本（需 3.8+）
    2. Pillow 是否可用 —— 并且真实跑一次图片读/写/缩放（只 import 成功不算数）
    3. 工作目录是否可写
    4. 是否首次使用（有没有 错题档案/）
    5. 当前环境是本地还是云端沙箱（影响落库策略）

退出码: 0 全部通过 / 1 有阻塞项（缺 Pillow 仍可降级运行，只警告）
"""
import argparse
import os
import shutil
import sys

OK = "[OK]  "
WARN = "[WARN]"
FAIL = "[FAIL]"

blocking = []
warnings = []


def check_python():
    v = sys.version_info
    print("%s Python %d.%d.%d" % (OK if v >= (3, 8) else FAIL, v.major, v.minor, v.micro))
    if v < (3, 8):
        blocking.append("Python 版本过低，需要 3.8+")


def check_pillow():
    """不只看能不能 import，要真跑一次读写缩放。"""
    try:
        from PIL import Image
    except ImportError:
        print("%s Pillow 未安装 —— 红笔标注不可用，日报不压缩" % WARN)
        warnings.append("缺 Pillow：pip install pillow 可恢复红笔标注")
        return False

    ver = getattr(__import__("PIL"), "__version__", "?")
    try:
        import io as _io

        im = Image.new("RGB", (64, 64), (200, 30, 30))
        buf = _io.BytesIO()
        im.save(buf, format="JPEG", quality=86)
        buf.seek(0)
        back = Image.open(buf)
        back.load()
        resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS", 1)
        back.resize((32, 32), resample)
        assert back.size == (64, 64)
    except Exception as e:
        print("%s Pillow %s 导入成功但读写失败: %s" % (FAIL, ver, e))
        blocking.append("Pillow 不可用（读写实测失败）")
        return False

    print("%s Pillow %s（读写+缩放实测通过）" % (OK, ver))
    return True


def check_writable(root):
    test = os.path.join(root, ".preflight_write_test")
    try:
        with open(test, "w", encoding="utf-8") as f:
            f.write("ok")
        with open(test, encoding="utf-8") as f:
            assert f.read() == "ok"
        os.remove(test)
        print("%s 工作目录可写 %s" % (OK, root))
        return True
    except Exception as e:
        print("%s 工作目录不可写 %s: %s" % (FAIL, root, e))
        blocking.append("工作目录不可写，脚本无法产出文件")
        return False


def detect_env():
    """粗判本地还是云端沙箱，只用于提示落库策略。"""
    p = os.path.abspath(os.getcwd())
    if p.startswith("/workspace") or (os.path.exists("/root/.codebuddy") and os.name == "posix"):
        print("%s 环境: 云端沙箱 —— 文件是临时的，结束前必须导出到资料库" % WARN)
        warnings.append("云端沙箱：产物须导出资料库，否则会话结束即丢失")
        return "cloud"
    print("%s 环境: 本地电脑 —— 档案写在本地目录即可" % OK)
    return "local"


def do_archive(root, init):
    d = os.path.join(root, "错题档案")
    if os.path.isdir(d) and os.listdir(d):
        print("%s 已有档案 %s" % (OK, d))
        return True

    print("%s 未发现档案 —— 这是首次使用" % WARN)
    if not init:
        print("       加 --init 可从模板建立，或先问家长要年级/学期/教材版本")
        warnings.append("首次使用：需要年级、学期、教材版本三项信息")
        return False

    assets = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
    os.makedirs(d, exist_ok=True)
    pairs = [
        ("错题档案模板.json", "错题档案-数学.json"),
        ("归档索引模板.json", "归档索引.json"),
    ]
    for src_name, dst_name in pairs:
        src = os.path.join(assets, src_name)
        if os.path.isfile(src):
            shutil.copyfile(src, os.path.join(d, dst_name))
            print("       已建立 %s" % dst_name)
    print("%s 档案骨架已建立，首次批改时补填年级/学期/教材版本" % OK)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None, help="工作目录，缺省为当前目录")
    ap.add_argument("--init", action="store_true", help="缺档案时从模板建立")
    a = ap.parse_args()

    root = os.path.abspath(a.root or os.getcwd())
    print("=" * 56)
    print("作业检查技能 · 环境自检")
    print("=" * 56)

    check_python()
    has_pil = check_pillow()
    check_writable(root)
    detect_env()
    do_archive(root, a.init)

    print("-" * 56)
    if blocking:
        print("阻塞问题 %d 项:" % len(blocking))
        for b in blocking:
            print("  -", b)
        print("\n结论: 这台环境跑不起来，需要先解决上面的阻塞项。")
        sys.exit(1)

    if has_pil:
        print("结论: 全部就绪，可以跑完整流程（判读→红笔标注→日报→档案）。")
    else:
        print("结论: 可以跑，但没有红笔标注、日报不压缩 —— 建议先装 Pillow。")
    if warnings:
        print("\n注意 %d 项:" % len(warnings))
        for w in warnings:
            print("  -", w)
    sys.exit(0)


if __name__ == "__main__":
    main()
