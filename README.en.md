![1C Agent Toolkit](docs/assets/banner.svg)

# 1C Agent Toolkit

[Русский](README.md) · [English](README.en.md) · [Setup](docs/start.md) · [Skills](docs/catalog.md) · [Contribute](CONTRIBUTING.md)

[![Alpha](https://img.shields.io/badge/candidate-v0.9.0--alpha.1-305ba0)](https://github.com/davins526/1c-agent-toolkit/tree/feature/independent-benchmark)
[![CI](https://github.com/davins526/1c-agent-toolkit/actions/workflows/ci.yml/badge.svg?branch=feature%2Findependent-benchmark)](https://github.com/davins526/1c-agent-toolkit/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/toolkit-MIT-08796c)](LICENSE)
![Windows and Linux](https://img.shields.io/badge/Windows%20%7C%20Linux-Python%203.11%2B-334155)
[![81 skills](https://img.shields.io/badge/skills-81-08796c)](docs/catalog.md)

An open-source toolkit for AI-assisted **1C:Enterprise** development. Give your coding agent skills to inspect XML configuration exports, edit forms and validate extensions. Optionally connect Model Context Protocol (MCP) to run queries and BSL in an isolated test database.

- **Selective installation** · Install one skill, a role profile or all 81 skills.
- **Change review** · Preview operations, verify hashes and protect local edits.
- **File-based workflows** · After fetching dependencies, XML analysis requires no database connection.

### Independent evaluation

Use the [reviewer guide](docs/independent.md) to prepare an input-only archive, check evidence for seven applied tasks and compare three paired runs. Independent results are pending.

### Task recovery and debugging

Use `task brief` to recover open requirements and the next action. The `debug` command applies an agent's exact fix to a new copy and checks the managed form again. Live builds and UI checks require an authorized 1C test environment.

[CLI examples](docs/autonomy.md) · [Seven synthetic scenarios](benchmark/applied/README.md) · [Outstanding acceptance checks](docs/readiness.md)

### From a button to code

In 0.9.0-alpha.1, trace the demo Calculate command to its VAT routine. After installing dependencies, run these commands in the checkout.

```sh
python scripts/toolkit.py knowledge build benchmark/end-to-end/B-ui-defects/sources
python scripts/toolkit.py knowledge trace benchmark/end-to-end/B-ui-defects/sources Рассчитать
```

Try `Очистить` (Clear) to detect the deliberately empty handler. Static checks cannot confirm the UI result. [Source navigation, stack frames and task memory](docs/knowledge.md#english-quick-reference).

## See it in action

Find metadata skills. This PowerShell output view shows the first six records from the CLI JSON response.

![PowerShell — metadata](docs/assets/metadata.png)

The installed `form-info` script found three buttons in the [demo form](benchmark/end-to-end/B-ui-defects/task.md). The local module path is filtered out. XML inspection alone cannot demonstrate that a button works.

![form-info · PowerShell](docs/assets/form.png)

## Quick start

Use Git, Python 3.11+ and an installed agent. Run these commands in an activated virtual environment. Replace codex with your agent ID if needed.

```sh
git clone https://github.com/davins526/1c-agent-toolkit.git
cd 1c-agent-toolkit
git switch feature/independent-benchmark
python -m pip install -r requirements-upstream.txt
python scripts/toolkit.py detect
python scripts/toolkit.py install --agent codex --profile developer --dry-run
```

Review the planned paths. If correct, install the profile and restart the agent after verification.

```sh
python scripts/toolkit.py install --agent codex --profile developer
python scripts/toolkit.py verify --agent codex
```

[Windows and Linux setup · Updates and removal · Troubleshooting](docs/start.md)

## Agent adapters

| Agent | CLI ID | Agent | CLI ID |
|---|---|---|---|
| Codex CLI | `codex` | Claude Code | `claude-code` |
| Hermes Agent | `hermes` | OpenCode | `opencode` |
| Cursor | `cursor` | GitHub Copilot CLI | `github-copilot` |
| Gemini CLI | `gemini-cli` | DeepSeek Harness | `deepseek-harness` |
| Augment | `augment` | Cline | `cline` |
| Kilo Code | `kilo-code` | Kiro | `kiro` |
| Roo Code | `roo-code` | Windsurf | `windsurf` |
| Yandex Code Assistant | `yandex-code-assistant` | | |


Adapters select installation paths. End-to-end agent behavior and MCP compatibility require separate verification. [Compatibility matrix](docs/compatibility.md)

## Skill catalog

| Task | Skills |
|---|---|
| Inspect a configuration | `cf-info`, `meta-info` |
| Create and validate an extension | `cfe-init`, `cfe-validate` |
| Edit a form or data composition schema | `form-add`, `skd-edit` |

[Browse all 81 skills](docs/catalog.md) · [13 profiles](catalog/profiles.json) · `python scripts/toolkit.py list --tag metadata`

**Coverage.** File lifecycle checks cover 15 adapters. Hermes loaded project rules into the prompt builder and exposed an installed skill. Windsurf uses a fallback path. Model execution remains unverified.

## From a task to acceptance

1. Select a [workflow](workflows/README.md). For longer work, record requirements with the optional [Context Engine](docs/context.md) before editing.
2. Run `python scripts/toolkit.py preflight`. Use Computer Use for desktop clients or [web-test](workflows/web-testing.md) for a registered web client on an approved test copy.
3. Exercise the action under the intended role and compare the result to an independent reference. [Acceptance](docs/acceptance.md) · [Current evidence](docs/readiness.md) · [Maintenance](docs/start.md).

## MCP · ROCTUP

This command fetches the pinned component and verifies SHA-256. It does not launch the external processing file.

```sh
python scripts/toolkit.py runtime prepare --checkout .toolkit/roctup
```

An operator configures a separate VM per database, Bearer authentication and an SSH forced command. Test queries and BSL execution require separate permissions. Production access through the gateway is limited to metadata and BSL syntax help. [Security requirements and setup](docs/onec-runtime.md)

## Example agent tasks

> Inspect the XML export and list attributes of the Заказ document. Cite a source file for each attribute. Do not edit files.

> Add a list form in a copy of the extension. Check its registration and show the diff. Stay offline.

## Architecture

```mermaid
flowchart TB
  A["cc-1c-skills"] --> B["Installer · hashes + patches"]
  B --> C["Agent skills"]
  C --> D["XML / BSL"]
  D --> H["Build and client tests"]
  H --> I["Acceptance"]
  C -.-> J["Local task state"]
  J -.-> I
  C -. "Optional SSH stdio" .-> E["Policy gateway"]
  subgraph VM["Isolated VM"]
    E -->|"Loopback + Bearer"| F["ROCTUP MCP"]
    F --> G["1C:Enterprise"]
  end
  G --> I
```

## Independent testing

The independent baseline before fixes covered 50 skills and 161 scenarios.

| PASS | FAIL | BLOCKED |
|---:|---:|---:|
| 150 | 9 | 2 |

Eight patches address the nine failures. These counts describe the original run. Security and application benchmark acceptance for 1.0 remain pending. [QA](docs/qa-handoff-0.2.md) · [Fixes](docs/defect-fixes.md) · [Benchmark](benchmark/end-to-end/README.md)

## Security

Review edits in a project copy. Keep secrets, direct database endpoints and gateway shell access away from the agent. Leave MCP disabled without network isolation. [Security policy](SECURITY.md)

## FAQ

**What does verify check?** Installed files. To check behavior, ask the agent to inspect an XML copy.

**How do I install every skill?** Review the permissions in the preview first.

```sh
python scripts/toolkit.py install --agent codex --profile full --allow build,database,web-testing,admin --dry-run
```

## Licenses and credits

- [Toolkit · MIT](LICENSE) — Daniil Goncharov.
- [cc-1c-skills](https://github.com/Nikolay-Shirokov/cc-1c-skills) — Nick Shirokov · MIT.
- [1c-mcp-toolkit](https://github.com/ROCTUP/1c-mcp-toolkit) — ROCTUP and contributors · GPL v3.

[Third-party notices](THIRD_PARTY_NOTICES.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)
