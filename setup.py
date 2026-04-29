#!/usr/bin/env python3
"""
XHS发布 初始化配置向导

首次使用时运行此脚本，按提示填写账号信息和 API 配置。

Usage:
    python3 setup.py
"""

import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("❌ 需要安装 pyyaml：pip install pyyaml")
    sys.exit(1)

SKILL_DIR = Path(__file__).parent
CONFIG_PATH = SKILL_DIR / "config.yaml"

# 占位符标记（用于判断字段是否已填写）
PLACEHOLDERS = {
    "你的账号名", "你的内容垂类", "sk-...", "在这里填写强相关关键词",
    "在这里填写可跨界关键词", "例如：AI、创业、宠物", "例如：职场、互联网、消费",
}


def is_placeholder(value: str) -> bool:
    if not value or not isinstance(value, str):
        return True
    return value.strip() in PLACEHOLDERS or value.strip().startswith("sk-...")


def prompt(question: str, default: str = "", required: bool = True) -> str:
    """交互式输入，支持默认值"""
    hint = f" [{default}]" if default else ""
    while True:
        answer = input(f"{question}{hint}: ").strip()
        if not answer and default:
            return default
        if answer:
            return answer
        if not required:
            return ""
        print("  ⚠️  此项必填，请重新输入")


def prompt_list(question: str, example: str = "") -> list[str]:
    """输入逗号分隔的列表"""
    hint = f"\n  示例：{example}" if example else ""
    print(f"{question}{hint}")
    raw = input("  > ").strip()
    if not raw:
        return []
    return [item.strip() for item in raw.replace("，", ",").split(",") if item.strip()]


def prompt_multiline(question: str, example: str = "") -> str:
    """多行输入，空行结束"""
    print(f"{question}")
    if example:
        print(f"  示例：\n{example}")
    print("  （输入完成后按两次回车）")
    lines = []
    while True:
        line = input("  > ")
        if not line and lines:
            break
        if line:
            lines.append(line)
    return "\n".join(lines)


def check_existing_config() -> dict:
    """读取现有配置"""
    if not CONFIG_PATH.exists():
        return {}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def save_config(cfg: dict):
    """保存配置到 config.yaml"""
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.dump(cfg, f, allow_unicode=True, default_flow_style=False, sort_keys=False)


def section(title: str):
    print(f"\n{'─' * 50}")
    print(f"  {title}")
    print(f"{'─' * 50}")


def main():
    print("\n" + "=" * 50)
    print("  XHS发布 初始化配置向导")
    print("=" * 50)
    print("\n按提示填写配置，直接回车可跳过可选项。")
    print("配置完成后保存到 config.yaml，之后可随时修改。\n")

    existing = check_existing_config()

    # ── 账号设定 ──────────────────────────────────────
    section("第 1 步：账号设定")

    acc = existing.get("account", {})

    name = prompt(
        "账号名（显示在文案末尾）",
        default="" if is_placeholder(acc.get("name", "")) else acc.get("name", ""),
    )

    print("\n人设描述（你是谁、内容风格、目标读者）")
    print("  参考 templates/account-persona.md 中的示例")
    existing_persona = acc.get("persona", "")
    if existing_persona and not is_placeholder(existing_persona):
        print(f"  当前值：{existing_persona[:50]}...")
        keep = input("  保留现有人设？[Y/n]: ").strip().lower()
        persona = existing_persona if keep != "n" else prompt_multiline("重新输入人设")
    else:
        persona = prompt_multiline(
            "人设描述",
            example="  我是一名独立开发者，分享 AI 工具和效率方法。\n  风格：口语化，真实，不卖课。\n  读者：想用 AI 提效的打工人。"
        )

    niche = prompt(
        "内容垂类（如：AI工具 / 宠物 / 美食 / 穿搭）",
        default="" if is_placeholder(acc.get("niche", "")) else acc.get("niche", ""),
    )

    publish_time = prompt(
        "惯用发布时间（如：13:30）",
        default=acc.get("publish_time", "13:30") if not is_placeholder(acc.get("publish_time", "")) else "13:30",
    )

    # ── 文字生成 AI ───────────────────────────────────
    section("第 2 步：文字生成 AI 配置")
    print("  支持任何 OpenAI 兼容接口（OpenAI / Claude / 通义千问 / 月之暗面等）\n")

    ai = existing.get("ai", {})

    ai_base_url = prompt(
        "API 地址（末尾不加 /）",
        default=ai.get("base_url", "https://api.openai.com") if not is_placeholder(ai.get("base_url", "")) else "https://api.openai.com",
    )

    ai_api_key = prompt(
        "API Key",
        default="" if is_placeholder(ai.get("api_key", "")) else ai.get("api_key", ""),
    )

    ai_model = prompt(
        "模型名称（如：gpt-4o / claude-sonnet-4-6 / qwen-max）",
        default=ai.get("model", "gpt-4o") if not is_placeholder(ai.get("model", "")) else "gpt-4o",
    )

    # ── 图片生成 AI ───────────────────────────────────
    section("第 3 步：图片生成 AI 配置（用于封面图，可选）")
    print("  支持 DALL-E / 豆包 / 其他 OpenAI 兼容图片接口")
    print("  如果暂时不需要生成封面图，可以直接回车跳过\n")

    img = existing.get("image", {})

    use_same_ai = input("  图片 API 与文字 API 相同？[Y/n]: ").strip().lower()
    if use_same_ai != "n":
        img_base_url = ai_base_url
        img_api_key = ai_api_key
    else:
        img_base_url = prompt(
            "图片 API 地址",
            default=img.get("base_url", ai_base_url),
        )
        img_api_key = prompt(
            "图片 API Key",
            default="" if is_placeholder(img.get("api_key", "")) else img.get("api_key", ""),
        )

    img_model = prompt(
        "图片模型（如：dall-e-3 / doubao-seedream-5-0-260128）",
        default=img.get("model", "dall-e-3") if not is_placeholder(img.get("model", "")) else "dall-e-3",
    )

    print("\n  底图路径（图生图模式，保持人物一致性）")
    print("  将底图放到 底图/ 目录，填写相对路径，如：底图/base.jpg")
    print("  留空则使用文生图模式")
    existing_base_image = img.get("base_image", "")
    base_image = input(f"  底图路径 [{existing_base_image or '留空'}]: ").strip()
    if not base_image:
        base_image = existing_base_image or ""

    # ── 热点关键词 ────────────────────────────────────
    section("第 4 步：热点过滤关键词")
    print("  用于从热搜中筛选与你账号相关的话题\n")

    hotspot = existing.get("hotspot", {})

    primary_kws = prompt_list(
        "强相关关键词（直接命中你的垂类）",
        example=f"{niche}相关词，如：AI、创业、宠物",
    )
    if not primary_kws:
        primary_kws = [niche] if niche else ["AI", "创业"]

    secondary_kws = prompt_list(
        "可跨界关键词（能从你的视角解读的话题，可选）",
        example="职场、互联网、消费",
    )

    # ── 汇总写入 ──────────────────────────────────────
    cfg = {
        "account": {
            "name": name,
            "persona": persona,
            "niche": niche,
            "publish_time": publish_time,
        },
        "ai": {
            "base_url": ai_base_url,
            "api_key": ai_api_key,
            "model": ai_model,
        },
        "image": {
            "base_url": img_base_url,
            "api_key": img_api_key,
            "model": img_model,
            "base_image": base_image,
        },
        "hotspot": {
            "primary_keywords": primary_kws,
            "secondary_keywords": secondary_kws,
        },
    }

    print("\n" + "=" * 50)
    print("  配置预览")
    print("=" * 50)
    print(f"  账号名：{name}")
    print(f"  垂类：{niche}")
    print(f"  发布时间：{publish_time}")
    print(f"  AI 接口：{ai_base_url}  模型：{ai_model}")
    print(f"  图片模型：{img_model}  底图：{base_image or '文生图模式'}")
    print(f"  强相关关键词：{', '.join(primary_kws)}")
    if secondary_kws:
        print(f"  跨界关键词：{', '.join(secondary_kws)}")

    confirm = input("\n  确认保存？[Y/n]: ").strip().lower()
    if confirm == "n":
        print("  已取消，配置未保存。")
        sys.exit(0)

    save_config(cfg)

    # 创建工作目录
    for d in ["content", "hooks"]:
        (SKILL_DIR / d).mkdir(exist_ok=True)

    print(f"\n✅ 配置已保存到 {CONFIG_PATH}")
    print("\n接下来可以：")
    print("  1. 在 Claude Code 中输入 /hot 开始生成热点文案")
    print("  2. 或直接说「写一篇关于 XX 的小红书笔记」")
    print("\n如需修改配置，直接编辑 config.yaml 或重新运行 python3 setup.py\n")


if __name__ == "__main__":
    main()
