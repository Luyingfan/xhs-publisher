#!/usr/bin/env python3
"""
小红书算法推荐分优化器

参考 X (Twitter) For You 算法架构，适配小红书推荐系统：
- 多行为预测: P(点赞), P(收藏), P(评论), P(转发), P(关注)
- 加权打分: CES = 点赞×1 + 收藏×1 + 转发×8 + 评论×4 + 关注×8
- 检索优化: SEO 关键词覆盖（对应 Phoenix Retrieval）
- 排名优化: CTR 预测（对应 Phoenix Ranking）
- 多样性检查: 与历史内容去同质化（对应 Author Diversity）

Usage:
    python3 scripts/algorithm_optimizer.py content/draft-20260409.md
    python3 scripts/algorithm_optimizer.py content/draft-20260409.md --verbose
"""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import yaml

SKILL_DIR = Path(__file__).parent.parent
HISTORY_FILE = SKILL_DIR / "history.yaml"

# ============================================================
# CES 权重（小红书核心分发公式）
# ============================================================
CES_WEIGHTS = {
    "like": 1,
    "save": 1,
    "comment": 4,
    "share": 8,
    "follow": 8,
}

# ============================================================
# 解析文案
# ============================================================
def parse_draft(file_path: str) -> dict:
    """解析 draft/final 文件，提取标题、正文、标签"""
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    title = ""
    body = ""
    tags = []

    lines = content.split("\n")
    body_start = 0

    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("# ") or stripped.startswith("## "):
            header_text = stripped.lstrip("#").strip()
            if header_text == "标题":
                if i + 1 < len(lines):
                    title = lines[i + 1].strip()
                    body_start = i + 2
                break
            elif len(header_text) <= 20:
                title = header_text
                body_start = i + 1
                break
        elif stripped and not title and len(stripped) <= 20:
            title = stripped
            body_start = i + 1
            break

    body_lines = lines[body_start:]

    remaining_body = []
    in_tag_section = False
    body_section_headers = {"## 配图建议", "## 发布说明", "## 标签"}

    for line in body_lines:
        stripped = line.strip()

        if stripped in body_section_headers:
            in_tag_section = True

        if in_tag_section:
            if stripped.startswith("#") and not stripped.startswith("##"):
                for tag_part in stripped.split():
                    if tag_part.startswith("#"):
                        tags.append(tag_part.lstrip("#").strip())
            continue

        remaining_body.append(line)

    body = "\n".join(remaining_body).strip()

    if not title and body:
        title = body[:20]

    return {
        "title": title,
        "body": body,
        "tags": tags,
        "full_content": content,
        "file_path": file_path,
    }


# ============================================================
# 加载历史数据
# ============================================================
def load_history() -> dict:
    if not HISTORY_FILE.exists():
        return {"articles": []}
    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {"articles": []}


# ============================================================
# CTR 预测优化
# ============================================================
def score_ctr(draft: dict) -> dict:
    title = draft["title"]
    body = draft["body"]

    scores = {}

    # 1. 标题长度
    title_len = len(title)
    if 10 <= title_len <= 20:
        scores["title_length"] = min(title_len / 20.0, 1.0) * 100
    elif title_len < 10:
        scores["title_length"] = 30
    else:
        scores["title_length"] = 20

    # 2. 情绪词检测
    emotional_markers = [
        "！", "啊", "天哪", "救命", "绝了", "疯了", "哭了",
        "后悔", "终于", "原来", "竟然", "千万别", "别再", "居然",
        "!", "?", "？",
    ]
    emotion_count = sum(1 for m in emotional_markers if m in title)
    scores["emotional_hook"] = min(emotion_count * 35, 100)

    # 3. 悬念/疑问句式
    question_patterns = [r".*吗.*", r".*怎么.*", r".*为什么.*", r".*什么.*",
                        r".*如何.*", r".*真的.*", r".*到底.*"]
    is_question = any(re.match(p, title) for p in question_patterns)
    scores["question_format"] = 80 if is_question else 40

    # 4. 数字锚点
    has_number = bool(re.search(r"\d+", title))
    scores["number_anchor"] = 75 if has_number else 45

    # 5. 开头 3 行钩子
    first_lines = body.split("\n")[:3]
    first_text = " ".join(first_lines).strip()
    hook_signals = ["我", "你", "真的", "千万别", "注意", "发现", "踩坑",
                   "分享", "干货", "免费", "手把手"]
    hook_count = sum(1 for s in hook_signals if s in first_text)
    scores["content_hook"] = min(hook_count * 25, 100)

    weights = {
        "title_length": 0.15,
        "emotional_hook": 0.25,
        "question_format": 0.20,
        "number_anchor": 0.15,
        "content_hook": 0.25,
    }
    ctr_score = sum(scores[k] * w for k, w in weights.items())

    return {
        "ctr_score": round(ctr_score, 1),
        "details": {k: round(v, 1) for k, v in scores.items()},
    }


# ============================================================
# CES 预估
# ============================================================
def score_ces(draft: dict) -> dict:
    body = draft["body"]
    title = draft["title"]
    full = title + "\n" + body

    scores = {}

    # 1. P(点赞) — 情绪共鸣 + 人设鲜明度
    emotional_words = [
        "感动", "开心", "幸福", "痛苦", "崩溃", "绝望", "惊喜", "治愈",
        "温暖", "心疼", "生气", "后悔", "害怕", "紧张", "激动",
        "爱", "恨", "喜欢", "讨厌",
    ]
    personal_markers = ["我", "我家", "我的", "我们"]
    emotional_count = sum(1 for w in emotional_words if w in body)
    personal_count = sum(1 for m in personal_markers if m in body)
    like_prob = min((emotional_count * 8 + personal_count * 5) / 100.0, 0.95)
    scores["p_like"] = round(like_prob * 100, 1)

    # 2. P(收藏) — 干货密度、可操作性
    save_signals = [
        "步骤", "方法", "教程", "技巧", "清单", "建议", "攻略", "指南",
        "如何", "怎么", "注意", "一定要", "千万别", "干货",
        "1.", "2.", "3.", "4.", "5.", "第一", "第二", "第三",
        "第 1 步", "第 2 步", "第 3 步", "第 4 步", "第 5 步",
        "✅", "→",
    ]
    save_count = sum(1 for s in save_signals if s in body)
    save_prob = min(save_count * 6 / 100.0, 0.90)
    scores["p_save"] = round(save_prob * 100, 1)

    # 3. P(评论) — 提问留白、争议性
    comment_signals = [
        "你们", "你呢", "怎么看", "觉得呢", "评论区", "留言", "分享",
        "有没有", "是不是", "同意的", "举手", "蹲一个",
        "？", "?",
    ]
    comment_count = sum(1 for s in comment_signals if s in body)
    comment_prob = min(comment_count * 8 / 100.0, 0.85)
    scores["p_comment"] = round(comment_prob * 100, 1)

    # 4. P(转发) — 利他性、社交货币
    share_signals = [
        "转发", "分享", "收藏", "推荐", "必看", "一定要看",
        "朋友", "家人", "打工人", "创业", "一人公司", "自由职业",
    ]
    share_count = sum(1 for s in share_signals if s in body)
    share_prob = min(share_count * 7 / 100.0, 0.80)
    scores["p_share"] = round(share_prob * 100, 1)

    # 5. P(关注) — 人设鲜明度、持续价值感
    follow_signals = [
        "我是", "关注我", "持续更新", "连载", "系列", "后续",
        "一人公司", "创业者", "成长", "陪跑", "社群",
    ]
    follow_count = sum(1 for s in follow_signals if s in full)
    follow_prob = min(follow_count * 6 / 100.0, 0.75)
    scores["p_follow"] = round(follow_prob * 100, 1)

    ces_score = sum(
        scores[f"p_{k}"] / 100.0 * CES_WEIGHTS[k]
        for k in CES_WEIGHTS
    )
    max_ces = sum(CES_WEIGHTS.values())
    ces_normalized = (ces_score / max_ces) * 100

    return {
        "ces_score": round(ces_score, 2),
        "ces_normalized": round(ces_normalized, 1),
        "details": {k: round(v, 1) for k, v in scores.items()},
    }


# ============================================================
# SEO 优化评分
# ============================================================
def score_seo(draft: dict) -> dict:
    body = draft["body"]
    title = draft["title"]
    tags = draft["tags"]
    full = (title + " " + body + " " + " ".join(tags)).lower()

    scores = {}

    # 1. 关键词密度
    title_words = [w for w in re.findall(r"[一-鿿\w]+", title) if len(w) >= 2]
    title_word_set = set(title_words)
    body_word_set = set(re.findall(r"[一-鿿\w]+", body))

    keyword_overlap = title_word_set & body_word_set
    keyword_coverage = len(keyword_overlap) / max(len(title_word_set), 1)
    scores["keyword_coverage"] = round(keyword_coverage * 100, 1)

    # 2. 标签质量
    tag_count = len(tags)
    if 5 <= tag_count <= 10:
        scores["tag_quality"] = min(tag_count / 10.0 * 100, 100)
    elif tag_count < 5:
        scores["tag_quality"] = tag_count / 5.0 * 60
    else:
        scores["tag_quality"] = max(100 - (tag_count - 10) * 5, 50)

    # 3. 搜索意图匹配
    search_intent_patterns = [
        r"怎么.*", r"如何.*", r"什么.*", r"为什么.*",
        r".*教程.*", r".*攻略.*", r".*测评.*", r".*对比.*",
        r".*推荐.*", r".*方法.*", r".*技巧.*",
    ]
    intent_matches = sum(1 for p in search_intent_patterns if re.search(p, full))
    scores["search_intent"] = min(intent_matches * 25, 100)

    # 4. 长尾关键词覆盖
    current_year = str(datetime.now().year)
    longtail_signals = [
        "新手", "入门", "小白", "零基础", "保姆级", "详细",
        current_year, "最新", "实测", "踩坑", "避雷",
    ]
    longtail_count = sum(1 for s in longtail_signals if s in full)
    scores["longtail_coverage"] = min(longtail_count * 20, 100)

    weights = {
        "keyword_coverage": 0.30,
        "tag_quality": 0.25,
        "search_intent": 0.25,
        "longtail_coverage": 0.20,
    }
    seo_score = sum(scores[k] * w for k, w in weights.items())

    return {
        "seo_score": round(seo_score, 1),
        "details": {k: round(v, 1) for k, v in scores.items()},
    }


# ============================================================
# 历史表现对照
# ============================================================
def score_against_history(draft: dict, history: dict) -> dict:
    articles = history.get("articles", [])
    if not articles:
        return {
            "history_score": 50,
            "details": {},
            "insights": ["尚无历史数据，跳过对照分析"],
        }

    articles_with_stats = [a for a in articles if a.get("stats", {}).get("views", 0) > 0]
    if not articles_with_stats:
        return {
            "history_score": 50,
            "details": {},
            "insights": ["历史笔记尚无数据，发布后记得记录数据用于下次优化"],
        }

    def _engagement_rate(a):
        stats = a.get("stats", {})
        views = stats.get("views", 1)
        return (stats.get("likes", 0) + stats.get("saves", 0) + stats.get("comments", 0)) / views

    articles_with_stats.sort(key=_engagement_rate, reverse=True)
    top_n = max(1, len(articles_with_stats) // 3)
    top_performers = articles_with_stats[:top_n]

    insights = []
    score = 50
    bonuses = []

    top_titles = [a.get("title", "") for a in top_performers]
    current_title = draft["title"]

    for tt in top_titles:
        if len(tt) > 3 and tt[:4] in current_title:
            bonuses.append(5)
            insights.append(f"标题开头 \"{tt[:4]}...\" 是高表现模式")
            break

    topic_keywords = {
        "宠物健康": ["猫", "狗", "过敏", "生病", "健康", "疫苗", "驱虫"],
        "AI 创业": ["AI", "创业", "一人公司", "副业", "工具"],
        "活动招募": ["活动", "招募", "报名", "参加", "名额"],
        "知识科普": ["科普", "知识", "教程", "攻略", "测评"],
        "个人故事": ["我", "经历", "故事", "感受", "成长"],
    }

    current_text = draft["title"] + " " + draft["body"]

    for topic, keywords in topic_keywords.items():
        topic_match = sum(1 for k in keywords if k in current_text)
        if topic_match >= 2:
            top_topics = []
            for a in top_performers:
                a_text = a.get("title", "") + " " + a.get("body", "")
                if any(k in a_text for k in keywords):
                    top_topics.append(topic)

            if topic in top_topics:
                bonuses.append(8)
                insights.append(f"选题「{topic}」是你的高表现赛道，历史互动率好")
            break

    avg_body_len = sum(len(a.get("body", "")) for a in top_performers) / len(top_performers)
    current_body_len = len(draft["body"])
    if 0.7 * avg_body_len <= current_body_len <= 1.3 * avg_body_len:
        bonuses.append(5)
        insights.append(f"正文长度 ({current_body_len}字) 与高表现笔记均值 ({int(avg_body_len)}字) 接近")

    top_tags = set()
    for a in top_performers:
        for t in a.get("tags", []):
            top_tags.add(t)

    current_tags = set(draft["tags"])
    tag_reuse = len(current_tags & top_tags) / max(len(current_tags), 1)
    if tag_reuse > 0.3:
        bonuses.append(5)
        insights.append(f"{int(tag_reuse * 100)}% 的标签是高表现笔记用过的，有流量基础")

    score = min(score + sum(bonuses), 100)

    return {
        "history_score": round(score, 1),
        "details": {"top_performers_count": len(top_performers)},
        "insights": insights,
    }


# ============================================================
# 综合推荐分
# ============================================================
def compute_final_score(ctr: dict, ces: dict, seo: dict, history: dict) -> dict:
    weights = {
        "ctr": 0.30,
        "ces": 0.40,
        "seo": 0.15,
        "history": 0.15,
    }

    final = (
        ctr["ctr_score"] * weights["ctr"]
        + ces["ces_normalized"] * weights["ces"]
        + seo["seo_score"] * weights["seo"]
        + history["history_score"] * weights["history"]
    )

    if final >= 80:
        level = "S"
        desc = "强烈推荐发布，各项指标优秀"
    elif final >= 65:
        level = "A"
        desc = "可以发布，有少量优化空间"
    elif final >= 50:
        level = "B"
        desc = "建议优化后再发布"
    elif final >= 40:
        level = "C"
        desc = "存在明显问题，需要优化"
    else:
        level = "D"
        desc = "问题严重，建议重写"

    return {
        "final_score": round(final, 1),
        "level": level,
        "description": desc,
        "weights": weights,
    }


# ============================================================
# 输出报告
# ============================================================
def print_report(draft: dict, scores: dict, verbose: bool = False):
    ctr = scores["ctr"]
    ces = scores["ces"]
    seo = scores["seo"]
    history = scores["history"]
    final = scores["final"]

    print("\n" + "=" * 60)
    print("📊 小红书算法推荐分优化报告")
    print("=" * 60)
    print(f"\n  标题: {draft['title']}")
    tag_chars = len(" ".join("#" + t for t in draft["tags"]))
    total_chars = len(draft["body"]) + tag_chars
    print(f"  正文字数: {len(draft['body'])}（含标签共 {total_chars} / 1000 字）")
    print(f"  标签数: {len(draft['tags'])}")

    print(f"\n{'─' * 60}")
    print(f"  综合推荐分: {final['final_score']} / 100  [{final['level']}]")
    print(f"  {final['description']}")
    print(f"{'─' * 60}")

    print(f"\n  📌 CTR 预测（点击率）: {ctr['ctr_score']} / 100")
    for k, v in ctr["details"].items():
        label = {"title_length": "标题长度", "emotional_hook": "情绪钩子",
                 "question_format": "疑问句式", "number_anchor": "数字锚点",
                 "content_hook": "内容钩子"}.get(k, k)
        bar = "█" * int(v / 5) + "░" * (20 - int(v / 5))
        print(f"    {label:8s} {bar} {v:5.1f}")

    print(f"\n  💡 CES 预估（互动分发）: {ces['ces_normalized']} / 100  (加权分 {ces['ces_score']})")
    for k, v in ces["details"].items():
        label = {"p_like": "P(点赞)", "p_save": "P(收藏)",
                 "p_comment": "P(评论)", "p_share": "P(转发)",
                 "p_follow": "P(关注)"}.get(k, k)
        bar = "█" * int(v / 5) + "░" * (20 - int(v / 5))
        print(f"    {label:10s} {bar} {v:5.1f}%")

    print(f"\n  🔍 SEO 优化（搜索可见性）: {seo['seo_score']} / 100")
    for k, v in seo["details"].items():
        label = {"keyword_coverage": "关键词覆盖", "tag_quality": "标签质量",
                 "search_intent": "搜索意图", "longtail_coverage": "长尾关键词"}.get(k, k)
        bar = "█" * int(v / 5) + "░" * (20 - int(v / 5))
        print(f"    {label:10s} {bar} {v:5.1f}")

    print(f"\n  📈 历史对照: {history['history_score']} / 100")
    if history.get("insights"):
        for insight in history["insights"]:
            print(f"    • {insight}")

    print(f"\n{'─' * 60}")
    print("  🎯 优化建议:")
    all_suggestions = []

    if ctr["ctr_score"] < 60:
        all_suggestions.append("标题情绪冲击力不够，建议加入感叹/悬念/反差词")
    if ces["ces_normalized"] < 55:
        low_ces = [k for k, v in ces["details"].items() if v < 40]
        if "p_save" in low_ces:
            all_suggestions.append("增加干货密度：补充步骤/清单/公式，提升收藏率")
        if "p_comment" in low_ces:
            all_suggestions.append("增加互动提问或争议性观点，提升评论率")
        if "p_share" in low_ces:
            all_suggestions.append("增加利他性内容（转发后对读者有社交价值），提升转发率")
        if "p_follow" in low_ces:
            all_suggestions.append("强化人设标识（我是谁/我在做什么），提升关注率")
    if seo["seo_score"] < 50:
        all_suggestions.append("补充高频搜索关键词，增加搜索长尾流量")
    if history["history_score"] < 50:
        all_suggestions.append("这篇与历史高表现笔记的模式差异较大，注意风险")

    if not all_suggestions:
        print("    ✅ 各项指标达标，无明显优化空间")
    else:
        for i, s in enumerate(all_suggestions, 1):
            print(f"    {i}. {s}")

    print(f"\n{'─' * 60}")


# ============================================================
# 主函数
# ============================================================
def main():
    parser = argparse.ArgumentParser(description="小红书算法推荐分优化器")
    parser.add_argument("file", help="文案文件路径")
    parser.add_argument("--verbose", "-v", action="store_true", help="输出详细日志（暂未启用）")
    args = parser.parse_args()

    draft = parse_draft(args.file)
    if not draft["title"]:
        print("❌ 无法解析文案文件，请确认格式正确")
        sys.exit(1)

    history = load_history()

    ctr = score_ctr(draft)
    ces = score_ces(draft)
    seo = score_seo(draft)
    history_score = score_against_history(draft, history)
    final = compute_final_score(ctr, ces, seo, history_score)

    scores = {"ctr": ctr, "ces": ces, "seo": seo, "history": history_score, "final": final}

    print_report(draft, scores, verbose=args.verbose)

    weak_points = []
    ctr_details = scores["ctr"]["details"]
    if ctr_details.get("emotional_hook", 100) < 50:
        weak_points.append("标题情绪钩子不足，需要增加冲击力/悬念感")
    if ctr_details.get("question_format", 100) < 60:
        weak_points.append("标题不是疑问句，可以考虑改成疑问句增加点击率")
    if ctr_details.get("content_hook", 100) < 50:
        weak_points.append("正文开头 3 行钩子不够强，需要更抓人")
    ces_details = scores["ces"]["details"]
    if ces_details.get("p_save", 0) < 40:
        weak_points.append("收藏概率偏低，增加干货密度（步骤/清单/公式）")
    if ces_details.get("p_comment", 0) < 35:
        weak_points.append("评论概率偏低，在结尾增加互动提问或争议性观点")
    if ces_details.get("p_share", 0) < 30:
        weak_points.append("转发概率偏低，增加利他性内容和社交货币感")
    if ces_details.get("p_follow", 0) < 30:
        weak_points.append("关注概率偏低，强化人设和持续价值感")
    seo_details = scores["seo"]["details"]
    if seo_details.get("search_intent", 0) < 50:
        weak_points.append("搜索意图关键词不足，补充高频搜索词")
    if seo_details.get("longtail_coverage", 0) < 40:
        weak_points.append("缺少长尾关键词（新手/零基础/避雷/实测等）")

    if weak_points:
        print(f"\n{'─' * 60}")
        print("  🎯 弱项清单（供 Claude Code 改写参考）:")
        for i, w in enumerate(weak_points, 1):
            print(f"    {i}. {w}")
        print(f"{'─' * 60}")
        print("  💡 如需优化：让 Claude Code 针对以上弱项改写文案")


if __name__ == "__main__":
    main()
