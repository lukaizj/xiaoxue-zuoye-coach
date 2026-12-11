# 数据结构：日报 JSON 与错题档案

## 一、日报数据（喂给 `scripts/build_daily.py`）

```json
{
  "root": "工作区绝对路径",
  "out_dir": "可选输出目录",
  "marks": { "证据图相对路径.png": [ {"kind":"circle","box":[33,50,46,92],"label":"少 s → bars","side":"above"} ] },
  "days": [
    {
      "doc_id": "DR-20261103-01",
      "title": "四年级上 · 数学 · 计算器的使用 / 探索规律",
      "h1": "同上，标题字号更大",
      "date_cn": "2026-11-03",
      "n_blank": 20,
      "brief": "对 <b>15</b> 空 · 错 <b>3</b> 空 · 待核对 <b>2</b> 处",
      "errors": [
        {
          "loc": "P30 · 听写购物清单 · 第④空",
          "head": "four bar of chocolate —— bar 漏了复数 s",
          "image": "错题档案/证据/2026-2027_四年级上/E-ENG-20261103-01.png",
          "pair": "她写：four <s>bar</s> …　正确：<b>four bars</b>",
          "why": "为什么错（可含 <b> 强调）",
          "say": "家长可以照读的一句话",
          "tip": "固定动作提醒，可空字符串",
          "extra": "顺带提醒，可空字符串"
        }
      ],
      "verify": [ {"pos":"P30 第①空","q":"two 还是 tow？","body":"怎么核对、两种结果分别意味着什么"} ],
      "verify_note": "可选，覆盖默认提示语",
      "cause": [ ["名词复数","2","four bar→bars；some...toy→toys"] ],
      "cause_sum": "一句话结论",
      "alerts": "行为警报，无则省略整个字段",
      "note": "页脚补充（好信号等），无则省略"
    }
  ]
}
```

**必填**：`doc_id / title / h1 / date_cn / n_blank / brief / errors`
**可选优先**：`verify`（无则不显示待核对块）、`alerts`、`note`、`tip`、`extra`

**文件名自动派生**：`title` 的 ` · ` 换 `-`、` / ` 换 `-`、去空格 + `-YYYYMMDD.html`
例：`四年级上 · 英语 · 名词复数` + `2026-11-03` → `四年级上-英语-名词复数-20261103.html`

---

## 二、错题档案结构（每学科一份 `错题档案-{学科}.json`）

```json
{
  "schemaVersion": 2,
  "student": {"name": "…", "grade": 4},
  "terms": [
    {
      "termId": "2026-2027_四年级上",
      "academicYear": "2026-2027",
      "grade": 4,
      "term": "上",
      "textbook": "北师大版 四年级上册",
      "summary": {
        "errorCount": 2,
        "byStatus": {"open": 2, "reviewing": 0, "closed": 0},
        "byKnowledgePoint": {"计算器功能键": 1},
        "byErrorType": {"概念混淆": 1, "流程缺口": 1},
        "bySource": {"学校教材配套作业": 1, "另购练习册": 1},
        "aiMisjudgmentCount": 2
      },
      "errors": [
        {
          "id": "E-20261103-01",
          "date": "2026-11-03",
          "subject": "数学",
          "source": "学校教材配套作业",
          "chapter": "四上 · 第三单元 乘法 · 神奇的计算工具",
          "knowledgeDomain": "数与代数",
          "knowledgeTheme": "数的认识 / 计算工具",
          "knowledgePoint": "计算器功能键的作用",
          "question": "计算器上AC键的作用是",
          "herAnswer": "A. 清除当前输入的数字",
          "correctAnswer": "B. 清除全部计算并归零",
          "errorType": "概念混淆",
          "rootCause": "AC 与 CE 功能未区分",
          "evidence": "证据/2026-2027_四年级上/E-20261103-01-AC键.png",
          "status": "open",
          "closeRule": "复测两条：AC/CE 口头区分正确 + 其他按键口头抽查能答",
          "interventions": [ {"date":"…","what":"…","result":"待复测"} ]
        }
      ],
      "pendingVerify": [],
      "verifiedCorrect": [],
      "dailyStats": [
        {"date":"2026-11-03","chapter":"…","判定空":24,"确认对":23,"确认错":1,
         "待核对":0,"ai误判":2,"自我纠错事件":1,"主动表达次数":2,
         "涂改密度":"低","空白":0,"行为警报":"无"}
      ]
    }
  ]
}
```

### 状态机（决定考前出卷出哪些）

```
open（错后未处理） → reviewing（订正后复测中） → closed（连续两次变式都对）
```

- 复习卷只出 `status != closed` 的题
- `closeRule` 必须写清"做什么算过关"，不能写"已订正"

### 三个易漏字段

| 字段 | 作用 |
|---|---|
| `source` | 区分「学校教材配套作业」与「另购练习册」。后者不计入本学期进度统计，否则图谱凭空多出薄弱点 |
| `pendingVerify` | 照片看不清、待家长翻本子核对的项，带 `position` + `verifyWhat`（精确到"倒数第二位是 7 还是 1"） |
| `verifiedCorrect` | 家长核对后确认"孩子写对了、是 AI 读错"的项，同时计入 `aiMisjudgmentCount` |

---

## 三、归档索引 `归档索引.json`

跨学期、跨科目的总目录。**出复习卷、出掌握图谱前先读它定位**，不要遍历所有档案。

```json
{
  "textbook": {"publisher": "北师大版", "currentGrade": "四年级上册", "confirmedAt": "2026-11-03"},
  "terms": [
    {
      "termId": "2026-2027_四年级上", "grade": 4, "term": "上",
      "subjects": {
        "数学": {"file":"错题档案-数学.json","termIndex":0,"errorCount":2,"openCount":2,
                 "firstRecord":"2026-11-03","lastRecord":"2026-11-03",
                 "evidenceDir":"证据/2026-2027_四年级上/",
                 "recurringPatterns":[{"pattern":"算对但输出丢失","count":2,"refs":["E-20261103-02","E-20261101-01"]}]},
                 // pattern 必须用 behavior-patterns.md 代码表的固定名称（P1 算对但输出丢失 等），禁止自由文本——自由文本无法计数
        "英语": {"…": "同上"}
      }
    }
  ]
}
```

---

## 四、目录布局

```
工作区/
├── 错题档案/
│   ├── 错题档案-数学.json
│   ├── 错题档案-英语.json
│   ├── 归档索引.json
│   ├── 笔迹识别备忘.md          # 识别纠错池（见 recognition-memory.md）
│   └── 证据/
│       └── 2026-2027_四年级上/   # 按学期分目录
│           ├── E-20261103-01-AC键.png
│           └── E-20261103-01-AC键_marked.png   # 标注版，原图永不覆盖
└── 四年级上-数学-xxx-20261103.html
```

---

## 五、日报内容取舍铁律

日报**只放需要家长动手或动嘴的事**，其余全部沉到档案。

| 该进日报 | 不该进日报（进档案） |
|---|---|
| 错了哪道、原题截图、为什么错、怎么说 | 逐题对错清单、判定空数明细 |
| 需要核对的（精确到位置和看什么） | 行为体征数据、涂改密度、空白率 |
| 今天只讲一件事的结论 | "档案已更新"这类工作日志 |
| 好信号（1–2 条，简短） | 好信号的完整统计 |

**没有问题的项目一律不显示**——诊断系统若每份都能找出"病"，两周就会被弃用。
