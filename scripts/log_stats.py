#!/usr/bin/env python3
"""
小红书文案数据记录工具

因为小红书不能自动爬数据，所以用手动输入 + 分析的方式。

Usage:
    # 记录数据
    python3 scripts/log_stats.py --file content/final-20260409.md \
        --views 1234 --likes 89 --saves 23 --comments 12

    # 查看历史数据
    python3 scripts/log_stats.py --list

    # 导出分析报告
    python3 scripts/log_stats.py --report
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import yaml

SKILL_DIR = Path(__file__).parent.parent
HISTORY_FILE = SKILL_DIR / "history.yaml"


# ============================================================
# 数据结构
# ============================================================

def load_history() -> dict:
    """加载历史记录"""
    if not HISTORY_FILE.exists():
        return {"articles": []}

    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {"articles": []}


def save_history(data: dict):
    """保存历史记录"""
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False)


def extract_metadata(file_path: str) -> dict:
    """从文案文件提取元数据"""
    content = Path(file_path).read_text(encoding="utf-8")
    lines = content.split('\n')

    metadata = {
        "title": "",
        "account": "",
        "file": file_path,
    }

    for i, line in enumerate(lines):
        stripped = line.strip()
        if not metadata["title"]:
            if stripped.startswith("## 标题") and i + 1 < len(lines):
                metadata["title"] = lines[i + 1].strip()
            elif stripped.startswith("# ") or stripped.startswith("## "):
                header_text = stripped.lstrip("#").strip()
                if header_text not in ("标题", "正文", "标签", "配图建议", "发布说明", "封面提示词"):
                    if len(header_text) <= 20:
                        metadata["title"] = header_text
            elif stripped and not stripped.startswith("#") and len(stripped) <= 20:
                metadata["title"] = stripped
        if "账号：" in line or "账号:" in line:
            parts = line.split("：" if "：" in line else ":")
            if len(parts) > 1:
                metadata["account"] = parts[1].strip()

    return metadata


# ============================================================
# 命令实现
# ============================================================

def _extract_body_and_tags(file_path: str) -> tuple:
    """从文案文件提取正文和标签，供历史对照分析使用"""
    content = Path(file_path).read_text(encoding="utf-8")
    lines = content.split("\n")
    body = ""
    tags = []
    body_section = False
    tag_section = False

    for line in lines:
        stripped = line.strip()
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

    return body.strip(), tags


def log_stats(file_path: str, views: int, likes: int, saves: int, comments: int, days_since_post: int = 1):
    """记录单篇文案数据"""
    history = load_history()

    metadata = extract_metadata(file_path)
    if not metadata["title"]:
        print("❌ 无法从文件中提取标题")
        sys.exit(1)

    body, tags = _extract_body_and_tags(file_path)

    # 计算衍生指标
    like_rate = round(likes / views * 100, 2) if views > 0 else 0
    save_rate = round(saves / views * 100, 2) if views > 0 else 0
    comment_rate = round(comments / views * 100, 2) if views > 0 else 0
    engagement_rate = round((likes + saves + comments) / views * 100, 2) if views > 0 else 0

    # 日平均数据（用于跨时间对比）
    daily_views = int(views / days_since_post) if days_since_post > 0 else views

    article = {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "title": metadata["title"],
        "account": metadata["account"],
        "file": file_path,
        "body": body,
        "tags": tags,
        "stats": {
            "views": views,
            "likes": likes,
            "saves": saves,
            "comments": comments,
            "like_rate": like_rate,
            "save_rate": save_rate,
            "comment_rate": comment_rate,
            "engagement_rate": engagement_rate,
            "daily_views": daily_views,
            "days_since_post": days_since_post,
        }
    }

    # 同一文件路径已存在则更新，否则追加
    existing_idx = next(
        (i for i, a in enumerate(history["articles"]) if a.get("file") == file_path),
        None,
    )
    if existing_idx is not None:
        history["articles"][existing_idx] = article
        print(f"🔄 已更新：{metadata['title']}")
    else:
        history["articles"].append(article)
        print(f"✅ 已记录：{metadata['title']}")
    print(f"   账号：{metadata['account']}")
    print(f"   小眼睛：{views}")
    print(f"   点赞：{likes} ({like_rate}%)")
    print(f"   收藏：{saves} ({save_rate}%)")
    print(f"   评论：{comments} ({comment_rate}%)")
    print(f"   互动率：{engagement_rate}%")

    save_history(history)


def list_articles(limit: int = 10):
    """列出历史文章"""
    history = load_history()
    articles = history.get("articles", [])

    if not articles:
        print("📭 暂无历史记录")
        return

    # 按日期倒序
    articles.sort(key=lambda x: x.get("date", ""), reverse=True)

    print(f"\n📊 历史记录（最近{limit}篇）\n")
    print(f"{'日期':<12} {'账号':<6} {'标题':<25} {'小眼睛':<8} {'点赞':<6} {'收藏':<6} {'互动率':<8}")
    print("-" * 80)

    for article in articles[:limit]:
        date = article.get("date", "未知")
        account = article.get("account", "")
        title = article.get("title", "无题")[:25]
        stats = article.get("stats", {})
        views = stats.get("views", 0)
        likes = stats.get("likes", 0)
        saves = stats.get("saves", 0)
        engagement = stats.get("engagement_rate", 0)

        print(f"{date:<12} {account:<6} {title:<25} {views:<8} {likes:<6} {saves:<6} {engagement:.1f}%")

    print()


def generate_report():
    """生成分析报告"""
    history = load_history()
    articles = history.get("articles", [])

    if not articles:
        print("📭 暂无数据，无法生成报告")
        return

    # 按账号分组
    accounts = {}
    for a in articles:
        acc = a.get("account", "未知")
        accounts.setdefault(acc, []).append(a)

    print("\n" + "=" * 60)
    print("📊 小红书数据分析报告")
    print("=" * 60)

    print(f"\n📌 总体概况")
    print(f"   总篇数：{len(articles)}")
    for acc, acc_articles in accounts.items():
        print(f"   {acc}：{len(acc_articles)} 篇")

    for acc, acc_articles in accounts.items():
        print(f"\n📌 {acc} 账号分析")
        _analyze_account(acc_articles, acc)

    print(f"\n📌 最佳/最差表现")
    all_engagement = [(a, a.get("stats", {}).get("engagement_rate", 0)) for a in articles if a.get("stats")]
    if all_engagement:
        best = max(all_engagement, key=lambda x: x[1])
        worst = min(all_engagement, key=lambda x: x[1])
        print(f"   最佳互动率：{best[1]:.1f}% - {best[0].get('title', '')[:30]}")
        print(f"   最差互动率：{worst[1]:.1f}% - {worst[0].get('title', '')[:30]}")

    print(f"\n💡 优化建议")
    _generate_suggestions(articles)


def _analyze_account(articles: list, account_name: str):
    """分析单个账号数据"""
    total_views = sum(a.get("stats", {}).get("views", 0) for a in articles)
    total_likes = sum(a.get("stats", {}).get("likes", 0) for a in articles)
    total_saves = sum(a.get("stats", {}).get("saves", 0) for a in articles)
    total_comments = sum(a.get("stats", {}).get("comments", 0) for a in articles)

    avg_views = total_views / len(articles) if articles else 0
    avg_engagement = sum(a.get("stats", {}).get("engagement_rate", 0) for a in articles) / len(articles) if articles else 0

    print(f"   篇数：{len(articles)}")
    print(f"   平均小眼睛：{avg_views:.0f}")
    print(f"   平均互动率：{avg_engagement:.1f}%")
    print(f"   总点赞：{total_likes}")
    print(f"   总收藏：{total_saves}")


def _generate_suggestions(articles: list):
    """生成优化建议"""
    topic_performance = {}
    for article in articles:
        title = article.get("title", "")
        stats = article.get("stats", {})
        engagement = stats.get("engagement_rate", 0)

        if "AI" in title or "工具" in title:
            topic = "AI 工具"
        elif "宠物" in title or "猫" in title or "狗" in title:
            topic = "宠物"
        elif "活动" in title or "招募" in title:
            topic = "活动招募"
        elif "教程" in title or "攻略" in title or "方法" in title:
            topic = "干货教程"
        else:
            topic = "其他"

        if topic not in topic_performance:
            topic_performance[topic] = []
        topic_performance[topic].append(engagement)

    if topic_performance:
        topic_avg = {t: sum(e) / len(e) for t, e in topic_performance.items()}
        sorted_topics = sorted(topic_avg.items(), key=lambda x: x[1], reverse=True)

        if len(sorted_topics) > 1:
            best_topic = sorted_topics[0]
            worst_topic = sorted_topics[-1]
            print(f"   1. {best_topic[0]}类内容互动率最高（{best_topic[1]:.1f}%），建议多写")
            if worst_topic[1] < 3:
                print(f"   2. {worst_topic[0]}类内容互动率偏低（{worst_topic[1]:.1f}%），可优化或减少")


def main():
    parser = argparse.ArgumentParser(description="小红书文案数据记录工具")
    parser.add_argument("--file", "-f", type=str, help="文案文件路径")
    parser.add_argument("--views", "-v", type=int, help="小眼睛数")
    parser.add_argument("--likes", "-l", type=int, help="点赞数")
    parser.add_argument("--saves", "-s", type=int, help="收藏数")
    parser.add_argument("--comments", "-c", type=int, help="评论数")
    parser.add_argument("--days", "-d", type=int, default=1, help="发布后天数（用于计算日均）")
    parser.add_argument("--list", action="store_true", help="列出历史记录")
    parser.add_argument("--report", action="store_true", help="生成分析报告")
    parser.add_argument("--export", type=str, help="导出为 JSON 文件")

    args = parser.parse_args()

    # 记录数据
    if args.file and args.views is not None:
        if not all([args.likes is not None, args.saves is not None, args.comments is not None]):
            print("❌ 需要同时提供 --views --likes --saves --comments")
            sys.exit(1)

        log_stats(args.file, args.views, args.likes, args.saves, args.comments, args.days)
        return

    # 列出历史
    if args.list:
        list_articles()
        return

    # 生成报告
    if args.report:
        generate_report()
        return

    # 导出 JSON
    if args.export:
        history = load_history()
        Path(args.export).write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"✅ 已导出到：{args.export}")
        return

    # 默认帮助
    parser.print_help()


if __name__ == "__main__":
    main()
