# 1C Agent Toolkit

[Русская документация](README.md)

A distribution and adaptation layer for existing open-source skills used in
1C:Enterprise development. Select an agent and profile; the toolkit retrieves
a pinned upstream revision, verifies files and installs the selected components.
Optional role guides, workflows and MCP configuration support are included.

**Version `0.2.0-beta.2` is preliminary.** Filesystem installation checks do not
prove live-agent discovery, skill execution quality or 1C runtime correctness.
See [compatibility](docs/compatibility.md) and the
[implementation report](docs/implementation-report.md) for actual evidence.

## Upstream and attribution

The initial skill source is [cc-1c-skills](https://github.com/Nikolay-Shirokov/cc-1c-skills),
copyright **Nick Shirokov**, MIT. The selected Python port is pinned to commit
`052f5bb18f7120f033f2f302fd4ddb5945db3edb`.
Installed skills retain `UPSTREAM-LICENSE` and `TOOLKIT-PROVENANCE.json` recording
their source, revision and adaptations. Toolkit does not claim authorship of
these upstream skills.

Toolkit's original work consists of distribution scripts, adapters, catalog,
checks and documentation. Other sources are documented in
[research](docs/research.md). [comol/ai_rules_1c](https://github.com/comol/ai_rules_1c)
is linked only because redistribution licensing requires clarification.
Proprietary 1C/ITS documentation and customer configurations are not distributed.

## Quick start

Requirements: Git and Python **3.11+**. Installer runtime uses the Python standard
library. Upstream scripts can require additional packages, including `lxml`;
the installer does not install packages automatically.

```bash
git clone https://github.com/davins526/1c-agent-toolkit.git
cd 1c-agent-toolkit
python -m pip install -r requirements-upstream.txt
python scripts/toolkit.py detect
python scripts/toolkit.py install --agent hermes --profile developer --dry-run
python scripts/toolkit.py install --agent hermes --profile developer
python scripts/toolkit.py verify --agent hermes
```

Use `python3` on Linux where appropriate. Windows wrappers:

```powershell
.\scripts\install.ps1 -Agent hermes -Profile developer -DryRun
.\scripts\install.ps1 -Agent hermes -Profile developer
```

Linux wrappers:

```bash
bash scripts/install.sh --agent hermes --profile developer --dry-run
bash scripts/install.sh --agent hermes --profile developer
```

No shell-policy changes or elevated privileges are required. Use the Python
entry point if local PowerShell execution is restricted.
Dry-run performs no downloads or writes; it does not replace source-content
verification and per-file conflict checking during installation.

## Agents and profiles

CLI agent IDs: `hermes`, `claude-code`, `codex`, `opencode`, `cursor`,
`github-copilot`, `gemini-cli`, `deepseek-harness`.
Adapters follow documented formats; live-agent discovery remains a separate test.
See the [compatibility matrix](docs/compatibility.md) for paths and restrictions.

| Profile | Purpose |
|---|---|
| `minimal` | Basic starting set |
| `developer` | BSL and configuration development |
| `analyst` | Requirements, inspection and queries |
| `architect` | Metadata, architecture and dependencies |
| `tester` | Testing and diagnostics |
| `integration` | Data formats and integrations |
| `devops` | Operations and environment |
| `housing` | Available components useful for housing tasks |
| `full` | All selected verified distribution components |

Profiles select actual catalog entries; their names do not guarantee complete
domain coverage. `housing` contains no proprietary housing configuration and
assumes no particular metadata. See the [catalog](docs/catalog.md).

```bash
python scripts/toolkit.py list --agent hermes
python scripts/toolkit.py list --tag metadata
python scripts/toolkit.py list --category development
```

Repeat `--skill` to select existing catalog IDs. See
[installation](docs/install.md) for isolated homes, offline mode and dependencies.

## Roles and MCP

Add `--team` to installation to request agent-specific role context. Claude Code,
Codex, OpenCode and Cursor have file adapters. Hermes uses its own runtime
delegation mechanism. Toolkit does not launch autonomous workers or provide a
universal multi-agent API. Hermes role guides remain in the toolkit checkout for
task-context handoff; the flag does not register persistent Hermes subagents. Use the
[workflows](workflows/README.md) for task ownership and verification.

MCP is optional. `scripts/mcp.py configure` and `remove` preview changes unless
`--apply` is supplied. Provide a trusted local JAR and independently verified
SHA-256; no server JAR is downloaded automatically. `check` launches the configured
server and checks only `initialize` and `tools/list`, not tool execution or 1C.
Existing YAML can require optional `PyYAML`. DeepSeek Harness requires manual MCP
composition. See [MCP documentation](mcp/README.md).

## Update and uninstall

```bash
git pull --ff-only
python scripts/toolkit.py update --agent hermes --profile developer --dry-run
python scripts/toolkit.py update --agent hermes --profile developer
python scripts/toolkit.py uninstall --agent hermes --dry-run
python scripts/toolkit.py uninstall --agent hermes
```

Updates use the dependency revision pinned in the current toolkit checkout.
Use a published toolkit tag for reproducible version selection. Local changes
cause conflicts; explicit replacement preserves backups. Uninstall operates on
recorded toolkit files and checks their current state.

## Give the repository to an agent

> Study https://github.com/davins526/1c-agent-toolkit, identify my agent system
> and check compatibility and dependencies. Show a dry-run for the developer
> profile, install suitable components without overwriting existing settings
> without permission, preserve attribution and verify placement. Test live-agent
> discovery separately and report checks that were not run.

For actual work, provide a requirement, test project and explicit environment
permissions. Follow [AGENTS.md](AGENTS.md); do not invent metadata or test success.
Do not commit secrets, customer data or proprietary materials.

The beta does not cover the entire target roadmap. Live agents, platform 1C,
real server integrations and comparative skill quality need separate evaluation.
The [benchmark suite](benchmarks/README.md) contains definitions, not fabricated results.

## Contributing and license

Prefer a suitable existing component over creating a duplicate skill. Propose
source, pinned revision, license, dependencies and reproducible verification.
See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md),
[roadmap](docs/roadmap.md) and [CHANGELOG.md](CHANGELOG.md).

Original Toolkit code is [MIT](LICENSE). Upstream components retain their own
licenses and attribution; see [NOTICE](NOTICE). This is a community project,
not an official 1C product.


## 0.2.0-beta.2

**MCP migration required:** [isolated SSH setup and token rotation](docs/onec-runtime.md) · [Benchmark](benchmark/README.md)

Сохранены 50 XML-скиллов и CLI. Исправления применяются из версионированных
patches после проверки исходных хешей; кеш оригинала не изменяется.
Интеграция ROCTUP (GPL-3.0, отдельный внешний компонент):
[настройка](docs/onec-runtime.md), [правила доступа](rules/onec-runtime.md),
[отчёт для тестировщика](docs/qa-handoff-0.2.md). Статус beta до независимой приёмки.

```bash
python scripts/toolkit.py update --agent hermes --dry-run
python scripts/toolkit.py update --agent hermes
python scripts/toolkit.py runtime --help
```
