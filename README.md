# XHS发布 — 小红书文案生成技能

一个基于 Claude Code 的小红书内容生产工作流，覆盖热点抓取 → 选题 → 文案生成 → 多 Agent 诊断 → 质量评估 → 数据记录全流程。

## 功能

- 热点抓取（微博/头条/百度/知乎/36Kr）并按垂类过滤
- 3 个选题方向生成，支持用户确认
- 人设注入文案生成（从 `config.yaml` 读取）
- 4 个 subagent 并行诊断（内容/增长/用户模拟/综合）
- 算法推荐分评估（CTR + CES + SEO + 历史对照）
- 去 AI 化评分（humanness_score）
- 发布前合规检查（标题长度/价格词/字数/互动引导）
- 封面提示词生成（支持文生图和图生图）
- 发布后数据记录与分析

## 快速开始

### 1. 运行初始化向导

```bash
python3 setup.py
```

按提示填写账号人设、API Key、热点关键词，完成后自动写入 `config.yaml`。

### 2. 安装依赖

```bash
pip install requests pyyaml
```

### 3. 触发技能

在 Claude Code 中输入：

```
/hot AI工具
```

或自然语言：

```
写一篇关于 AI 效率工具的小红书笔记
```

## 目录结构

```
XHS发布/
├── SKILL.md                    # 技能主文档（Claude Code 读取）
├── config.yaml                 # 用户配置（首次使用必填）
├── scripts/
│   ├── model_a.py              # 预评分（基于推荐算法数学模型）
│   ├── algorithm_optimizer.py  # 算法推荐分（CTR/CES/SEO）
│   ├── humanness_score.py      # 去 AI 化评分
│   ├── check_before_post.py    # 发布前检查
│   ├── fetch_hotspots.py       # 热点抓取
│   ├── generate_cover.py       # 封面图生成（可选手动执行）
│   ├── log_stats.py            # 数据记录
│   └── diagnose.py             # 数据提取 + Model A 预评分（JSON 输出）
├── templates/
│   ├── account-persona.md      # 人设填写指南
│   └── post-template.md        # 文案输出格式模板
├── content/
│   └── example-post.md         # 示例文案
└── 底图/
    └── README.md               # 封面底图使用说明
```

## 质量标准

| 指标 | 要求 |
|------|------|
| 标题长度 | ≤20 字符 |
| 正文+标签 | ≤1000 字 |
| 算法推荐分 | ≥50（B 级强制），建议 ≥65（A 级） |
| 去 AI 化评分 | <30 |
| 标签数量 | 5-10 个 |

## 评分体系

注意：这里有两套独立评分系统，阈值不同。

**综合评分**（diagnose.py + 多 Agent 诊断输出）：

| 评级 | 分数 | 含义 |
|------|------|------|
| S | ≥90 | 爆款潜力 |
| A | ≥75 | 优质内容 |
| B | ≥60 | 中位水平 |
| C | ≥40 | 建议优化 |
| D | <40 | 建议重写 |

**算法推荐分**（algorithm_optimizer.py 输出，强制要求 ≥50）：

| 评级 | 分数 | 含义 |
|------|------|------|
| S | ≥80 | 强烈推荐发布 |
| A | ≥65 | 可以发布 |
| B | ≥50 | 建议优化后发布（最低门槛） |
| C | ≥40 | 存在明显问题 |
| D | <40 | 建议重写 |

## 手动执行脚本

```bash
# 预评分（model_a.py 是纯模块，通过 diagnose.py 调用）
python3 scripts/diagnose.py content/draft-20260428.md --json

# 算法推荐分
python3 scripts/algorithm_optimizer.py content/draft-20260428.md

# 去 AI 化评分
python3 scripts/humanness_score.py content/draft-20260428.md --verbose

# 发布前检查
python3 scripts/check_before_post.py content/draft-20260428.md

# 生成封面图（需配置 image.api_key）
python3 scripts/generate_cover.py --article content/final-20260428.md --output cover.png

# 记录发布数据
python3 scripts/log_stats.py --file content/final-20260428.md --views 1234 --likes 89 --saves 23 --comments 12 --days 1

# 查看数据报告
python3 scripts/log_stats.py --report
```

## 依赖

- Python 3.8+
- `requests`
- `pyyaml`
- Claude Code（用于运行技能）

## License

MIT
