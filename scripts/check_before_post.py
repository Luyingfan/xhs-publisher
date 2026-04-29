#!/usr/bin/env python3
"""
小红书文案发布前检查清单

在 Humanize 之后、发布之前运行，确保没有低级错误。

检查项：
1. 标题长度 ≤20 字符（UTF-16 编码）
2. 无具体价格词（用"付费参加"代替）
3. 正文字数 ≤1000 字（小红书平台限制）
4. 包含互动引导
5. 标签 5-10 个
6. 配图建议完整
7. 发布说明完整（账号 + 时间）
8. 星期几核对（发布前必须确认）

Usage:
    python3 scripts/check_before_post.py content/final-20260409.md
    python3 scripts/check_before_post.py content/final-20260409.md --fix
"""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path


# ============================================================
# 检查项
# ============================================================

PRICE_WORDS = [
    "168 元", "999 元", "￥", "¥", "元/人", "元/位",
    "报名费", "费用", "价格", "收费",
]

INTERACTION_WORDS = [
    "评论区", "私信", "留个", "聊聊", "爪", "1",
    "提问", "分享", "说说", "你怎么看", "你觉得",
    "有同款吗", "遇到过吗", "一起来",
]


def check_title_length(content: str) -> dict:
    """标题长度 ≤20 字符"""
    lines = content.split('\n')
    title = ""

    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("## 标题"):
            if i + 1 < len(lines):
                title = lines[i + 1].strip()
            break
        elif stripped.startswith("# ") or stripped.startswith("## "):
            header_text = stripped.lstrip("#").strip()
            if header_text not in ("标题", "正文", "标签", "配图建议", "发布说明", "封面提示词"):
                if len(header_text) <= 20:
                    title = header_text
                    break
        elif stripped and not stripped.startswith("#") and len(stripped) <= 20:
            title = stripped
            break

    if not title:
        return {"pass": False, "issue": "未找到标题", "suggestion": "添加## 标题 行"}

    length = len(title.encode('utf-16-le')) // 2

    if length <= 20:
        return {"pass": True, "detail": f"标题{length}字符"}
    else:
        return {
            "pass": False,
            "issue": f"标题过长：{length}字符（上限 20）",
            "suggestion": f"建议删减{length - 20}字符"
        }


def check_price_words(content: str) -> dict:
    """无具体价格词"""
    hits = []
    for word in PRICE_WORDS:
        if word in content:
            hits.append(word)

    if not hits:
        return {"pass": True, "detail": "无价格词"}
    else:
        return {
            "pass": False,
            "issue": f"包含价格词：{', '.join(hits)}",
            "suggestion": "用'付费参加'代替具体金额"
        }


def check_word_count(content: str) -> dict:
    """正文+标签 ≤1000 字（小红书平台限制，标签也计入）"""
    # 提取正文
    body_start = content.find("## 正文")
    if body_start == -1:
        return {"pass": False, "issue": "未找到## 正文"}

    body_end = content.find("## 标签", body_start)
    if body_end == -1:
        body_end = len(content)

    body = content[body_start:body_end]
    # 排除标记行
    body = re.sub(r'^#+\s+.*$', '', body, flags=re.MULTILINE)
    body = re.sub(r'#\w+#', '', body)
    body_count = len(body.replace(" ", "").replace("\n", ""))

    # 提取标签字数
    tag_section_start = content.find("## 标签")
    tag_count = 0
    if tag_section_start != -1:
        tag_section_end = content.find("##", tag_section_start + 1)
        if tag_section_end == -1:
            tag_section_end = len(content)
        tag_text = content[tag_section_start:tag_section_end]
        tag_text = re.sub(r'^##\s*标签\s*', '', tag_text, flags=re.MULTILINE)
        tag_count = len(tag_text.replace(" ", "").replace("\n", ""))

    total_count = body_count + tag_count

    # 小红书平台限制 1000 字以内（正文+标签合计）
    if total_count <= 1000:
        return {"pass": True, "detail": f"正文{body_count}字+标签{tag_count}字={total_count}字"}
    else:
        return {
            "pass": False,
            "issue": f"正文+标签超限：{total_count}字（上限 1000）",
            "suggestion": "删减冗余表述或减少标签数量"
        }


def check_interaction(content: str) -> dict:
    """包含互动引导"""
    hits = [w for w in INTERACTION_WORDS if w in content]

    if len(hits) >= 1:
        return {"pass": True, "detail": f"包含互动引导：{', '.join(hits)}"}
    else:
        return {
            "pass": False,
            "issue": "缺少互动引导",
            "suggestion": "在结尾添加'评论区聊聊'/'留个 1'等"
        }


def check_tags(content: str) -> dict:
    """标签 5-10 个"""
    tag_section_start = content.find("## 标签")
    if tag_section_start != -1:
        tag_section_end = content.find("##", tag_section_start + 2)
        if tag_section_end == -1:
            tag_section_end = len(content)
        tag_section = content[tag_section_start:tag_section_end]
    else:
        tag_section = content
    tags = re.findall(r'#([^\s#]+)', tag_section)
    tag_count = len(tags)

    if 5 <= tag_count <= 10:
        return {"pass": True, "detail": f"{tag_count}个标签"}
    elif tag_count < 5:
        return {
            "pass": False,
            "issue": f"标签偏少：{tag_count}个（建议 5-10）",
            "suggestion": "补充相关话题标签"
        }
    else:
        return {
            "pass": False,
            "issue": f"标签偏多：{tag_count}个（建议 5-10）",
            "suggestion": "删除不相关的标签"
        }


def check_image_suggestions(content: str) -> dict:
    """配图建议完整"""
    if "## 配图建议" not in content:
        return {"pass": False, "issue": "缺少配图建议"}

    # 检查是否有封面描述
    if "**封面**" not in content and "封面：" not in content:
        return {"pass": False, "issue": "配图建议缺少封面描述"}

    return {"pass": True, "detail": "配图建议完整"}


def check_publish_info(content: str) -> dict:
    """发布说明完整"""
    if "## 发布说明" not in content:
        return {"pass": False, "issue": "缺少发布说明"}

    # 检查账号
    has_account = "账号：" in content or "账号:" in content
    # 检查时间
    has_time = "发布时间：" in content or "发布时间:" in content

    if has_account and has_time:
        return {"pass": True, "detail": "发布说明完整"}
    elif has_account:
        return {"pass": False, "issue": "发布说明缺少发布时间"}
    elif has_time:
        return {"pass": False, "issue": "发布说明缺少账号"}
    else:
        return {"pass": False, "issue": "发布说明缺少账号和发布时间"}


def check_calendar(date_str: str = None) -> dict:
    """核对星期几"""
    if date_str:
        try:
            date = datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            return {"pass": True, "detail": "日期格式需验证"}
    else:
        date = datetime.now()

    weekday = date.strftime("%A")
    _weekday_map = {"0": "日", "1": "一", "2": "二", "3": "三", "4": "四", "5": "五", "6": "六"}
    weekday_cn = _weekday_map[date.strftime("%w")]

    # 检查发布时间是否为 13:30
    return {
        "pass": True,
        "detail": f"{date.strftime('%Y-%m-%d')} 是{weekday}（星期{weekday_cn}）",
        "reminder": "发布时间：13:30（工作日/周末相同）"
    }


def detect_account(content: str) -> str:
    """从发布说明中提取账号名"""
    for line in content.split("\n"):
        if "账号：" in line or "账号:" in line:
            parts = line.split("：" if "：" in line else ":")
            if len(parts) > 1:
                return parts[1].strip()
    return ""


# ============================================================
# 主流程
# ============================================================

CHECKS = [
    ("标题长度", check_title_length),
    ("价格词", check_price_words),
    ("正文字数", check_word_count),
    ("互动引导", check_interaction),
    ("标签数量", check_tags),
    ("配图建议", check_image_suggestions),
    ("发布说明", check_publish_info),
]


def run_checks(content: str, account: str = "", date_str: str = None) -> dict:
    """执行所有检查"""
    results = {
        "passed": 0,
        "failed": 0,
        "checks": [],
        "calendar": None,
    }

    for name, func in CHECKS:
        result = func(content)

        result["name"] = name
        results["checks"].append(result)

        if result.get("pass"):
            results["passed"] += 1
        else:
            results["failed"] += 1

    # 日历检查
    results["calendar"] = check_calendar(date_str)

    return results


def print_report(results: dict, show_suggestions: bool = False):
    """打印检查报告"""
    total = results["passed"] + results["failed"]

    print("\n" + "=" * 60)
    print("📋 小红书文案发布前检查清单")
    print("=" * 60)

    for check in results["checks"]:
        name = check["name"]
        if check.get("pass"):
            print(f"✅ {name}: {check.get('detail', '')}")
        else:
            print(f"❌ {name}: {check.get('issue', '')}")
            if show_suggestions:
                print(f"   💡 建议：{check.get('suggestion', '')}")

    # 日历提醒
    calendar = results.get("calendar", {})
    if calendar:
        print(f"\n📅 {calendar.get('detail', '')}")
        print(f"   ⏰ {calendar.get('reminder', '')}")

    # 总结
    print(f"\n{'=' * 60}")
    if results["failed"] == 0:
        print("✅ 全部通过！可以发布")
    else:
        print(f"⚠️  {results['failed']}/{total} 项未通过")
        if show_suggestions:
            print("已尝试自动修复，请检查上方结果")
        else:
            print("建议修复后再发布，或使用 --fix 自动修复可修复的问题")


def auto_fix(content: str, results: dict) -> str:
    """自动修复可修复的问题"""
    fixed = content

    for check in results["checks"]:
        if check.get("pass"):
            continue

        name = check["name"]

        # 互动引导缺失 → 自动补充
        if name == "互动引导" and "评论区" not in fixed:
            if "## 标签" in fixed:
                fixed = fixed.replace("## 标签", "\n你们遇到过类似问题吗？评论区聊聊。\n\n## 标签")
            print("💡 已补充互动引导")

    return fixed


def main():
    parser = argparse.ArgumentParser(description="小红书文案发布前检查")
    parser.add_argument("input", help="文案文件路径")
    parser.add_argument("--fix", action="store_true", help="自动修复可修复的问题（目前仅修复互动引导缺失）")
    parser.add_argument("--date", type=str, help="发布日期（YYYY-MM-DD），默认今天")
    parser.add_argument("--json", action="store_true", help="JSON 输出")
    args = parser.parse_args()

    content = Path(args.input).read_text(encoding="utf-8")
    account = detect_account(content)

    results = run_checks(content, account, args.date)

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return

    print_report(results, show_suggestions=args.fix)

    # 自动修复
    if args.fix and results["failed"] > 0:
        fixed_content = auto_fix(content, results)
        if fixed_content != content:
            # 备份原文件
            backup = Path(args.input).with_suffix(".md.bak")
            backup.write_text(content, encoding="utf-8")
            print(f"\n💾 原文件已备份到：{backup}")

            # 覆盖原文件
            Path(args.input).write_text(fixed_content, encoding="utf-8")
            print(f"✅ 已修复并保存：{args.input}")

            # 重新检查
            print("\n🔄 重新检查...")
            new_content = fixed_content
            new_results = run_checks(new_content, account, args.date)
            print_report(new_results, show_suggestions=True)


if __name__ == "__main__":
    main()
