from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sqlite3
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


HOME = pathlib.Path.home()
SKILL_DIR = pathlib.Path(__file__).resolve().parents[1]
CONFIG_PATH = SKILL_DIR / "config" / "model_roles.json"


@dataclass
class Provider:
    name: str
    token: str
    base_url: str
    model: str
    source: str


def load_dotenv(path: pathlib.Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def load_local_env() -> None:
    for path in [
        pathlib.Path.cwd() / ".env",
        HOME / ".env",
        SKILL_DIR / "config" / ".env",
    ]:
        load_dotenv(path)


def anthropic_message(provider: Provider, system: str, user: str, max_tokens: int, timeout: int) -> str:
    url = provider.base_url.rstrip("/") + "/v1/messages"
    payload = {
        "model": provider.model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "x-api-key": provider.token,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="ignore"))
    texts: list[str] = []
    for item in data.get("content", []):
        if isinstance(item, dict) and item.get("type") == "text":
            texts.append(item.get("text", ""))
    return "\n".join(t for t in texts if t).strip()


def anthropic_message_with_retry(provider: Provider, system: str, user: str, max_tokens: int, timeout: int) -> str:
    for attempt in range(2):
        request_tokens = max_tokens
        if "deepseek" in provider.model.lower():
            request_tokens = max(request_tokens, 1600)
        if attempt:
            request_tokens = max(request_tokens * 2, 1600)
        response = anthropic_message(provider, system, user, request_tokens, timeout)
        if response:
            return response
        user = user + "\n\n上一次返回为空。请用中文输出具体意见，不要空回复。"
    return ""


def find_cc_switch_dbs() -> list[pathlib.Path]:
    roots = [
        HOME / ".cc-switch",
        HOME / "AppData" / "Roaming" / "com.ccswitch.desktop",
        HOME / "AppData" / "Local" / "com.ccswitch.desktop",
    ]
    dbs: list[pathlib.Path] = []
    for root in roots:
        if not root.exists():
            continue
        dbs.extend(root.rglob("*.db"))
    return sorted(dbs, key=lambda p: p.stat().st_mtime, reverse=True)


def provider_rows_from_db(path: pathlib.Path) -> list[dict[str, Any]]:
    try:
        con = sqlite3.connect(str(path))
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        tables = {row[0] for row in cur.execute("select name from sqlite_master where type='table'")}
        if "providers" not in tables:
            return []
        rows = [dict(row) for row in cur.execute("select * from providers")]
        con.close()
        return rows
    except Exception:
        return []


def parse_provider_config(row: dict[str, Any]) -> dict[str, str]:
    raw = row.get("settings_config") or "{}"
    try:
        cfg = json.loads(raw)
    except Exception:
        cfg = {}
    env = cfg.get("env", {}) if isinstance(cfg, dict) else {}
    return {str(k): str(v) for k, v in env.items() if v is not None}


def provider_from_cc_switch(kind: str, role_cfg: dict[str, Any]) -> Provider | None:
    needle = str(role_cfg.get("provider_name_contains", kind)).lower()
    for db in find_cc_switch_dbs():
        rows = provider_rows_from_db(db)
        matches = [r for r in rows if needle in str(r.get("name", "")).lower()]
        matches.sort(key=lambda r: (not bool(r.get("is_current")), str(r.get("name", ""))))
        for row in matches:
            env = parse_provider_config(row)
            token = env.get("ANTHROPIC_AUTH_TOKEN", "")
            base_url = env.get("ANTHROPIC_BASE_URL") or role_cfg.get("default_base_url", "")
            if kind == "deepseek":
                model = env.get("ANTHROPIC_DEFAULT_HAIKU_MODEL") or env.get("ANTHROPIC_MODEL")
            else:
                model = env.get("ANTHROPIC_MODEL") or env.get("ANTHROPIC_DEFAULT_OPUS_MODEL")
            model = model or role_cfg.get("default_model", "")
            if token and base_url and model:
                return Provider(str(row.get("name")), token, base_url, model, f"cc-switch:{db.name}")
    return None


def provider_from_claude_settings(kind: str, role_cfg: dict[str, Any]) -> Provider | None:
    if kind != "glm":
        return None
    path = HOME / ".claude" / "settings.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        env = data.get("env", {})
    except Exception:
        return None
    base_url = str(env.get("ANTHROPIC_BASE_URL", ""))
    model = str(env.get("ANTHROPIC_MODEL") or env.get("ANTHROPIC_DEFAULT_OPUS_MODEL") or "")
    token = str(env.get("ANTHROPIC_AUTH_TOKEN", ""))
    if token and base_url and model and ("bigmodel" in base_url or "glm" in model.lower()):
        return Provider("claude-live-glm", token, base_url, model, "claude-settings")
    return None


def resolve_provider(kind: str, cfg: dict[str, Any]) -> Provider | None:
    token = os.environ.get(str(cfg["env_token"]), "")
    base_url = os.environ.get(str(cfg["env_base_url"]), "") or str(cfg.get("default_base_url", ""))
    model = os.environ.get(str(cfg["env_model"]), "") or str(cfg.get("default_model", ""))
    if token and base_url and model:
        return Provider(kind, token, base_url, model, "env")
    return provider_from_cc_switch(kind, cfg) or provider_from_claude_settings(kind, cfg)


def build_prompts(text: str) -> dict[str, tuple[str, str]]:
    shared = (
        "你正在参与一个轻量多模型会审。请只基于用户给出的材料审阅，"
        "不要编造事实，不要输出空泛赞美，优先给可执行修改建议。"
    )
    spread_system = shared + (
        "你的角色是传播编辑兼营销价值挖掘员，关注公众号/小红书表达、标题、开头、节奏、"
        "目标读者、读者痛点、读者收益、传播钩子、收藏价值和阅读密度。"
    )
    spread_user = f"""请审阅下面的材料，并输出：
1. 目标读者画像：最该写给谁，不适合写给谁
2. 读者痛点、想要结果、主要疑虑：各 2-3 条
3. 独特价值主张：这篇内容凭什么值得读者点开/收藏
4. 功能描述 vs 读者收益：指出需要改写的地方，并给替换方向
5. 标题与开头钩子问题：哪里不够抓人，如何改
6. 文字密度和阅读负担判断：哪里会让读者累，应该压缩、删减、表格化或卡片化
7. 可以增强传播性的具体改法：公众号、小红书、视频号分别给建议
8. 可直接替换的标题 5 个
9. 可直接替换的开头 1 段
10. 读者看完后的下一步行动：给 2 个可执行动作

请控制在 1500 字以内，优先给能直接改稿的建议，避免铺垫和泛泛评价。

材料：
{text}
"""
    deepseek_system = shared + (
        "你的角色同时包含事实核查员和中文读者代表，先抽取关键事实主张并判断证据风险，"
        "再站在普通中文读者角度看是否好懂、可用、读起来累不累。"
    )
    deepseek_user = f"""请审阅下面的材料，并分成两个板块输出：

【事实核查员】
1. 核心事实主张：最多 5 条，并标注“事实/推断/观点”
2. 需要补来源或证据的说法：最多 3 条
3. 可能的反证、例外或相反情况：最多 3 条
4. 可能存在的逻辑谬误、因果跳跃或过度外推：最多 3 条
5. 金融或办公场景中需要加边界的表述：最多 3 条
6. 发布前风险等级：low/medium/high，并说明原因

【中文读者代表】
1. 普通读者最容易看懂的部分：最多 3 条
2. 普通读者最可能卡住的部分：最多 3 条
3. 阅读密度判断：是否文字太多、解释太长、会不会让读者“收藏但不读”，最多 3 条
4. 哪些词需要换成更口语的表达：最多 6 组替换
5. 读者今天可以照做的动作是否明确：给结论和 2 条改法
6. 更适合办公、方案、PPT、表格、风控、内容生产的小场景：最多 4 条

请控制在 1600 字以内，直接输出结论，不要长篇解释。

材料：
{text}
"""
    return {
        "GLM 传播编辑 + 营销价值挖掘员": (spread_system, spread_user),
        "DeepSeek 事实核查员 + 中文读者代表": (deepseek_system, deepseek_user),
    }


def check() -> int:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    load_local_env()
    for kind in ["glm", "deepseek"]:
        provider = resolve_provider(kind, cfg[kind])
        if provider:
            print(f"{kind}: found source={provider.source} name={provider.name} base={provider.base_url} model={provider.model}")
            try:
                text = anthropic_message_with_retry(provider, "只做连通性测试。", "请只回复 OK", 64, 45)
                if text:
                    print(f"{kind}: ok response={text[:80]}")
                else:
                    print(f"{kind}: empty_response")
            except Exception as exc:
                print(f"{kind}: request_failed {type(exc).__name__}: {str(exc)[:180]}")
        else:
            print(f"{kind}: missing")
    return 0


def run_review(args: argparse.Namespace) -> int:
    load_local_env()
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    glm = resolve_provider("glm", cfg["glm"])
    deepseek = resolve_provider("deepseek", cfg["deepseek"])
    if not glm:
        raise SystemExit("GLM credentials not found. Fill GLM_ANTHROPIC_AUTH_TOKEN or configure cc-switch.")
    if not deepseek:
        raise SystemExit("DeepSeek credentials not found. Fill DEEPSEEK_ANTHROPIC_AUTH_TOKEN or configure cc-switch.")

    text = pathlib.Path(args.input).read_text(encoding="utf-8")
    prompts = build_prompts(text)
    sections: list[tuple[str, str]] = []
    providers = {
        "GLM 传播编辑 + 营销价值挖掘员": glm,
        "DeepSeek 事实核查员 + 中文读者代表": deepseek,
    }
    for title, (system, user) in prompts.items():
        provider = providers[title]
        try:
            response = anthropic_message_with_retry(provider, system, user, args.max_tokens, args.timeout)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")[:300]
            response = f"[请求失败 HTTP {exc.code}] {body}"
        except Exception as exc:
            response = f"[请求失败 {type(exc).__name__}] {str(exc)[:300]}"
        sections.append((title, response or "[空响应]"))

    output = [
        "# 多模型会审外部意见",
        "",
        f"- GLM: {glm.name} / {glm.model} / {glm.source}",
        f"- DeepSeek: {deepseek.name} / {deepseek.model} / {deepseek.source}",
        "",
        "> Codex 仍需补充逻辑审稿和主席汇总。本文件只包含外部模型意见。",
        "",
    ]
    for title, body in sections:
        output.extend([f"## {title}", "", body.strip(), ""])

    if args.output:
        pathlib.Path(args.output).write_text("\n".join(output), encoding="utf-8")
        print(args.output)
    else:
        print("\n".join(output))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--input")
    parser.add_argument("--output")
    parser.add_argument("--max-tokens", type=int, default=1200)
    parser.add_argument("--timeout", type=int, default=90)
    args = parser.parse_args()
    if args.check:
        return check()
    if not args.input:
        parser.error("--input is required unless --check is used")
    return run_review(args)


if __name__ == "__main__":
    raise SystemExit(main())
