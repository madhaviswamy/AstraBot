# Security

AstraBot runs AI agents for other people on your server. Read this before you host it.

## How it works

Each Telegram user gets their own OpenCode container, called a sandbox. The bot creates and removes sandboxes through the Docker API, so the bot container is given the host's Docker socket.

## Known risks

The Docker socket gives whoever controls the bot container root access to the host. Run AstraBot on a machine that has nothing else on it.

Sandboxes share one Docker network and the OpenCode server inside each one has no password. An agent running in one sandbox can in principle reach another user's sandbox by its container name, which is built from their Telegram chat ID. Only host people who already trust each other until sandboxes get a network each.

Users' API keys are stored in plaintext in the SQLite database and passed to their sandbox as an environment variable. Users paste the key into the chat with `/provider`, and the bot does not delete that message. Tell users to create a key with a spend limit and to rotate it if they stop using the bot.

Agents run shell commands with internet access inside the sandbox.

## Limits that are in place

- At most `MAX_SANDBOXES` sandboxes run at once (default 5). Further users are asked to try again later.
- Each sandbox gets 512 MB of memory, one CPU and 256 processes, and cannot gain new privileges.
- Sandboxes with no activity are stopped after `CONTAINER_IDLE_TIMEOUT` minutes.

## Reporting a vulnerability

Please open a private security advisory on this repository instead of a public issue.
