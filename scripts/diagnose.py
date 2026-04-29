#!/usr/bin/env python3
"""
小红书文案诊断 — 数据提取 + Model A 预评分

本脚本只负责：
  1. 解析文案文件，提取标题/正文/标签
  2. 运行 Model A 预评分（纯数学，<50ms）
  3. 输出结构化 JSON 供 Claude Code 做诊断

多 Agent 诊断和改写由 Claude Code 直接完成，不再独立调 LLM API。

Usage:
    python3 scripts/diagnose.py content/draft-20260413.md
    python3 scripts/diagnose.py content/draft-20260413.md --json
    python3 scripts/diagnose.py content/draft-20260413.md --verbose
"""

import argparse
import json
import sys
from pathlib import Path

# ── 依赖 ──

script_dir = Path(__file__).parent
sys.path.insert(0, str(script_dir))
import model_a


# ── 解析文案 ──

def _load_draft(file_path: str) -> dict:
    """解析文案文件，提取标题、正文、标签"""
    content = Path(file_path).read_text(encoding="utf-8")
    lines = content.split("\n")

    title = ""
    body = ""
    tags = []
    body_section = False
    tag_section = False

    for i, line in enumerate(lines):
        stripped = line.strip()

        if not title:
            if stripped.startswith("## 标题"):
                if i + 1 < len(lines):
                    title = lines[i + 1].strip()
            elif stripped and len(stripped) <= 20 and not stripped.startswith("#"):
                title = stripped

        if stripped.startswith("## 正文"):
            body_section = True
            tag_section = False
            continue
        if stripped.startswith("## 标签"):
            body_section = False
            tag_section = True
            continue
        if stripped.startswith("## 配图建议") or stripped.startswith("## 发布说明"):
            body_section = False
            tag_section = False
            continue

        if body_section:
            body += line + "\n"

        if tag_section and stripped.startswith("#") and not stripped.startswith("##"):
            for part in stripped.split():
                if part.startswith("#") and len(part) > 1:
                    tags.append(part.lstrip("#"))

    if not title:
        title = body[:20]

    return {
        "title": title,
        "body": body.strip(),
        "tags": tags,
        "full_content": content,
        "file_path": file_path,
    }


# ── 输出 ──

def print_summary(draft: dict, model_a_result: dict, verbose: bool = False):
    """打印诊断摘要"""
    print("\n" + "=" * 60)
    print("🔬 小红书文案诊断")
    print("=" * 60)
    print(f"\n  标题: {draft['title']}")
    print(f"  正文: {len(draft['body'])} 字")
    print(f"  标签: {len(draft['tags'])} 个")
    print(f"  品类: {model_a_result['category_cn']}")

    print(f"\n{'─' * 60}")
    print(f"  📊 Model A 预评分: {model_a_result['total_score']} / 100  [{model_a_result['level']}]")
    print(f"  {model_a_result['level_desc']}")
    print(f"{'─' * 60}")

    dim_names = {
        "title_quality": "标题质量",
        "content_quality": "内容质量",
        "visual_quality": "视觉质量",
        "tag_strategy": "标签策略",
        "engagement_potential": "互动潜力",
    }
    dims = model_a_result["dimensions"]
    weights = model_a_result["weights"]
    for k, v in dims.items():
        label = dim_names.get(k, k)
        bar = "█" * int(v / 5) + "░" * (20 - int(v / 5))
        print(f"    {label:8s} {bar} {v:5.1f} (权重 {weights[k]:.1%})")

    bl = model_a_result["baseline"]
    sample_warning = " ⚠️ 估算值，仅供参考" if bl.get("sample_size", 1) == 0 else ""
    print(f"\n  📈 {model_a_result['category_cn']}品类基线:{sample_warning}")
    print(f"    平均互动: {bl['avg_engagement']:,} | 中位数: {bl['median']:,} | 爆款线: {bl['viral_threshold']:,}")

    if verbose:
        print(f"\n{'─' * 60}")
        print("  🤖 下一步：请 Claude Code 根据以上数据做 4-Agent 诊断 + 改写")


def main():
    parser = argparse.ArgumentParser(description="小红书文案诊断（数据提取 + Model A 预评分）")
    parser.add_argument("file", help="文案文件路径")
    parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")
    parser.add_argument("--json", action="store_true", help="JSON 输出")
    args = parser.parse_args()

    draft = _load_draft(args.file)
    if not draft["title"]:
        print("❌ 无法解析文案文件")
        sys.exit(1)

    category = model_a.detect_category(draft["title"], draft["body"], draft["tags"])
    model_a_result = model_a.pre_score(draft["title"], draft["body"], category, draft["tags"])

    if args.json:
        output = {
            "draft": {
                "title": draft["title"],
                "body": draft["body"],
                "tags": draft["tags"],
            },
            "model_a": model_a_result,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        if args.verbose:
            print(f"📄 已加载: {args.file}")
        print_summary(draft, model_a_result, verbose=args.verbose)


if __name__ == "__main__":
    main()
