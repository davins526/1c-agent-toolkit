# Windows & Linux · Установка / Setup

Нужны Git, Python 3.11+ с pip и установленный агент. Выберите блок для своей ОС.

Install Git, Python 3.11+ with pip and a coding agent. Choose one block. On Debian/Ubuntu install python3-venv if venv is missing.

## Windows · PowerShell

```powershell
git clone https://github.com/davins526/1c-agent-toolkit.git
cd 1c-agent-toolkit
git switch feature/autonomous-development
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Пример использует Python 3.12. Если активация запрещена, замените python в командах ниже на `.\.venv\Scripts\python.exe`.

This example uses Python 3.12. If activation is blocked, use `.\.venv\Scripts\python.exe` instead of python below.

## Linux · Bash

```bash
git clone https://github.com/davins526/1c-agent-toolkit.git
cd 1c-agent-toolkit
git switch feature/autonomous-development
python3 -m venv .venv
source .venv/bin/activate
```

## Подключение / Agent setup

Замените codex на [ID клиента](../README.md). Запускайте от пользователя агента. Проверьте план перед установкой.

Replace codex with the [adapter ID](../README.en.md). Use the agent's OS account. Check planned paths before installing.

```sh
python -m pip install -r requirements-upstream.txt
python scripts/toolkit.py detect
python scripts/toolkit.py install --agent codex --profile developer --dry-run
python scripts/toolkit.py install --agent codex --profile developer
python scripts/toolkit.py verify --agent codex
```

Перезапустите клиент, откройте новый чат и попросите исследовать копию Configuration.xml через cf-info. Не удаляйте каталог Toolkit.

Restart the client. In a fresh session ask it to inspect a copy of Configuration.xml using cf-info. Keep the checkout for maintenance.

## MCP · optional

[Инструкция оператора](onec-runtime.md). Не подключайте агента напрямую к ROCTUP.

Use one isolated VM and a dedicated low-privilege identity per database. Block agent access to the VM except restricted SSH. Install dependencies on the VM, then prepare the pinned EPF.

```sh
python -m pip install -r mcp/requirements-roctup.txt
python scripts/toolkit.py runtime prepare --checkout .toolkit/roctup
```

Bind the built-in ROCTUP server to 127.0.0.1 only. Generate a unique Bearer token. Keep just one alias in a private copy of the [example registry](../mcp/roctup-bases.example.json). Store the token in an adjacent private file named by token_env. Restrict ACLs to operator and gateway. On Unix use 700 for the directory and 600 for files. Never export the token. Disable query and code in production. Only enable confirmed_test_copy and explicit execution permissions for disposable test copies.

Configure the [forced SSH command](onec-runtime.md) for the alias, disable forwarding, PTY and shell access. Pin the SSH host key on the client under Host onec-test. Verify that direct network access, shell and tunnelling are blocked. On the VM generate only the client fragment:

```sh
python scripts/toolkit.py runtime configure --agent codex --registry /srv/private/bases.json --base test
```

Merge the fragment into client settings, restart and check tools/list before using get_metadata. Leave MCP off if isolation cannot be verified.

## Обновление / Update

Запишите исходный SHA (`git rev-parse HEAD`), сохраните локальные изменения, manifest и конфигурацию агента. Для перехода с beta.1 используйте новую копию или чистое дерево. Обновляйте тот же экземпляр с теми же флагами доступа. В примере указан Codex.

Record the previous commit and back up the agent config, manifest and local changes. Use a clean checkout. Check the remote commit against the reviewed SHA and preview changes before applying.

```sh
git fetch origin feature/autonomous-development
git rev-parse FETCH_HEAD
git switch --detach FETCH_HEAD
python -m pip install -r requirements-upstream.txt
python scripts/toolkit.py update --agent codex --dry-run
python scripts/toolkit.py update --agent codex
python scripts/toolkit.py verify --agent codex
```

Для Hermes замените codex на hermes и проверьте HERMES_HOME. Если задан именованный профиль, повторяйте `--hermes-profile NAME` при каждой операции. Перезапустите клиент и проверьте `hermes skills list`.

For Hermes use `--agent hermes` with the same home and profile throughout. Restart the client and check discovery. For rollback see [release notes](release-notes.md). [Detailed instructions](install.md) · [Context Engine](context.md).

## Удаление / Uninstall

```sh
python scripts/toolkit.py uninstall --agent codex --dry-run
python scripts/toolkit.py uninstall --agent codex
```

Отдельно удалите добавленный вручную MCP-фрагмент и отзовите ключи.

Remove manually added MCP entries separately and revoke access keys.

## Ошибки / Troubleshooting

| Симптом / Symptom | Действие / Action |
|---|---|
| Нет скиллов / Missing skills | Сверьте detect и путь клиента, перезапустите сессию. Check the agent account and skill directory, restart the session. |
| Конфликт / Local changes | Сохраните правки, сравните файлы. Back up local edits and review the diff before retrying. |
| SHA-256 | Проверьте закреплённую ревизию. Use a fresh checkout, never disable verification. |
| MCP denied | Проверьте alias, изоляцию и права с оператором. Ask the operator to verify alias, isolation and permissions. |
| BSL timeout | Проверьте состояние базы до повтора. Inspect the result in 1C before retrying. |

[Подробнее / Advanced options](install.md)
