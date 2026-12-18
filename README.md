# AstraBot

<p align="center">
  <strong>Your AI assistant. On Telegram. No install needed.</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MPL--2.0-blue.svg?style=for-the-badge" alt="MPL-2.0 License"></a>
</p>

AstraBot gives you a full AI assistant — coding, emails, research, planning, writing, brainstorming — right from Telegram. No apps to install, no accounts to create. Just open Telegram and start talking.

Powered by [OpenCode](https://opencode.ai). You bring your own LLM provider key or use the free OpenCode Zen tier.

---

## What you can do

| | |
|---|---|
| **Code** | Write, review, debug, refactor, explain |
| **Write** | Emails, docs, proposals, social posts |
| **Research** | Summarize, analyze, compare, explore |
| **Plan** | Sprints, itineraries, meal plans, workflows |
| **Brainstorm** | Ideas, names, strategies, solutions |
| **Learn** | Explain concepts, teach topics, answer questions |

Anything you'd ask an AI assistant, you can do from your phone.

---

## Quick Start

Talk to [@AstraBot](https://t.me/AstraBot) on Telegram.

- **`/start`** — welcome and onboarding
- **`/provider`** — configure your AI provider
- **`/new <title>`** — start a new conversation
- **`/sessions`** — list your conversations
- **`(any text)`** — send a prompt

---

## Running your own

The deploy workflow and `docker-compose.yml` show one way to run AstraBot on a single server. Read [SECURITY.md](SECURITY.md) first, because the bot needs access to the host's Docker socket and the per-user sandboxes are not isolated from each other yet.

---

## License

AstraBot is released under the [Mozilla Public License 2.0](LICENSE). Parts of it come from code originally released under the MIT License, whose notice is kept in [NOTICE](NOTICE).
