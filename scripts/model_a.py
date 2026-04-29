#!/usr/bin/env python3
"""
Model A — 量化预评分引擎
基于小红书推荐算法研究的品类权重参数，适配小红书内容生成场景。

品类映射（自动识别，也可通过 config.yaml 的 account.niche 覆盖）：
  宠物/养猫/养狗 → pet
  AI/科技/创业   → tech
  美食/餐饮      → food
  穿搭/时尚      → fashion
  旅行/旅游      → travel
  其他           → lifestyle
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Optional

try:
    import yaml
except ImportError:
    yaml = None

SKILL_DIR = Path(__file__).parent.parent


def _load_niche() -> str:
    """从 config.yaml 读取用户配置的垂类，用于品类识别优先级"""
    if yaml is None:
        return ""
    config_path = SKILL_DIR / "config.yaml"
    if not config_path.exists():
        return ""
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        return cfg.get("account", {}).get("niche", "")
    except Exception:
        return ""


# ═══════════════════════════════════════════════════════════════
# 品类参数（基于小红书推荐算法研究数据）
# ═══════════════════════════════════════════════════════════════

MODEL_PARAMS: dict[str, dict] = {
    "food": {
        "weights": {"title_quality": 0.573, "content_quality": 0.132, "visual_quality": 0.086, "tag_strategy": 0.097, "engagement_potential": 0.111},
        "title_length": {"min": 11, "max": 19, "viral_avg": 18.3},
        "content_length": {"min": 105, "max": 342},
        "tag_count": {"min": 4, "max": 8, "best": 6},
        "image_count": {"min": 2, "max": 10},
        "baseline": {"avg_engagement": 33462, "median": 7333, "viral_threshold": 112965, "sample_size": 183},
    },
    "fashion": {
        "weights": {"title_quality": 0.395, "content_quality": 0.125, "visual_quality": 0.250, "tag_strategy": 0.058, "engagement_potential": 0.172},
        "title_length": {"min": 11, "max": 20, "viral_avg": 14.0},
        "content_length": {"min": 92, "max": 224},
        "tag_count": {"min": 4, "max": 8, "best": 6},
        "image_count": {"min": 2, "max": 10},
        "baseline": {"avg_engagement": 7507, "median": 2069, "viral_threshold": 18037, "sample_size": 278},
    },
    "tech": {
        "weights": {"title_quality": 0.411, "content_quality": 0.125, "visual_quality": 0.103, "tag_strategy": 0.095, "engagement_potential": 0.267},
        "title_length": {"min": 12, "max": 20, "viral_avg": 17.5},
        "content_length": {"min": 87, "max": 517},
        "tag_count": {"min": 4, "max": 8, "best": 6},
        "image_count": {"min": 1, "max": 6},
        "baseline": {"avg_engagement": 1275, "median": 175, "viral_threshold": 3325, "sample_size": 235},
    },
    "travel": {
        "weights": {"title_quality": 0.376, "content_quality": 0.050, "visual_quality": 0.120, "tag_strategy": 0.312, "engagement_potential": 0.142},
        "title_length": {"min": 11, "max": 20, "viral_avg": 14.3},
        "content_length": {"min": 123, "max": 737},
        "tag_count": {"min": 4, "max": 8, "best": 6},
        "image_count": {"min": 4, "max": 14},
        "baseline": {"avg_engagement": 16563, "median": 4538, "viral_threshold": 39426, "sample_size": 130},
    },
    "pet": {
        "weights": {"title_quality": 0.42, "content_quality": 0.18, "visual_quality": 0.08, "tag_strategy": 0.12, "engagement_potential": 0.20},
        "title_length": {"min": 10, "max": 20, "viral_avg": 15.5},
        "content_length": {"min": 200, "max": 600},
        "tag_count": {"min": 5, "max": 10, "best": 7},
        "image_count": {"min": 1, "max": 4},
        "baseline": {"avg_engagement": 5000, "median": 1200, "viral_threshold": 12000, "sample_size": 0},  # 估算值，暂无真实样本数据
    },
    "lifestyle": {
        "weights": {"title_quality": 0.407, "content_quality": 0.083, "visual_quality": 0.071, "tag_strategy": 0.277, "engagement_potential": 0.162},
        "title_length": {"min": 10, "max": 20, "viral_avg": 19.4},
        "content_length": {"min": 24, "max": 500},
        "tag_count": {"min": 4, "max": 8, "best": 6},
        "image_count": {"min": 1, "max": 8},
        "baseline": {"avg_engagement": 8038, "median": 773, "viral_threshold": 17097, "sample_size": 48},
    },
}

CATEGORY_CN = {
    "food": "美食", "fashion": "穿搭", "tech": "科技/创业",
    "travel": "旅游", "pet": "宠物", "lifestyle": "生活方式",
}

# 品类关键词（用于自动识别）
_CATEGORY_KEYWORDS = {
    "pet":     ["猫", "狗", "宠物", "粮", "过敏", "疫苗", "驱虫", "铲屎", "养猫", "养狗"],
    "tech":    ["ai", "人工智能", "大模型", "llm", "agent", "编程", "创业", "一人公司", "副业", "saas", "自由职业", "科技"],
    "food":    ["美食", "餐厅", "好吃", "食谱", "烹饪", "探店", "咖啡", "奶茶", "甜品"],
    "fashion": ["穿搭", "outfit", "ootd", "时尚", "衣服", "搭配", "好看", "显瘦"],
    "travel":  ["旅行", "旅游", "景点", "攻略", "自驾", "出行", "打卡", "民宿"],
}

# 品类 niche 关键词映射（用于 config.yaml 中的 niche 字段）
_NICHE_MAP = {
    "宠物": "pet", "猫": "pet", "狗": "pet",
    "ai": "tech", "AI": "tech", "科技": "tech", "创业": "tech", "编程": "tech",
    "美食": "food", "餐饮": "food", "烘焙": "food",
    "穿搭": "fashion", "时尚": "fashion",
    "旅行": "travel", "旅游": "travel",
}


def detect_category(title: str, content: str, tags: list[str] = None) -> str:
    """根据标题、正文、标签自动判断品类，优先参考 config.yaml 中的 niche"""
    # 优先用 config.yaml 中的 niche
    niche = _load_niche()
    if niche:
        for keyword, cat in _NICHE_MAP.items():
            if keyword.lower() in niche.lower():
                return cat

    text = (title + " " + content + " " + " ".join(tags or [])).lower()
    scores = {cat: sum(1 for kw in kws if kw.lower() in text)
              for cat, kws in _CATEGORY_KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] >= 2 else "lifestyle"


# ═══════════════════════════════════════════════════════════════
# 特征提取
# ═══════════════════════════════════════════════════════════════

def _detect_emoji(text: str) -> bool:
    return bool(re.search(
        r"[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF"
        r"\U0001F900-\U0001F9FF✂-➰✨\U0001F525\U0001F49A‼⭐]",
        text or "",
    ))


def _count_hooks(title: str) -> int:
    hooks = 0
    if re.search(r'\d+', title): hooks += 1
    if re.search(r'[！!？?]', title): hooks += 1
    if re.search(r'[｜|]', title): hooks += 1
    if re.search(r'[✨\U0001F525‼⭐\U0001F4AF]', title): hooks += 1
    if re.search(r'(必|绝了|太|超|巨|神仙|宝藏|救命)', title): hooks += 1
    return hooks


def _range_score(value: float, opt_min: float, opt_max: float, base: float = 80) -> float:
    if opt_min <= value <= opt_max:
        mid = (opt_min + opt_max) / 2
        half = (opt_max - opt_min) / 2 + 1
        return base + (100 - base) * (1 - abs(value - mid) / half)
    elif value < opt_min:
        return max(20, base * value / max(opt_min, 1))
    else:
        return max(40, base - (value - opt_max) * 2)


# ═══════════════════════════════════════════════════════════════
# Model A 预评分
# ═══════════════════════════════════════════════════════════════

def pre_score(title: str, content: str, category: str = "", tags: list[str] = None,
              image_count: int = 1) -> dict:
    """
    预评分 — 纯数学计算，<50ms，无 LLM 调用。
    返回各维度分数、总分、评级。
    """
    tags = tags or []
    if not category:
        category = detect_category(title, content, tags)

    p = MODEL_PARAMS.get(category, MODEL_PARAMS["lifestyle"])
    w = p["weights"]

    # 标题质量
    tl = p["title_length"]
    title_score = _range_score(len(title), tl["min"], tl["max"])
    title_score += (5 if re.search(r'\d+', title) else 0)
    title_score += min(_count_hooks(title), 3) * 3
    title_score += (2 if _detect_emoji(title + content) else 0)
    title_score = min(title_score, 100)

    # 内容质量
    cl = p["content_length"]
    content_score = min(_range_score(len(content), cl["min"], cl["max"], 85), 100)

    # 视觉质量（基于图片数量）
    ic = p["image_count"]
    visual_score = min(_range_score(image_count, ic["min"], ic["max"]), 100)

    # 标签策略
    tc = p["tag_count"]
    tag_score = max(0, 100 - abs(len(tags) - tc["best"]) * 10)

    # 互动潜力
    signals = 0
    if len(title) >= tl["min"]: signals += 25
    if re.search(r'\d+', title): signals += 15
    if _count_hooks(title) >= 2: signals += 20
    if tc["min"] <= len(tags) <= tc["max"]: signals += 20
    if ic["min"] <= image_count <= ic["max"]: signals += 20
    engagement_score = min(signals, 100)

    dims = {
        "title_quality": round(title_score, 1),
        "content_quality": round(content_score, 1),
        "visual_quality": round(visual_score, 1),
        "tag_strategy": round(tag_score, 1),
        "engagement_potential": round(engagement_score, 1),
    }

    total = min(round(sum(dims[k] * w[k] for k in w), 1), 100)

    bl = p["baseline"]
    if total >= 90:
        level = "S"
        level_desc = "前10%（爆款潜力）"
    elif total >= 75:
        level = "A"
        level_desc = "前25%（优质内容）"
    elif total >= 60:
        level = "B"
        level_desc = "中位水平"
    elif total >= 40:
        level = "C"
        level_desc = "低于中位，建议优化"
    else:
        level = "D"
        level_desc = "问题严重，建议重写"

    return {
        "total_score": total,
        "level": level,
        "level_desc": level_desc,
        "dimensions": dims,
        "weights": w,
        "baseline": bl,
        "category": category,
        "category_cn": CATEGORY_CN.get(category, category),
    }


# ═══════════════════════════════════════════════════════════════
# 数据驱动提示词注入
# ═══════════════════════════════════════════════════════════════

def build_data_prompt(agent_type: str, category: str = "") -> str:
    """为指定 Agent 和品类生成数据驱动的提示词片段"""
    if not category:
        category = "lifestyle"
    p = MODEL_PARAMS.get(category, MODEL_PARAMS["lifestyle"])
    w = p["weights"]
    bl = p["baseline"]
    cn = CATEGORY_CN.get(category, category)

    if agent_type == "content":
        return (
            f"\n\n## 数据研究基准（{cn}品类）\n"
            f"- 标题最优长度：{p['title_length']['min']}-{p['title_length']['max']}字（爆款平均{p['title_length']['viral_avg']}字）\n"
            f"- 正文最优长度：{p['content_length']['min']}-{p['content_length']['max']}字\n"
            f"- 标题质量权重：{w['title_quality']:.1%}\n"
            f"- 基线互动量：平均{bl['avg_engagement']:,}，中位数{bl['median']:,}，爆款线{bl['viral_threshold']:,}\n"
            f"请严格依据以上参数给出量化诊断。"
        )
    elif agent_type == "growth":
        return (
            f"\n\n## 数据研究基准（{cn}品类）\n"
            f"- 标签最优数量：{p['tag_count']['min']}-{p['tag_count']['max']}个（最佳{p['tag_count']['best']}个）\n"
            f"- 标签策略权重：{w['tag_strategy']:.1%}\n"
            f"- 互动潜力权重：{w['engagement_potential']:.1%}\n"
            f"- 基线：平均互动{bl['avg_engagement']:,}，爆款线{bl['viral_threshold']:,}\n"
            f"请基于以上数据给出增长策略。"
        )
    elif agent_type == "user_sim":
        return (
            f"\n\n## 用户画像数据（{cn}品类）\n"
            f"- 用户类型分布：种草型/经验型/调侃型/质疑型/求助型/路人型\n"
            f"生成评论时必须像真实小红书用户——口语化、带情绪、有人抬杠有人种草。禁止 AI 味。"
        )
    elif agent_type == "judge":
        w_str = "、".join(f"{k}({v:.1%})" for k, v in sorted(w.items(), key=lambda x: -x[1]))
        return (
            f"\n\n## 数据驱动评分标准（{cn}品类）\n"
            f"- 评分权重优先级：{w_str}\n"
            f"- 基线对比：平均互动{bl['avg_engagement']:,}，中位数{bl['median']:,}，爆款线{bl['viral_threshold']:,}\n"
            f"- 请严格按权重加权计算总分，并与基线对标。"
        )
    return ""
