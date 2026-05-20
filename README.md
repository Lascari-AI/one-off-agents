# Life Agents

A collection of agent systems I've built and use in my own life.

Each agent is a self-contained folder you open with your coding agent of choice.
- Some agents are packaged for Claude Code; newer agents may include Codex-native `AGENTS.md` workflows.

The agent's local instructions, skills, commands, or workflows guide you through the task step by step.

Use more compute.

## Available Agents

| Agent | What It Does |
|-------|-------------|
| [tax-prep](tax-prep/) | Organize your self-employment finances for tax season |
| [password-organizer](password-organizer/) | Sort a 1Password export into separate vault-specific CSVs |
| [transition-to-mercury](transition-to-mercury/) | Find services charging old cards and build a billing-update checklist for a bank transition |

## Prerequisites

- A coding agent such as Codex or [Claude Code](https://docs.anthropic.com/en/docs/claude-code), depending on the agent folder

## Getting Started

```bash
git clone https://github.com/Lascari-AI/Life-Agents.git
cd life-agents
```

Then either open the agent folder you want to use:

```bash
cd tax-prep
claude
```

For Codex-native agents, open the folder in Codex and follow the local `AGENTS.md`.

For Claude-packaged agents, you can copy the `.claude/` folder from the agent into whatever directory you want to work from — no need to move your files in.

Each agent's README has detailed setup and usage instructions.

## Disclaimer

Life Agents is provided "as is" without warranty of any kind. Lascari AI and its contributors assume no responsibility or liability for any errors, omissions, or damages arising from the use of these agents. You use these tools entirely at your own risk. Always verify outputs independently and consult qualified professionals where appropriate.

## License

[MIT](LICENSE)
