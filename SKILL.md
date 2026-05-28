---
name: llm-council-review
description: Use when reviewing articles, WeChat drafts, Xiaohongshu copy, business proposals, financial analysis notes, risk checklists, or source-material packages with a lightweight multi-model council. Codex acts as chairman and logic reviewer; GLM 5.1 acts as spread/editor reviewer; DeepSeek acts as fact checker and Chinese reader representative. Supports reusing local cc-switch provider keys or explicit env keys.
---

# LLM Council Review

## Purpose

Use this skill to run a small, practical model council for content and work documents.

This public version does not include any API key. After installation, copy `config/.env.example` to `config/.env` and fill in your own GLM and DeepSeek keys. Never commit `config/.env`.

Default role split:

| Role | Model | Responsibility |
|-|-|-|
| Chairman | Codex | Final synthesis, conflict resolution, priority ordering, accept/reject rationale, next action |
| Logic reviewer | Codex | Thesis, structure, evidence chain, novelty, clarity, prose quality, missing steps, over-broad claims |
| Spread editor + marketing miner | GLM 5.1 | Title, hook, audience pain/desire/objection, value proposition, WeChat/Xiaohongshu readability, reader pull, text density |
| Fact checker | DeepSeek | Core claims, evidence quality, missing sources, possible counterexamples, fallacies, overconfidence, release risk |
| Chinese reader representative | DeepSeek | Reader comprehension, reading burden, jargon, concrete usefulness, Chinese context |

Use this workflow for non-sensitive or desensitized material. Do not send customer data, confidential financial reports, private identity data, or internal secrets to external models.

## Workflow

1. Read the user's material or target document.
2. Do a Codex logic review first:
   - core thesis
   - strongest supporting points
   - novelty: whether there is a fresh frame, useful method, or concrete example
   - clarity/prose quality: whether the draft says one thing clearly enough
   - weak evidence or missing transitions
   - where the argument is too abstract
   - whether the article feels too dense or tiring to read
   - financial/office-work applicability
3. Run the external council script for GLM and DeepSeek:

```powershell
python "$env:USERPROFILE\.codex\skills\llm-council-review\scripts\council_review.py" --input <file.md> --output <review.md>
```

4. Combine Codex's logic review with external reviews.
5. Output a council report:
   - 总体结论
   - Codex 逻辑审稿
   - GLM 传播编辑与营销价值挖掘意见
   - DeepSeek 事实主张、证据风险与中文读者意见
   - 共识问题
   - 分歧与取舍
   - 采纳/驳回理由
   - 修改优先级清单
   - 可读性/密度检查
   - 可直接替换的标题/开头/段落建议

## Credential Resolution

The script tries credentials in this order:

1. Explicit env vars or `.env` values:
   - `GLM_ANTHROPIC_AUTH_TOKEN`
   - `DEEPSEEK_ANTHROPIC_AUTH_TOKEN`
2. Local cc-switch provider database/backups:
   - GLM provider name containing `glm`
   - DeepSeek provider name containing `deepseek`
3. Current Claude live settings for GLM if cc-switch has switched Claude to GLM.

Do not print API keys or tokens in logs.

## Manual Key Slots

If cc-switch credentials are unavailable, put these in the workspace `.env` or user environment:

```env
# Fill in your own GLM key.
GLM_ANTHROPIC_AUTH_TOKEN=
GLM_ANTHROPIC_BASE_URL=https://open.bigmodel.cn/api/anthropic
GLM_MODEL=glm-5.1

# Fill in your own DeepSeek key.
DEEPSEEK_ANTHROPIC_AUTH_TOKEN=
DEEPSEEK_ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic
DEEPSEEK_MODEL=DeepSeek-V4-Flash
```

`DeepSeek-V4-Flash` is the default because it is faster and stable for fact-check and reader-representative work. The script combines the two DeepSeek roles into one request to reduce latency, cost, and occasional empty responses. It also gives DeepSeek a larger minimum output budget because this Anthropic-compatible endpoint may return `thinking` blocks before normal text. Use a pro/reasoning model only when the user explicitly accepts slower reviews.

For full article reviews, keep external model comments concise. GLM and DeepSeek prompts intentionally limit output length so the final council report stays usable instead of becoming another long draft.

## Role Guidance

Spread editor + marketing miner should answer:

```text
目标读者是谁？
读者痛点、想要结果、主要疑虑分别是什么？
这篇内容的独特价值主张是什么？
哪些地方只是在讲功能，应该改成读者收益？
标题是否有点击动机？
开头是否能让普通读者进入？
段落是否适合手机阅读？
文字密度是否太高？哪里应该压缩成表格、清单或卡片？
哪里太像技术说明？
如何拆成公众号/小红书/视频号？
读者看完后下一步应该做什么？
```

Fact checker should answer:

```text
核心事实主张是什么？
每个关键主张的证据强度如何？
哪些句子需要来源？
有没有可能的反证、例外或相反情况？
哪里存在偷换概念、因果跳跃或过度外推？
哪些判断过度确定？
哪里可能混淆事实、推断和观点？
哪些金融场景表述需要加边界？
发布前风险等级是什么？
```

Chinese reader representative should answer:

```text
普通金融从业者能不能看懂？
读起来累不累？是否会导致“收藏但不读”？
读者今天能做什么？
哪些词太技术化？
哪些例子应该换成办公、方案、表格、风控、投研、内容生产场景？
小红书/公众号读者最可能收藏哪一段？
```

Codex logic reviewer should add a novelty/clarity/prose pass: whether the article has a useful new frame, whether one main point is clear, which parts feel repetitive, and which examples make the idea concrete.

Codex chairman should not blindly accept external model comments. Prefer concrete, useful, source-grounded suggestions and reject generic advice. The chairman must explain which suggestions are adopted, which are rejected, and why. For WeChat articles, the chairman must run a readability and density pass before final recommendations: identify long explanations, repeated setup, overly abstract sections, and places that should become tables, checklists, role cards, or shorter examples.

## Useful Commands

Check whether credentials are reachable:

```powershell
python "$env:USERPROFILE\.codex\skills\llm-council-review\scripts\council_review.py" --check
```

Run a review:

```powershell
python "$env:USERPROFILE\.codex\skills\llm-council-review\scripts\council_review.py" --input draft.md --output council-review.md
```

Run with a smaller maximum response:

```powershell
python "$env:USERPROFILE\.codex\skills\llm-council-review\scripts\council_review.py" --input draft.md --max-tokens 900
```
