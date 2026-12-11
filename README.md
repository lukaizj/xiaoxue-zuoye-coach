# 小学作业智能批改与错因教练 (`xiaoxue-zuoye-coach`)

> 面向 AI Coding / Agent 客户端（Antigravity、Codex、Claude Code、Cursor 等）的小学语数英作业拍照批改、红笔圈错、错因诊断与考前组卷 Skill。

## 核心能力

把一份小学作业照片变成三样东西：**逐题批改（建立信任）→ 根因诊断（核心价值）→ 今晚一个动作（可执行）**。

- **第 0 步 · 图片预检 (`scripts/check_image.py`)**：自动拦截糊图、过小、空白、EXIF 方向异常，避免误判。
- **第 1 步 · 逐题批改与红笔标注 (`scripts/mark_all.py` / `scripts/annotate.py`)**：在原图上用红笔圈出错误并裁剪错题证据 (`scripts/crop_evidence.py`)。
- **第 2 步 · 卷面错因诊断**：从涂改密度、空白分布、字迹衰减、跳步等卷面痕迹反推 6 类根因，给出“今晚怎么跟孩子说”的具体话术。
- **第 3 步 · 单文件 HTML 报告**：
  - 每日作业日报 (`scripts/build_daily.py`)
  - 学期错题汇总 (`scripts/build_summary.py`)
  - 考前可打印复习卷（题卷 + 答案双页，`scripts/build_review.py`）

## 目录结构

```text
xiaoxue-zuoye-coach/
├── SKILL.md                 # Skill 主指令与工作流定义
├── CHANGELOG.md             # 版本更新记录
├── requirements.txt         # Python 依赖（Pillow）
├── assets/                  # 数据与错题档案 JSON 模板
├── references/              # 错因分类、证据标准、命名规范等参考文档
└── scripts/                 # 预检、红笔标注、裁剪、日报/复习卷/汇总生成脚本
```

## 环境要求与安装

- **Python**: 3.8+
- **依赖**: `Pillow`（用于图片预检、红笔标注与日报图片压缩）

```bash
pip install -r requirements.txt
python3 scripts/preflight.py
```

### 安装为 Agent Skill

将本仓库克隆到你的 Agent Skills 目录即可使用：

```bash
# 例如 Codex / Agents 通用目录
git clone https://github.com/lukaizj/xiaoxue-zuoye-coach.git ~/.agents/skills/xiaoxue-zuoye-coach
```

或在本仓库目录下直接通过对话触发，例如：
- “批改这份数学作业，把错题在图上圈出来”
- “看看这周的英语作业，重点说错因”
- “下周三单元考试，把这一章还没掌握的错题出成复习卷”

## License

MIT License. Based on [xiaoxue-zuoye-zhenduan](https://skillhub.cn/skills/user_837f0c87/xiaoxue-zuoye-zhenduan) (v1.3.6, MIT).
