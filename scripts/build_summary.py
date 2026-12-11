#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
学期汇总（错题总览 / 掌握图谱）
================================
把错题档案按时间范围汇成一页可打印的 HTML：每题配原题截图，按知识点分组，
顶部给统计与错因分布。和 build_review.py 的分工：

  build_review.py   → 考前练手：只出题，答案另页，不带截图
  build_summary.py  → 期末回看：带截图、带统计、给家长看（不是给孩子做的卷子）

为什么要有这个脚本：以前学期汇总是模型临场手写 HTML，结果每题没有截图、
版式每次都不一样。汇总必须有固定脚本，截图必须有固定规则。

用法：
    # 整学期
    python scripts/build_summary.py --root . --term 2026-2027_四年级上

    # 只要某段时间（含首尾）——"把这一个月的错题拉出来"
    python scripts/build_summary.py --root . --since 2026-10-01 --until 2026-10-31
    python scripts/build_summary.py --root . --days 30

    # 单科 / 含已掌握 / 不要截图（文件更小）
    python scripts/build_summary.py --root . --subject 数学 --include-closed
    python scripts/build_summary.py --root . --no-image

截图规则：
- 每题必须有图。档案里的 evidenceImage 指向干净原题图；同名 _marked.png 存在时
  自动优先用标注版（错处有红圈/红线，家长一眼看到问题）
- 图统一压到宽 760px、JPEG 78%，单张约 40–90KB，20 道题的汇总约 1.5MB
- 找不到图时不留白框，印一行"（本题缺证据图）"，并在终端告警——缺图要能看见

输出为单文件 HTML，图片 base64 内嵌，A4 打印与手机阅读均正常。
"""
import argparse
import base64
import glob
import io
import json
import os
import re
import sys
from datetime import date as _date, datetime, timedelta

CSS = """
* { box-sizing: border-box; }
:root {
  --ink:#1F1F1D; --muted:#6B6A64; --faint:#94918A;
  --line:#DCD9D1; --wash:#F6F5F1; --accent:#1D4E6F;
  --red:#A93A2C; --amber:#8A5A16; --green:#2D6A4F;
}
html { -webkit-font-smoothing: antialiased; }
body {
  margin:0; background:#ECEAE5; color:var(--ink);
  font-family:"PingFang SC","HarmonyOS Sans SC","Microsoft YaHei",system-ui,sans-serif;
  font-size:10.5pt; line-height:1.75;
}
.page {
  width:210mm; min-height:297mm; padding:14mm 15mm 10mm; margin:0 auto 6mm;
  background:#fff; box-shadow:0 1px 5px rgba(0,0,0,.1);
}
.screen-only { font-size:8pt; color:var(--faint); text-align:center; margin:0 0 4mm; }

/* ── 页头 ── */
.rh { border-bottom:1.5px solid var(--ink); padding-bottom:3mm; margin-bottom:5mm; }
.rh .k { font-size:7pt; letter-spacing:.22em; color:var(--faint); margin-bottom:1mm; }
.rh h1 { font-size:17pt; font-weight:600; margin:0 0 1.5mm; letter-spacing:-.01em; }
.rh .sub { font-size:8.6pt; color:var(--muted); }
.rh .sub b { font-weight:600; color:var(--ink); }

/* ── 概览数字 ── */
.stats { display:grid; grid-template-columns:repeat(4,1fr); gap:3mm; margin:0 0 6mm; }
.stat { border:.8px solid var(--line); border-top:2px solid var(--accent);
        background:var(--wash); padding:2.6mm 3mm 2.8mm; }
.stat .n { font-size:19pt; font-weight:600; line-height:1.1; letter-spacing:-.02em; }
.stat .n small { font-size:8.5pt; font-weight:400; color:var(--muted); margin-left:.6mm; }
.stat .l { font-size:7.6pt; color:var(--muted); margin-top:.6mm; letter-spacing:.02em; }

/* ── 小标题 ── */
.sec { font-size:10pt; font-weight:600; margin:6mm 0 2.5mm; padding-bottom:1.4mm;
       border-bottom:1px solid var(--line); }
.sec .tip { font-weight:400; font-size:7.8pt; color:var(--faint); margin-left:2.5mm; }

/* ── 错因分布条 ── */
.bars { margin:0 0 3mm; }
.bar { display:grid; grid-template-columns:34mm 1fr 14mm; align-items:center;
       gap:2.5mm; margin-bottom:1.8mm; font-size:8.6pt; }
.bar .name { color:var(--muted); }
.bar .track { background:var(--wash); height:3.4mm; position:relative; }
.bar .fill { background:var(--accent); height:100%; opacity:.82; }
.bar .cnt { text-align:right; color:var(--muted); font-variant-numeric:tabular-nums; }

/* ── 知识点分组 ── */
.kp { margin:0 0 4mm; }
.kp-h { display:flex; justify-content:space-between; align-items:baseline;
        border-left:3px solid var(--accent); padding:0 0 0 2.5mm; margin:4mm 0 2mm; }
.kp-h .t { font-size:10pt; font-weight:600; }
.kp-h .c { font-size:7.8pt; color:var(--faint); }

/* ── 错题卡：左图右信息 ── */
.card { display:grid; grid-template-columns:62mm 1fr; gap:4mm;
        border:.8px solid var(--line); border-radius:1.5mm; padding:3mm;
        margin-bottom:3.2mm; break-inside:avoid; page-break-inside:avoid; }
.card.noimg { grid-template-columns:1fr; }
.shot { position:relative; background:var(--wash); }
/* 等比显示：宽度由内联 style（裁剪占原照比例）决定，缩略图下限 40%；
   无 scale 数据的旧图走 auto——只缩小不放大 */
.shot img { display:block; width:auto; max-width:100%; height:auto; max-height:78mm;
            object-fit:contain; margin:0 auto; }
.shot .miss { font-size:7.5pt; color:var(--faint); padding:8mm 2mm; text-align:center;
              border:.8px dashed var(--line); }
.shot .cap { font-size:6.8pt; color:var(--faint); margin-top:1mm; letter-spacing:.02em; }

.info { min-width:0; }
.info .top { display:flex; gap:2mm; align-items:baseline; flex-wrap:wrap; margin-bottom:1mm; }
.info .no { font-size:7.6pt; color:var(--faint); font-variant-numeric:tabular-nums; }
.pill { font-size:6.9pt; padding:.25mm 1.4mm; border-radius:.8mm; letter-spacing:.03em;
        border:.7px solid var(--line); color:var(--muted); background:#fff; }
.pill.open { color:var(--red); border-color:#E3C4BE; background:#FDF4F2; }
.pill.closed { color:var(--green); border-color:#BFD8CB; background:#F2F8F5; }
.pill.reviewing { color:var(--amber); border-color:#E8D3A8; background:#FDFAF3; }
.info .q { font-size:9.4pt; line-height:1.7; margin:0 0 1.2mm; }
.info .q .loc { color:var(--faint); font-size:8pt; margin-left:1.5mm; }
.info .row { font-size:8.4pt; color:var(--muted); line-height:1.65; }
.info .row b { color:var(--ink); font-weight:600; }
.info .row .bad { color:var(--red); font-weight:600; }
.info .row .good { color:var(--green); font-weight:600; }
.info .why { font-size:8.2pt; color:var(--muted); margin-top:1mm;
             border-left:2px solid var(--line); padding-left:2.2mm; }
.info .why b { color:var(--ink); font-weight:600; }
.info .iv { font-size:7.8pt; color:var(--faint); margin-top:1mm; }

/* ── 复发模式 ── */
.pat { border:.8px solid var(--line); border-left:3px solid var(--red);
       padding:2.4mm 3mm; margin-bottom:2.4mm; break-inside:avoid; }
.pat .h { font-size:9pt; font-weight:600; }
.pat .h .n { color:var(--red); }
.pat .d { font-size:8pt; color:var(--muted); margin-top:.6mm; }

.empty { border:.8px dashed var(--line); padding:8mm; text-align:center;
         color:var(--faint); font-size:9pt; }

.foot { margin-top:6mm; font-size:6.8pt; color:var(--faint);
        border-top:.6px solid var(--line); padding-top:2mm;
        display:flex; justify-content:space-between; }

@media print {
  @page { size:A4; margin:14mm 12mm; }
  html, body { background:#fff; margin:0; padding:0; }
  .page { width:auto; min-height:0; padding:0; margin:0; box-shadow:none; }
  .screen-only { display:none; }
  .card, .pat, .stat, .kp-h { break-inside:avoid; page-break-inside:avoid; }
  .sec { break-after:avoid; page-break-after:avoid; }
  .shot img { max-height:70mm; }
  p, li { orphans:2; widows:2; }
}
@media screen and (max-width:900px) {
  body { background:#fff; font-size:15px; line-height:1.8; }
  .page { width:auto; min-height:0; margin:0; padding:16px 14px 22px; box-shadow:none; }
  .rh h1 { font-size:20px; }
  .stats { grid-template-columns:repeat(2,1fr); }
  .card { grid-template-columns:1fr; }
  .shot img { max-height:none; }
  .bar { grid-template-columns:26mm 1fr 10mm; font-size:13px; }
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
<div class="screen-only">A4 打印用 Ctrl/Cmd + P（勾选"背景图形"）· 手机上直接竖屏看</div>
<div class="page">
  <div class="rh">
    <div class="k">学期汇总 · 错题总览</div>
    <h1>__TITLE__</h1>
    <div class="sub">__SUBTITLE__</div>
  </div>
__STATS__
__BARS__
__BODY__
__PATTERNS__
  <div class="foot"><span>__FOOT_L__</span><span>__FOOT_R__</span></div>
</div>
</body>
</html>
"""

STATUS_CN = {"open": "待巩固", "reviewing": "复测中", "closed": "已掌握"}


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def load_archives(root):
    files = sorted(glob.glob(os.path.join(root, "错题档案", "错题档案-*.json")))
    if not files:
        files = sorted(glob.glob(os.path.join(root, "错题档案-*.json")))
    out = []
    for f in files:
        try:
            out.append((f, json.load(open(f, encoding="utf-8"))))
        except Exception as e:
            print("  ! 档案读不了，跳过 %s (%s)" % (os.path.basename(f), e))
    return out


def load_index(root):
    """归档索引.json：补教材版本、学期起止、复发模式。没有也能跑。"""
    for p in (os.path.join(root, "错题档案", "归档索引.json"),
              os.path.join(root, "归档索引.json")):
        if os.path.exists(p):
            try:
                return json.load(open(p, encoding="utf-8"))
            except Exception:
                return {}
    return {}


# ── 截图嵌入 ────────────────────────────────────────────────
def scale_pct(img_path, root, min_pct=40.0):
    """缩略图等比显示宽度：crop_w / src_w（来自裁图脚本落盘的 scale.json）。
    让小截图不被拉伸放大、所有卡片的缩放倍率一致。找不到数据返回 None。"""
    try:
        rel = os.path.relpath(img_path, root).replace("\\", "/")
    except Exception:
        return None
    side = os.path.join(os.path.dirname(img_path), "scale.json")
    if not os.path.exists(side):
        return None
    try:
        m = json.load(open(side, encoding="utf-8"))
    except Exception:
        return None
    base = os.path.basename(img_path)
    rec = m.get(base)
    if rec is None and base.endswith("_marked.png"):
        rec = m.get(base[:-len("_marked.png")] + ".png")
    if not rec or not rec.get("src_w"):
        return None
    pct = float(rec["crop_w"]) / float(rec["src_w"]) * 100.0
    return "%.1f%%" % max(min_pct, min(100.0, pct))


def resolve_evidence(root, rel):
    """返回 (实际用的文件, 是否标注版)。优先 _marked.png。"""
    if not rel:
        return None, False
    p = os.path.join(root, rel.replace("\\", "/"))
    if not os.path.exists(p):
        cand = [x for x in glob.glob(os.path.join(root, "**", os.path.basename(p)), recursive=True)]
        if not cand:
            return None, False
        p = cand[0]
    base, ext = os.path.splitext(p)
    marked = base + "_marked" + ext
    if os.path.exists(marked):
        return marked, True
    return p, False


def data_uri(path, max_w=760, quality=78):
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        if im.width > max_w:
            im = im.resize((max_w, max(1, round(im.height * max_w / im.width))), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(), len(buf.getvalue())
    except Exception:
        with open(path, "rb") as f:
            raw = f.read()
        return "data:image/png;base64," + base64.b64encode(raw).decode(), len(raw)


# ── 取数 ────────────────────────────────────────────────────
def collect(root, term=None, subject=None, since=None, until=None,
            include_closed=False, chapter=None, kp=None):
    archives = load_archives(root)
    if not archives:
        print("没找到 错题档案-*.json。先批改一次作业再来汇总。")
        sys.exit(2)

    rows, dropped_by_date = [], 0
    for path, data in archives:
        subj = os.path.basename(path).replace("错题档案-", "").replace(".json", "")
        if subject and subject not in subj:
            continue
        for t in data.get("terms", []):
            if term and t.get("termId") != term:
                continue
            for e in t.get("errors", []):
                d = str(e.get("date") or "")
                if since and d and d < since:
                    dropped_by_date += 1
                    continue
                if until and d and d > until:
                    dropped_by_date += 1
                    continue
                if not include_closed and e.get("status") == "closed":
                    continue
                if chapter and chapter not in (e.get("chapter") or ""):
                    continue
                if kp and kp not in (e.get("knowledgePoint") or ""):
                    continue
                rows.append({"subject": subj, "term": t, "e": e})
    return rows, dropped_by_date


def group_by_kp(rows):
    groups, order = {}, []
    for r in rows:
        e = r["e"]
        key = e.get("knowledgePoint") or e.get("knowledgeTheme") or "未归类知识点"
        k = (r["subject"], key)
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append(r)
    return [(k, groups[k]) for k in order]


def error_type_dist(rows):
    cnt = {}
    for r in rows:
        t = r["e"].get("errorType") or "未标注"
        cnt[t] = cnt.get(t, 0) + 1
    return sorted(cnt.items(), key=lambda x: (-x[1], x[0]))


# ── 渲染 ────────────────────────────────────────────────────
def render_card(n, r, root, with_image=True, img_max=760, img_min=40.0):
    e = r["e"]
    status = e.get("status") or "open"
    pills = ['<span class="pill %s">%s</span>' % (status, STATUS_CN.get(status, status))]
    if e.get("errorType"):
        pills.append('<span class="pill">%s</span>' % esc(e["errorType"]))
    if e.get("source"):
        pills.append('<span class="pill">%s</span>' % esc(e["source"]))

    q = esc(e.get("question") or "（档案里没记题干，请补填 question 字段）")
    loc = ('<span class="loc">%s</span>' % esc(e["location"])) if e.get("location") else ""

    shot_html = ""
    used_marked = False
    if with_image:
        p, used_marked = resolve_evidence(root, e.get("evidenceImage"))
        if p:
            uri, _ = data_uri(p, max_w=img_max)
            pct = scale_pct(p, root, img_min)
            style = ' style="width:%s"' % pct if pct else ""
            cap = "原题 · 已标注" if used_marked else "原题"
            shot_html = ('<div class="shot"><img src="%s" alt="原题截图"%s>'
                         '<div class="cap">%s</div></div>' % (uri, style, cap))
        else:
            shot_html = ('<div class="shot"><div class="miss">本题缺证据图<br>'
                         '（档案 evidenceImage 没指到文件）</div></div>')
            print("  ! %s 缺证据图：%s" % (e.get("id", "?"), e.get("evidenceImage") or "字段为空"))
    else:
        shot_html = ""

    why = e.get("rootCause") or ""
    ivs = e.get("interventions") or []
    iv_txt = ""
    if ivs:
        last = ivs[-1]
        iv_txt = ('<div class="iv">干预：%s%s</div>' % (
            esc(last.get("what", "")),
            (" · %s" % esc(last.get("result"))) if last.get("result") else ""))

    return (
        '<div class="card%s">\n'
        '  %s\n'
        '  <div class="info">\n'
        '    <div class="top"><span class="no">#%02d · %s</span>%s</div>\n'
        '    <div class="q">%s%s</div>\n'
        '    <div class="row">孩子答：<span class="bad">%s</span>　'
        '应为：<span class="good">%s</span></div>\n'
        '%s%s\n'
        '  </div>\n'
        '</div>' % (
            "" if shot_html else " noimg",
            shot_html,
            n, esc(e.get("date") or ""), "".join(pills),
            q, loc,
            esc(e.get("herAnswer") or "—"), esc(e.get("correctAnswer") or "—"),
            ('    <div class="why"><b>错因：</b>%s</div>\n' % esc(why)) if why else "",
            iv_txt,
        )
    )


def render_stats(rows):
    total = len(rows)
    closed = sum(1 for r in rows if r["e"].get("status") == "closed")
    open_ = sum(1 for r in rows if (r["e"].get("status") or "open") == "open")
    kps = {(r["subject"], r["e"].get("knowledgePoint") or r["e"].get("knowledgeTheme")) for r in rows}
    cells = [
        (str(total), "", "错题总数"),
        (str(open_), "", "待巩固"),
        (str(closed), "", "已掌握"),
        (str(len(kps)), "个", "涉及知识点"),
    ]
    html = ['<div class="stats">']
    for n, unit, label in cells:
        html.append('  <div class="stat"><div class="n">%s<small>%s</small></div>'
                    '<div class="l">%s</div></div>' % (n, unit, label))
    html.append('</div>')
    return "\n".join(html)


def render_bars(rows):
    dist = error_type_dist(rows)
    if not dist:
        return ""
    top = max(c for _, c in dist)
    lines = ['  <div class="sec">错因分布<span class="tip">按 errorType 统计，看占比不看绝对数</span></div>',
             '  <div class="bars">']
    for name, c in dist[:8]:
        pct = max(3, round(c / top * 100))
        lines.append('    <div class="bar"><span class="name">%s</span>'
                     '<span class="track"><span class="fill" style="width:%d%%;display:block"></span></span>'
                     '<span class="cnt">%d</span></div>' % (esc(name), pct, c))
    lines.append('  </div>')
    return "\n".join(lines)


def render_patterns(index, term_id):
    pats = []
    for t in index.get("terms", []):
        if term_id and t.get("termId") != term_id:
            continue
        for subj, s in (t.get("subjects") or {}).items():
            for p in s.get("recurringPatterns") or []:
                pats.append((subj, p))
    if not pats:
        return ""
    lines = ['  <div class="sec">复发模式<span class="tip">N≥2 才算复发；只写有日期的证据</span></div>']
    for subj, p in pats:
        n = p.get("count") or 0
        refs = "、".join(p.get("refs") or [])
        lines.append('  <div class="pat"><div class="h">%s · <span class="n">第 %d 次</span> %s</div>'
                     '<div class="d">%s</div></div>' % (
                         esc(subj), n, esc(p.get("pattern", "")),
                         ("证据：" + esc(refs)) if refs else ""))
    return "\n".join(lines)


def render(data):
    rows = data["rows"]
    root = data["root"]
    stats_html = render_stats(rows)

    body = []
    if not rows:
        body.append('  <div class="empty">这个时间范围内没有错题。</div>')
    for (subj, kp), items in group_by_kp(rows):
        body.append('  <div class="kp"><div class="kp-h"><span class="t">%s · %s</span>'
                    '<span class="c">%d 道</span></div>' % (esc(subj), esc(kp), len(items)))
        for i, r in enumerate(items, 1):
            body.append(render_card(i, r, root, data["with_image"], data["img_max"], data["img_min"]))
        body.append('  </div>')

    out = PAGE
    repl = [
        ("__CSS__", CSS),
        ("__TITLE__", esc(data["title"])),
        ("__SUBTITLE__", data["subtitle"]),
        ("__STATS__", stats_html),
        ("__BARS__", render_bars(rows)),
        ("__BODY__", "\n".join(body)),
        ("__PATTERNS__", render_patterns(data["index"], data["term"])),
        ("__FOOT_L__", esc("学期汇总 · 每题都带原题截图，回看时不会认不出是哪道")),
        ("__FOOT_R__", esc(data["range_label"])),
    ]
    for k, v in repl:
        out = out.replace(k, v)
    return out


def filename_of(title, d):
    base = title.replace(" · ", "-").replace(" / ", "-").replace(" ", "")
    base = re.sub(r'[\\/:*?"<>|]', "", base)
    return "%s-%s.html" % (base, d.replace("-", ""))


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--root", default=None, help="工作目录（含 错题档案/）")
    ap.add_argument("--term", default=None, help="学期 termId，如 2026-2027_四年级上")
    ap.add_argument("--subject", default=None, help="学科，如 数学；不填=全科")
    ap.add_argument("--since", default=None, help="起始日期（含），YYYY-MM-DD")
    ap.add_argument("--until", default=None, help="截止日期（含），YYYY-MM-DD")
    ap.add_argument("--days", type=int, default=None, help="最近 N 天（与 since/until 二选一）")
    ap.add_argument("--chapter", default=None, help="章节关键词")
    ap.add_argument("--kp", default=None, help="知识点关键词")
    ap.add_argument("--include-closed", action="store_true", help="连已掌握的也列出来")
    ap.add_argument("--no-image", action="store_true", help="不嵌截图（文件小，但只能看文字）")
    ap.add_argument("--img-max", type=int, default=760, help="截图最大宽度像素，默认 760")
    ap.add_argument("--img-min-pct", type=float, default=40.0,
                    help="缩略图最小显示宽度（%%容器宽），默认 40，防止小裁剪图过小")
    ap.add_argument("--out-dir", default=None)
    a = ap.parse_args()

    root = os.path.abspath(a.root or os.getcwd())

    since, until = a.since, a.until
    if a.days:
        until = _date.today().isoformat()
        since = (_date.today() - timedelta(days=a.days - 1)).isoformat()
    if since and not re.match(r"^\d{4}-\d{2}-\d{2}$", since):
        print("--since 要写成 2026-10-01"); sys.exit(1)
    if until and not re.match(r"^\d{4}-\d{2}-\d{2}$", until):
        print("--until 要写成 2026-10-31"); sys.exit(1)

    rows, dropped = collect(root, a.term, a.subject, since, until,
                            a.include_closed, a.chapter, a.kp)
    index = load_index(root)

    if not rows:
        print("这段时间没有符合条件的错题。放宽 --since/--until，或去掉 --subject。")
        sys.exit(0)

    term_cn = a.term.split("_")[-1] if (a.term and "_" in a.term) else ""
    subjects = sorted({r["subject"] for r in rows})
    mid = a.subject or ("全科" if len(subjects) > 1 else subjects[0])
    parts = [x for x in (term_cn, mid, "学期汇总") if x]
    title = " · ".join(parts)

    if since or until:
        range_label = "%s ~ %s" % (since or "最早", until or "至今")
    else:
        range_label = "全学期"

    textbook = ""
    for t in index.get("terms", []):
        if not a.term or t.get("termId") == a.term:
            textbook = t.get("textbook") or ""
            break

    open_n = sum(1 for r in rows if (r["e"].get("status") or "open") != "closed")
    subtitle = "<b>%s</b> · 共 %d 道（待巩固 %d）· 涉及 %d 个知识点%s" % (
        esc(range_label), len(rows), open_n,
        len({(r["subject"], r["e"].get("knowledgePoint")) for r in rows}),
        ("　·　" + esc(textbook)) if textbook else "")

    data = {
        "root": root, "title": title, "subtitle": subtitle,
        "rows": rows, "index": index, "term": a.term,
        "range_label": range_label,
        "with_image": not a.no_image, "img_max": a.img_max, "img_min": a.img_min_pct,
    }
    html = render(data)

    out_dir = os.path.abspath(a.out_dir or root)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, filename_of(title, _date.today().isoformat()))
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)

    size_kb = os.path.getsize(path) // 1024
    print("学期汇总已生成: %s（%d 道错题，%d KB）" % (path, len(rows), size_kb))
    if dropped:
        print("  另有 %d 道因日期不在范围内被排除" % dropped)
    if size_kb > 6000:
        print("  提示：文件偏大（%d MB）。可加 --img-max 560 或 --no-image 压小。" % (size_kb // 1024))


if __name__ == "__main__":
    main()
