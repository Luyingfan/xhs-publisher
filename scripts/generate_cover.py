#!/usr/bin/env python3
"""
小红书封面图生成脚本
使用 config.yaml 中配置的图片模型生成封面图，支持文生图和图生图。

Usage:
    python3 scripts/generate_cover.py --prompt "大字标题 AI工具测评" --output cover.png
    python3 scripts/generate_cover.py --article content/final-20260409.md --output cover.png
    python3 scripts/generate_cover.py --image-to-image --image-file 底图/base.jpg --prompt "描述" --output cover.png
"""

import argparse
import base64
import os
import sys
from pathlib import Path

try:
    import requests
except ImportError:
    print("❌ 需要安装 requests: pip install requests")
    sys.exit(1)

try:
    import yaml
except ImportError:
    print("❌ 需要安装 pyyaml: pip install pyyaml")
    sys.exit(1)


SKILL_DIR = Path(__file__).parent.parent


def load_config() -> dict:
    """从 config.yaml 读取配置"""
    config_path = SKILL_DIR / "config.yaml"
    if not config_path.exists():
        print("❌ 未找到 config.yaml，请先复制并填写配置文件")
        sys.exit(1)
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    # 检查是否仍是占位符
    img_cfg = cfg.get("image", {})
    if not img_cfg.get("api_key") or img_cfg.get("api_key", "").startswith("sk-..."):
        print("❌ config.yaml 中 image.api_key 未填写，请先完成配置")
        sys.exit(1)
    return cfg


def encode_image_to_base64(image_path: str) -> str:
    """将图片文件编码为 base64，带 data:image/xxx;base64, 前缀"""
    with open(image_path, "rb") as f:
        base64_data = base64.b64encode(f.read()).decode("utf-8")
    ext = Path(image_path).suffix.lower().replace(".", "")
    if ext not in ["png", "jpg", "jpeg", "webp"]:
        ext = "png"
    return f"data:image/{ext};base64,{base64_data}"


def call_image_api(payload: dict, cfg: dict) -> bool:
    """调用图片生成 API"""
    img_cfg = cfg["image"]
    base_url = img_cfg["base_url"].rstrip("/")
    api_key = img_cfg["api_key"]
    output_path = payload.pop("_output_path")

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    print(f"🎨 正在生成封面图（模型：{payload.get('model', '未知')}）...")

    try:
        resp = requests.post(
            f"{base_url}/v1/images/generations",
            headers=headers,
            json=payload,
            timeout=120,
        )
        if resp.status_code != 200:
            print(f"❌ API 请求失败：{resp.status_code}")
            print(f"   {resp.text[:300]}")
            return False

        result = resp.json()

        # 解析响应：优先 URL，其次 base64
        for item in result.get("data", []):
            if "url" in item:
                r = requests.get(item["url"], timeout=30)
                if r.status_code == 200:
                    Path(output_path).write_bytes(r.content)
                    print(f"✅ 封面图已保存：{output_path}")
                    return True
            if "b64_json" in item:
                Path(output_path).write_bytes(base64.b64decode(item["b64_json"]))
                print(f"✅ 封面图已保存：{output_path}")
                return True

        print("⚠️ 无法解析 API 响应格式")
        return False

    except requests.exceptions.RequestException as e:
        print(f"❌ 网络错误：{e}")
        return False


def generate_text_to_image(prompt: str, output_path: str, cfg: dict) -> bool:
    """文生图"""
    img_cfg = cfg["image"]
    payload = {
        "model": img_cfg["model"],
        "prompt": prompt,
        "size": "1728x2304",   # 3:4 比例，与图生图模式一致
        "output_format": "png",
        "_output_path": output_path,
    }
    return call_image_api(payload, cfg)


def generate_image_to_image(image_ref: str, prompt: str, output_path: str, cfg: dict) -> bool:
    """图生图"""
    img_cfg = cfg["image"]
    payload = {
        "model": img_cfg["model"],
        "prompt": prompt,
        "image": image_ref,
        "size": "1728x2304",
        "output_format": "png",
        "_output_path": output_path,
    }
    return call_image_api(payload, cfg)


def extract_cover_prompt(content: str) -> tuple:
    """从文案中提取标题和封面描述"""
    lines = content.split("\n")
    title = ""
    image_prompt = ""
    in_image_section = False
    cover_line_next = False

    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("## 标题") and i + 1 < len(lines):
            title = lines[i + 1].strip()

        if "## 配图建议" in stripped:
            in_image_section = True
            continue

        if in_image_section:
            # 封面描述在同一行：**封面**：描述文字
            if "**封面**" in stripped:
                after = stripped.split("**封面**")[-1].strip(":：").strip()
                if after:
                    image_prompt = after
                    break
                else:
                    # 描述在下一行
                    cover_line_next = True
                    continue
            if cover_line_next and stripped:
                # 先排除章节标题行
                if stripped.startswith("**") and stripped.endswith("**") and len(stripped) > 4:
                    break
                image_prompt = stripped
                break
            # 遇到下一个 ** 章节标题，停止
            if stripped.startswith("**") and stripped.endswith("**") and len(stripped) > 4:
                break

    if not image_prompt:
        image_prompt = title
    return title, image_prompt


def main():
    parser = argparse.ArgumentParser(description="小红书封面图生成")
    parser.add_argument("--prompt", "-p", type=str, help="图片描述提示词")
    parser.add_argument("--article", "-a", type=str, help="从文案文件提取提示词")
    parser.add_argument("--output", "-o", type=str, default="cover.png", help="输出文件路径")
    parser.add_argument("--image-to-image", "-i2i", action="store_true", help="启用图生图模式")
    parser.add_argument("--image-url", "-u", type=str, help="图生图底图 URL")
    parser.add_argument("--image-file", "-f", type=str, help="图生图底图本地文件路径")
    args = parser.parse_args()

    cfg = load_config()
    img_cfg = cfg.get("image", {})

    # 确保输出为 png
    output = args.output if args.output.endswith(".png") else args.output.rsplit(".", 1)[0] + ".png"

    # 图生图模式
    if args.image_to_image:
        # 优先命令行参数，其次 config.yaml 中的 base_image
        image_ref = None
        if args.image_url:
            image_ref = args.image_url
        elif args.image_file:
            if not os.path.exists(args.image_file):
                print(f"❌ 底图文件不存在：{args.image_file}")
                sys.exit(1)
            image_ref = encode_image_to_base64(args.image_file)
        elif img_cfg.get("base_image"):
            base_img = SKILL_DIR / img_cfg["base_image"]
            if not base_img.exists():
                print(f"❌ config.yaml 中的底图不存在：{base_img}")
                sys.exit(1)
            image_ref = encode_image_to_base64(str(base_img))

        if not image_ref:
            print("❌ 图生图模式需要底图：--image-url / --image-file 或在 config.yaml 中设置 image.base_image")
            sys.exit(1)
        if not args.prompt:
            print("❌ 图生图模式需要 --prompt")
            sys.exit(1)

        success = generate_image_to_image(image_ref, args.prompt, output, cfg)
        sys.exit(0 if success else 1)

    # 文生图模式
    if args.article:
        content = Path(args.article).read_text(encoding="utf-8")
        title, image_prompt = extract_cover_prompt(content)
        print(f"📝 文案标题：{title}")
        print(f"🎨 生图提示：{image_prompt}")
    elif args.prompt:
        image_prompt = args.prompt
    else:
        print("❌ 需要指定 --prompt 或 --article")
        sys.exit(1)

    success = generate_text_to_image(image_prompt, output, cfg)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
