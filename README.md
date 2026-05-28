# llm-council-review

A lightweight Codex skill for reviewing articles, WeChat drafts, Xiaohongshu notes, business proposals, and office documents with a small multi-model council.

The default role split is:

| Role | Suggested model |
|-|-|
| Chairman | Codex |
| Logic reviewer | Codex |
| Spread editor + marketing miner | GLM 5.1 |
| Fact checker | DeepSeek |
| Chinese reader representative | DeepSeek |

This repository does not include any API key, token, local database, or personal configuration.

## Install

Clone this repository and copy the folder into your Codex skills directory:

```powershell
git clone https://github.com/chengdana/llm-council-review-skill.git
Copy-Item -Recurse .\llm-council-review-skill "$env:USERPROFILE\.codex\skills\llm-council-review"
```

Restart Codex after installation.

## Configure API Keys

Copy the example env file:

```powershell
Copy-Item "$env:USERPROFILE\.codex\skills\llm-council-review\config\.env.example" "$env:USERPROFILE\.codex\skills\llm-council-review\config\.env"
```

Then edit `config\.env` and fill in your own keys:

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

The script calls Anthropic-compatible endpoints. If your provider uses another base URL or model name, replace the corresponding values.

## Check

```powershell
python "$env:USERPROFILE\.codex\skills\llm-council-review\scripts\council_review.py" --check
```

## Run

```powershell
python "$env:USERPROFILE\.codex\skills\llm-council-review\scripts\council_review.py" --input draft.md --output review.md
```

Do not send confidential customer data, private financial records, identity information, contracts, or internal secrets to external models.
