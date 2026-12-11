#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
考前复习卷生成器（Review Sheet）
================================
把错题档案变成一张能打印的 A4 卷子：第一页是题，最后一页是答案与错因提醒。

两种用法:

1) 自动组卷（最快，只用档案里的原题）
   python scripts/build_review.py --auto --root 工作目录 \
          [--term 2026-2027_四年级上] [--subject 数学] \
          [--since 2026-10-01] [--until 2026-10-31] \
          [--chapter 第三单元] [--kp 计算器] [--limit 12] [--out-dir .]

2) 自定义组卷（推荐：AI 按 30/40/20/10 配比写 plan.json，含变式题）
   python scripts/build_review.py plan.json

plan.json:
{
  "root": "工作目录",
  "title": "四年级上 · 数学 · 第三单元复习卷",
  "subtitle": "计算器功能键 / 运算顺序 · 10 题 · 建议 20 分钟",
  "date": "2026-11-03",
  "duration": "20 分钟",
  "note": "先做第一页，不翻答案",           // 可选，印在卷头下方
  "sections": [
    {"name": "一、原题重做", "tip": "作业里错过的题，再做一遍", "items": [
      {"q": "计算器上 AC 键的作用是（  ）A…B…",
       "kind": "原题", "answer": "B", "why": "AC = All Clear，CE 才是清当前输入",
       "tag": "E-20261103-01", "blank": 1}
    ]}
  ]
}

题目区只印题干和作答横线；答案、错因、出处全部放在最后一页（自动分页），
孩子做题时看不到答案。整份是单文件 HTML，A4 打印和手机看都正常。
"""
import argparse
import glob
import json
import os
import sys
from datetime import date as _date

CSS = """
* { box-sizing: border-box; }
:root {
  --ink: #1F1F1D; --muted: #6B6A64; --faint: #94918A;
  --line: #DCD9D1; --wash: #F6F5F1;
  --accent: #1D4E6F; --red: #A93A2C; --amber: #8A5A16; --green: #2D6A4F;
}
html { -webkit-font-smoothing: antialiased; }
body {
  margin: 0; background: #ECEAE5; color: var(--ink);
  font-family: "PingFang SC", "HarmonyOS Sans SC", "Microsoft YaHei", system-ui, sans-serif;
  font-size: 11pt; line-height: 1.9;
}
.page {
  width: 210mm; min-height: 297mm; padding: 15mm 16mm 12mm;
  margin: 0 auto 6mm; background: #fff; box-shadow: 0 1px 5px rgba(0,0,0,.1);
  display: flex; flex-direction: column;
}
.rh { border-bottom: 1.5px solid var(--ink); padding-bottom: 3mm; margin-bottom: 5mm; }
.rh .k { font-size: 7.5pt; letter-spacing: .22em; color: var(--faint); margin-bottom: 1mm; }
.rh h1 { font-size: 16pt; font-weight: 600; margin: 0 0 1.5mm; letter-spacing: -.01em; }
.rh .sub { font-size: 9pt; color: var(--muted); }
.meta { display: flex; justify-content: space-between; font-size: 9.5pt; color: var(--muted); margin-bottom: 6mm; }
.meta span { border-bottom: .8px solid var(--line); padding: 0 2mm 1mm; }
.note { font-size: 8.5pt; color: var(--amber); background: #FDFAF3; border-left: 2px solid #E8D3A8;
        padding: 2.5mm 4mm; margin-bottom: 6mm; }

.sec { font-size: 10.5pt; font-weight: 600; margin: 7mm 0 2mm; padding-bottom: 1.5mm; border-bottom: 1px solid var(--line); }
.sec .tip { font-weight: 400; font-size: 8.5pt; color: var(--faint); margin-left: 3mm; letter-spacing: 0; }
.q { margin-bottom: 5mm; page-break-inside: avoid; }
.q .no { font-weight: 600; margin-right: 2mm; }
.q .kind { font-size: 7.2pt; color: var(--accent); border: .8px solid #C9DCE8; background: #F2F7FA;
           padding: .3mm 1.6mm; margin-left: 2mm; letter-spacing: .04em; vertical-align: 1px; }
.q .body { margin: 1mm 0 0; }
.rule { border-bottom: .7px solid #E7E4DD; height: 9mm; }
.rule.short { height: 9mm; }

.answers { page-break-before: always; }
.answers .ah { border-bottom: 1.5px solid var(--ink); padding-bottom: 3mm; margin-bottom: 5mm; }
.answers .ah h2 { font-size: 14pt; margin: 0; font-weight: 600; }
.answers .ah .k { font-size: 7.5pt; letter-spacing: .22em; color: var(--faint); margin-bottom: 1mm; }
.ans { border-left: 2px solid var(--line); padding: 0 0 0 4mm; margin-bottom: 4.5mm; page-break-inside: avoid; }
.ans .h { font-size: 9.5pt; font-weight: 600; }
.ans .h .badge { font-family: ui-monospace, Consolas, monospace; font-size: 7.5pt; color: var(--faint);
                 font-weight: 400; margin-left: 2mm; letter-spacing: .03em; }
.ans .a { font-size: 10pt; color: var(--green); margin: 1mm 0; }
.ans .a b { font-weight: 600; }
.ans .w { font-size: 8.8pt; color: var(--muted); line-height: 1.75; }
.ans .w b { color: var(--red); font-weight: 600; }
.ans .t { font-size: 7.5pt; color: var(--faint); margin-top: 1mm; }

.foot { margin-top: auto; font-size: 7pt; color: var(--faint); border-top: .6px solid var(--line);
        padding-top: 2mm; display: flex; justify-content: space-between; }
.screen-only { font-size: 8pt; color: var(--faint); text-align: center; margin: 0 0 4mm; }
@media print {
  @page { size: A4; margin: 14mm 12mm; }
  html, body { background: #fff; margin: 0; padding: 0; }
  /* 分页交给浏览器：去掉模拟 A4 的定高与内边距，改用块流 */
  .page { width: auto; min-height: 0; padding: 0; margin: 0; box-shadow: none; display: block; }
  .sec { break-after: avoid; page-break-after: avoid; }
  .q, .ans, .note, .rh, .answers .ah { break-inside: avoid; page-break-inside: avoid; }
  .answers { break-before: page; page-break-before: always; }
  .foot { margin-top: 8mm; }
  .screen-only { display: none; }
  p, li { orphans: 2; widows: 2; }
}
@media screen and (max-width: 900px) {
  body { background: #fff; font-size: 15px; line-height: 1.85; }
  .page { width: auto; min-height: 0; margin: 0; padding: 18px 15px 24px; box-shadow: none; }
  .rh h1 { font-size: 19px; }
  .meta { flex-wrap: wrap; gap: 6px 14px; }
  .answers { page-break-before: auto; border-top: 1.5px solid var(--ink); padding-top: 16px; margin-top: 22px; }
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
<div class="screen-only">打印用 Ctrl/Cmd + P（A4，勾选"背景图形"更好看）· 答案在最后一页，可只打第一页给孩子</div>

<div class="page">
  <div class="rh">
    <div class="k">考前复习卷</div>
    <h1>__TITLE__</h1>
    <div class="sub">__SUBTITLE__</div>
  </div>

  <div class="meta">
    <span>姓名 ____________</span>
    <span>日期 __DATE__</span>
    <span>用时 ______ / __DURATION__</span>
    <span>得分 ______</span>
  </div>
__NOTE__
__BODY__
  <div class="foot"><span>复习卷 · 只考错过的和可能错的</span><span>答案与错因见下一页</span></div>
</div>

<div class="page answers">
  <div class="ah">
    <div class="k">家长用 · 不给孩子看</div>
    <h2>答案与错因提醒</h2>
  </div>
__ANSWER_BODY__
  <div class="foot"><span>__TITLE__</span><span>对完答案，把又错的题在档案里标 reviewing</span></div>
</div>
</body>
</html>
"""


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def filename_of(title, d):
    base = title.replace(" · ", "-").replace(" / ", "-").replace(" ", "")
    return "%s-%s.html" % (base, d.replace("-", ""))


# ── 自动组卷 ────────────────────────────────────────────────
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


def auto_items(root, term=None, subject=None, chapter=None, kp=None, limit=None,
               since=None, until=None):
    """从档案里挑 status != closed 的题，按知识点分组。只用原题，不造变式。"""
    archives = load_archives(root)
    if not archives:
        print("没找到 错题档案-*.json。先批改一次作业，或用 plan.json 自定义组卷。")
        sys.exit(2)

    picked_terms = []
    for path, data in archives:
        subj = os.path.basename(path).replace("错题档案-", "").replace(".json", "")
        if subject and subject not in subj:
            continue
        for t in data.get("terms", []):
            if term and t.get("termId") != term:
                continue
            picked_terms.append((subj, t))

    if not picked_terms:
        print("没有匹配的学期/学科。用 --term / --subject 指定，或先确认档案里的 termId。")
        sys.exit(2)

    groups = {}
    total = 0
    for subj, t in picked_terms:
        for e in t.get("errors", []):
            if e.get("status") == "closed":
                continue
            d = str(e.get("date") or "")
            if since and d and d < since:
                continue
            if until and d and d > until:
                continue
            if chapter and chapter not in (e.get("chapter") or ""):
                continue
            if kp and kp not in (e.get("knowledgePoint") or ""):
                continue
            key = e.get("knowledgePoint") or e.get("knowledgeTheme") or "未分类"
            groups.setdefault((subj, key), []).append(e)
            total += 1

    if not total:
        print("这些条件下没有未掌握的错题（status 全是 closed）—— 那就不用出卷，直接夸孩子。")
        sys.exit(0)

    sections = []
    for (subj, key), errs in groups.items():
        items = []
        for e in errs:
            items.append({
                "q": e.get("question") or "（档案里没记题干，请补填 question 字段）",
                "kind": "原题",
                "answer": e.get("correctAnswer") or "（未记录）",
                "why": e.get("rootCause") or "",
                "tag": "%s · %s" % (e.get("id", ""), e.get("date", "")),
                "from": e.get("chapter") or "",
                "blank": 2 if len(str(e.get("question", ""))) > 40 else 1,
            })
        sections.append({"name": "%s · %s" % (subj, key), "tip": "%d 道" % len(items), "items": items})

    if limit:
        flat = [(s, it) for s in sections for it in s["items"]][:limit]
        sections = []
        for s, it in flat:
            hit = next((x for x in sections if x["name"] == s["name"]), None)
            if hit:
                hit["items"].append(it)
            else:
                sections.append({"name": s["name"], "tip": "", "items": [it]})

    for s in sections:
        s["tip"] = s["tip"] or ("%d 道" % len(s["items"]))
    return sections


# ── 渲染 ────────────────────────────────────────────────────
def render(data):
    body = []
    ans = []
    n = 0
    for sec in data["sections"]:
        body.append('  <div class="sec">%s<span class="tip">%s</span></div>' % (esc(sec["name"]), esc(sec.get("tip", ""))))
        for it in sec["items"]:
            n += 1
            kind = ('<span class="kind">%s</span>' % esc(it["kind"])) if it.get("kind") else ""
            lines = "".join('<div class="rule"></div>' for _ in range(max(1, int(it.get("blank", 1)))))
            body.append(
                '  <div class="q">\n'
                '    <div><span class="no">%d.</span>%s%s</div>\n'
                '    %s\n'
                '  </div>' % (n, esc(it["q"]), kind, lines)
            )
            ans.append(
                '  <div class="ans">\n'
                '    <div class="h">%d. 参考答案%s</div>\n'
                '    <div class="a"><b>%s</b></div>\n'
                '%s'
                '%s\n'
                '  </div>' % (
                    n,
                    ('<span class="badge">%s</span>' % esc(it["tag"])) if it.get("tag") else "",
                    esc(it.get("answer", "")),
                    ('    <div class="w"><b>她当时错在：</b>%s</div>\n' % esc(it["why"])) if it.get("why") else "",
                    ('    <div class="t">出处：%s</div>' % esc(it["from"])) if it.get("from") else "",
                )
            )

    note = '  <div class="note">%s</div>\n' % esc(data["note"]) if data.get("note") else ""
    out = PAGE
    repl = [
        ("__CSS__", CSS),
        ("__TITLE__", esc(data["title"])),
        ("__SUBTITLE__", esc(data.get("subtitle", ""))),
        ("__DATE__", esc(data.get("date", _date.today().isoformat()))),
        ("__DURATION__", esc(data.get("duration", "20 分钟"))),
        ("__NOTE__", note),
        ("__BODY__", "\n".join(body)),
        ("__ANSWER_BODY__", "\n".join(ans)),
    ]
    for k, v in repl:
        out = out.replace(k, v)
    return out


def write(data, root, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    d = data.get("date") or _date.today().isoformat()
    path = os.path.join(out_dir, filename_of(data["title"], d))
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(data))
    total = sum(len(s["items"]) for s in data["sections"])
    print("复习卷已生成: %s（%d 题，%d KB）" % (path, total, os.path.getsize(path) // 1024))
    print("解题页 1 页 + 答案页 1 页；打印选 A4。")
    return path


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("plan", nargs="?", help="组卷 JSON；用 --auto 时省略")
    ap.add_argument("--auto", action="store_true", help="从错题档案自动组卷（只用原题）")
    ap.add_argument("--root", default=None, help="工作目录（含 错题档案/）")
    ap.add_argument("--term", default=None, help="学期 termId，如 2026-2027_四年级上")
    ap.add_argument("--subject", default=None, help="学科，如 数学")
    ap.add_argument("--chapter", default=None, help="章节关键词，如 第三单元")
    ap.add_argument("--kp", default=None, help="知识点关键词")
    ap.add_argument("--since", default=None, help="只取此日期（含）之后记的错题，YYYY-MM-DD")
    ap.add_argument("--until", default=None, help="只取此日期（含）之前记的错题，YYYY-MM-DD")
    ap.add_argument("--limit", type=int, default=None, help="最多出几题")
    ap.add_argument("--out-dir", default=None)
    a = ap.parse_args()

    if a.auto:
        root = os.path.abspath(a.root or os.getcwd())
        secs = auto_items(root, a.term, a.subject, a.chapter, a.kp, a.limit,
                          a.since, a.until)
        total = sum(len(s["items"]) for s in secs)

        subjects = sorted({s["name"].split(" · ")[0] for s in secs})
        term_cn = a.term.split("_")[-1] if (a.term and "_" in a.term) else ""
        mid = a.subject or ("综合" if len(subjects) > 1 else (subjects[0] if subjects else ""))
        tail = a.chapter or "复习卷"
        title = " · ".join([x for x in (term_cn, mid, tail) if x])

        minutes = max(10, min(40, total * 2))
        data = {
            "root": root,
            "title": title,
            "subtitle": "%s · %d 题 · 建议 %d 分钟" % (
                " / ".join(s["name"].split(" · ")[-1] for s in secs)[:70], total, minutes),
            "date": _date.today().isoformat(),
            "duration": "%d 分钟" % minutes,
            "note": "只考错过的题。做完对最后一页的答案；又错的题告诉我，我在档案里标「复测中」。",
            "sections": secs,
        }
        write(data, root, os.path.abspath(a.out_dir or root))
        return

    if not a.plan:
        print(__doc__)
        sys.exit(1)
    data = json.load(open(a.plan, encoding="utf-8"))
    root = os.path.abspath(data.get("root") or os.getcwd())
    write(data, root, os.path.abspath(data.get("out_dir") or root))


if __name__ == "__main__":
    main()
