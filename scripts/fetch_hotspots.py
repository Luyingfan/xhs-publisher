#!/usr/bin/env python3
"""
Fetch trending topics from multiple Chinese platforms.

Sources (all attempted in parallel, results merged and deduplicated):
  1. Weibo hot search (weibo.com/ajax/side/hotSearch)
  2. Toutiao hot board (toutiao.com/hot-event/hot-board)
  3. Baidu hot search (top.baidu.com/api/board)

Usage:
    python3 fetch_hotspots.py --limit 20
    python3 fetch_hotspots.py --limit 20 --no-filter
"""

import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

try:
    import yaml
except ImportError:
    yaml = None

SKILL_DIR = Path(__file__).parent.parent
TIMEOUT = 10
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
}


def _load_keywords() -> tuple[list[str], list[str]]:
    """从 config.yaml 读取热点过滤关键词"""
    if yaml is None:
        return [], []
    config_path = SKILL_DIR / "config.yaml"
    if not config_path.exists():
        return [], []
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        hotspot = cfg.get("hotspot", {})
        primary = hotspot.get("primary_keywords", []) or []
        secondary = hotspot.get("secondary_keywords", []) or []
        return [str(k) for k in primary], [str(k) for k in secondary]
    except Exception:
        return [], []


# 默认关键词（config.yaml 未配置时的兜底）
_DEFAULT_PRIMARY = [
    "AI", "人工智能", "大模型", "创业", "副业", "效率工具",
    "宠物", "猫", "狗", "美食", "穿搭", "旅行",
]
_DEFAULT_SECONDARY = [
    "职场", "互联网", "科技", "消费", "健康", "教育",
]


def fetch_weibo() -> list[dict]:
    """Fetch Weibo hot search."""
    try:
        resp = requests.get(
            "https://weibo.com/ajax/side/hotSearch",
            headers={**HEADERS, "Referer": "https://weibo.com/"},
            timeout=TIMEOUT,
        )
        data = resp.json()
        items = []
        for entry in data.get("data", {}).get("realtime", []):
            note = entry.get("note", "")
            if not note:
                continue
            items.append({
                "title": note,
                "source": "微博",
                "hot": entry.get("num", 0),
                "url": f"https://s.weibo.com/weibo?q=%23{note}%23",
                "description": entry.get("label_name", ""),
            })
        return items
    except Exception as e:
        print(f"[warn] weibo failed: {e}", file=sys.stderr)
        return []


def fetch_toutiao() -> list[dict]:
    """Fetch Toutiao hot board."""
    try:
        resp = requests.get(
            "https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc",
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        data = resp.json()
        items = []
        for entry in data.get("data", []):
            title = entry.get("Title", "")
            if not title:
                continue
            items.append({
                "title": title,
                "source": "今日头条",
                "hot": int(entry.get("HotValue", 0) or 0),
                "url": entry.get("Url", ""),
                "description": "",
            })
        return items
    except Exception as e:
        print(f"[warn] toutiao failed: {e}", file=sys.stderr)
        return []


def fetch_baidu() -> list[dict]:
    """Fetch Baidu hot search."""
    try:
        resp = requests.get(
            "https://top.baidu.com/api/board?platform=wise&tab=realtime",
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        data = resp.json()
        items = []
        # Baidu nests items inside cards[0].content[0].content
        for card in data.get("data", {}).get("cards", []):
            top_content = card.get("content", [])
            if not top_content:
                continue
            entries = top_content[0].get("content", []) if isinstance(top_content[0], dict) else top_content
            for entry in entries:
                word = entry.get("word", "")
                if not word:
                    continue
                items.append({
                    "title": word,
                    "source": "百度",
                    "hot": int(entry.get("hotScore", 0) or 0),
                    "url": entry.get("url", ""),
                    "description": "",
                })
        return items
    except Exception as e:
        print(f"[warn] baidu failed: {e}", file=sys.stderr)
        return []


def deduplicate(items: list[dict]) -> list[dict]:
    """Remove duplicates by exact title match."""
    seen = set()
    result = []
    for item in items:
        title = item["title"].strip()
        if title and title not in seen:
            seen.add(title)
            result.append(item)
    return result


def score_vertical_relevance(title: str, description: str = "",
                              primary: list[str] = None, secondary: list[str] = None) -> tuple[int, str]:
    """
    Score how well a topic matches the user's vertical keywords from config.yaml.

    Returns: (score 0-100, relevance_level)
    - 75-100: 强相关（第一梯队关键词命中）
    - 50-74: 可跨界（第二梯队关键词命中）
    - 20-49: 弱相关
    - 0-19: 无关
    """
    if primary is None:
        primary = _DEFAULT_PRIMARY
    if secondary is None:
        secondary = _DEFAULT_SECONDARY

    text = (title + " " + description).lower()

    primary_matches = sum(1 for kw in primary if kw.lower() in text)
    if primary_matches >= 2:
        return 90 + min(primary_matches * 2, 10), "强相关"
    elif primary_matches == 1:
        return 75, "强相关"

    secondary_matches = sum(1 for kw in secondary if kw.lower() in text)
    if secondary_matches >= 2:
        return 70 + min(secondary_matches * 3, 9), "可跨界"
    elif secondary_matches == 1:
        return 65, "可跨界"

    entrepreneur_angles = ["创业", "生意", "机会", "行业", "趋势", "市场", "人群", "需求"]
    angle_matches = sum(1 for kw in entrepreneur_angles if kw in text)
    if angle_matches >= 1:
        return 35 + angle_matches * 5, "弱相关"

    return 15, "无关"


def main():
    parser = argparse.ArgumentParser(description="Fetch trending topics")
    parser.add_argument("--limit", type=int, default=20, help="Max items to return")
    parser.add_argument("--no-filter", action="store_true", help="Disable vertical filtering")
    parser.add_argument("--interactive", action="store_true", help="Interactive mode (same as default, kept for compatibility)")
    args = parser.parse_args()

    # 从 config.yaml 加载关键词
    primary_kws, secondary_kws = _load_keywords()
    if not primary_kws:
        primary_kws = _DEFAULT_PRIMARY
    if not secondary_kws:
        secondary_kws = _DEFAULT_SECONDARY

    all_items = []
    sources_ok = []
    sources_fail = []

    for name, fetcher in [("weibo", fetch_weibo), ("toutiao", fetch_toutiao), ("baidu", fetch_baidu)]:
        items = fetcher()
        if items:
            sources_ok.append(name)
            all_items.extend(items)
        else:
            sources_fail.append(name)

    all_items = deduplicate(all_items)

    for item in all_items:
        score, level = score_vertical_relevance(
            item.get("title", ""), item.get("description", ""),
            primary=primary_kws, secondary=secondary_kws,
        )
        item["vertical_score"] = score
        item["vertical_level"] = level

    if not args.no_filter:
        all_items = [item for item in all_items if item["vertical_score"] >= 30]

    by_source: dict[str, list[dict]] = {}
    for item in all_items:
        by_source.setdefault(item["source"], []).append(item)

    for source, items in by_source.items():
        items.sort(key=lambda x: int(x.get("hot", 0) or 0), reverse=True)
        n = len(items)
        for rank, item in enumerate(items):
            item["hot_normalized"] = round(100 * (n - rank) / n, 1) if n > 0 else 0

    for item in all_items:
        item["combined_score"] = item.get("hot_normalized", 0) * 0.4 + item["vertical_score"] * 0.6

    all_items.sort(key=lambda x: x.get("combined_score", 0), reverse=True)
    all_items = all_items[:args.limit]

    tz = timezone(timedelta(hours=8))
    output = {
        "timestamp": datetime.now(tz).isoformat(),
        "sources": sources_ok,
        "sources_failed": sources_fail,
        "count": len(all_items),
        "items": all_items,
        "filter_applied": not args.no_filter,
    }

    if not all_items:
        output["error"] = "All sources failed or all topics filtered out. Try --no-filter or check config.yaml hotspot keywords."
        output["hint"] = "今天热点跟你的领域匹配度不高，建议：1. 用 --no-filter 看全部 2. 自己给选题 3. 等明天新热点"

    json.dump(output, sys.stdout, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
