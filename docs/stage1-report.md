# Отчёт этапа 1 — полный инструментарий, установщик и платформы

Ветка: `feature/full-toolkit-integration`. Базовая принятая ревизия: `adf897c`
(`v0.2.0-beta.2`). Версия после изменений: `0.3.0-beta.1` (предварительная, до
независимой приёмки). Этап 2 не начат. Рабочие ИБ и чужие процессы не изменялись.

## Критерий → реализация → проверка → ограничение

| Пункт ТЗ | Реализация | Проверка (фактические прогоны) | Ограничение / статус |
|---|---|---|---|
| 81/81 скилла, авто-проверка ID | Lock primary `cc-1c-skills` 402 файла (81 каталог + LICENSE), `catalog/skills.json` 81 запись; добавлены 31 ID из ТЗ; `scripts/validate.py` сверяет множества ID lock↔catalog, `tests/test_stage1.py` — с перечнем 31 и 50 | `validate.py --full --cache .toolkit/sources`: `Catalog: 81 records checked; lock/catalog ID sets match (81 skills)`, `Cache: 427 files matched locked Git blobs`, 0 ошибок; `test_full_81_id_set_matches_lock_and_spec` PASS | Runtime каждого скилла не исполнялся; независимая приёмка — QA |
| Сохранить 50 ID, CLI, 8 patches, защищённый MCP | Старые 50 записей и 8 профилей не расширены опасными возможностями; `patches/*`, `scripts/mcp.py`, `scripts/onec_runtime.py` не изменялись | `unittest discover` (79 тестов OK, 1 skip — POSIX permission check на Windows): `test_defect_fixes` 8 patches/9 сценариев, `test_toolkit`, `test_mcp`, `test_onec_runtime`, `test_stage1` | Защищённый MCP не перепроверялся на живом SSH/1С в этапе 1 |
| Зависимости и файлы воспроизводимы; недоступное диагностируется | Lock включает `.py`, `.ps1`, `.mjs`, `package.json`, схемы, справочники; `requirements-upstream.txt` закреплён, `requirements-runtime.lock` с SHA-256; `diagnose` проверяет 1С, Python, PowerShell, Node, npm, git, Playwright, `lxml`/`Pillow`/`psutil`; `install-deps` ставит только нужное выбранному профилю | `smoke.py`: 15/15 адаптеров файловый цикл, 75 Python-скриптов AST-синтаксис, `form-info --help`; ручной `diagnose` на хосте: 1С `8.5.1.1529`/`8.3.27` найдены, PowerShell 5.1, Node 26.12.1, npm 12.2.2, Playwright не установлен — явно отражено; offline `full`: install/verify 570 файлов; PowerShell runtime `cf-edit`: только `.ps1`, команды переписаны | Playwright/Chromium не устанавливались (тяжёлые, не для этапа 1); `install-deps --apply` не запускался; 1С-скрипты не исполнялись |
| Платформы и Hermes | 15 адаптеров с `skills_dir`, `project_skills_dir`, `scopes`, `status`; `formats.agent-skills` отдельно; HERMES_HOME, `--hermes-profile`, `--skills-dir`, изолированные manifest по hash каталога; `--scope user|project`; `--runtime python|powershell|auto`; `--interactive`; `--with-hooks`/`--with-upstream-tools` | `smoke.py` 15/15; project scope install/verify/uninstall 15/15 на temp-проектах; `test_stage1`: Hermes два профиля → два manifest, project extras, hooks claude/opencode, runtime rewrite, capability gate; Hermes CLI v1.0.4 в изолированном `HERMES_HOME`: `hermes skills list` → `81 local — 81 enabled` | Codex/Claude Code CLI отсутствуют на стенде → live-проверка BLOCKED; остальные 12 платформ только `DOCUMENTED`/`FALLBACK`, не объявлены проверенными; Hermes — только обнаружение, не исполнение задачи |
| Установщик и зависимости | `toolkit.py` расширен обратно совместимо: `--allow`, `--scope`, `--project-dir`, `--runtime`, `--interactive`, `--hermes-profile`, `--with-hooks`, `--with-upstream-tools`, `diagnose`, `install-deps`, `--strict`; manifest хранит `runtime`, `scope`, `extras`; новые PS-параметры в обёртках; старые команды работают | `test_toolkit` (clean install/verify, idempotency, conflicts, dry-run, update, uninstall) + `test_stage1` (12 тестов) + smoke 15 агентов; ручной прогон `--interactive` через stdin; `generate_catalog.py --check` | Linux/macOS-прогон на реальных ОС — в CI/QA |
| Безопасность и изоляция | Opt-in `build`, `database`, `web-testing`, `admin`: без `--allow` ошибка до записи (в dry-run тоже); старые профили не включают новые опасные скиллы; `.v8-project` не выбирает production по умолчанию (upstream-инструкции, пример; QA-сценарий); секреты не пишутся; симлинки отклоняются; ROCTUP/SSH/MCP не тронуты | `test_stage1.test_gated_skill_requires_explicit_allow` (negative до записи); `test_toolkit` конфликты/бэкапы/rollback; `validate.py` сканирует секреты и ссылки | Реальная сетевая/хостовая изоляция 1С и Apache/IIS — ответственность оператора; при её отсутствии QA отмечает BLOCKED, гейтированные пути требуют явного `--allow` |
| Лицензии | MIT `cc-1c-skills` сохранён; tooling-компонент привязан к той же MIT-лицензии (ревизия `84ea5e14`); ROCTUP GPL-3.0 уведомление сохранено; лицензии зависимостей (lxml BSD-3, Pillow MIT-CMU, psutil BSD-3, PyYAML MIT, jsonschema MIT, Playwright Apache-2.0, Node MIT) описаны в `NOTICE` и `third-party/README.md` | `validate.py`: LICENSE/NOTICE присутствуют; каждый установленный скилл/extras содержит `UPSTREAM-LICENSE`, `TOOLKIT-PROVENANCE.json` | Полный юридический аудит не проводился; дополнительные upstream-компоненты не копировались в репозиторий |
| Приёмка и границы | Подготовлена матрица QA: `docs/qa-handoff-stage1.md` (31 скилл, изменённые компоненты, 15 платформ, режимы установки) | Инженерные проверки: `validate.py --full --cache`, `unittest`, `smoke.py`, project-scope цикл, живой `hermes skills list` | Независимая приёмка не подменялась; этап 2 не начат; Stable не выпускался |

## Решение по ревизии upstream

`cc-1c-skills` HEAD проверен 15.12.2026: `84ea5e14e9dcd17ef433973321d1521d8ce525a9`,
состав скиллов — те же 81 ID, но дерево реструктурировано (`.claude/skills`, плагины).
Осознанно оставлена закреплённая Python-ревизия `052f5bb18f7120f033f2f302fd4ddb5945db3edb`
для primary-набора: не смешиваются версии, сохраняются 8 patches и ранее проверенные байты.
Ревизия HEAD используется только как отдельный опциональный tooling-компонент (hooks,
`switch.py`, `.v8-project.example.json`, руководства) в собственном lock-срезе.
Патчи не снимались; для снятия нужно отдельное подтверждение эквивалентного исправления.

## Команды установки/обновления

```bash
python -m pip install --require-hashes -r requirements-runtime.lock
python scripts/toolkit.py fetch
python scripts/toolkit.py diagnose --agent hermes --profile developer --strict
python scripts/toolkit.py install --agent hermes --profile developer --dry-run
python scripts/toolkit.py install --agent hermes --profile developer
python scripts/toolkit.py verify --agent hermes
# Полный набор (явный opt-in)
python scripts/toolkit.py install --agent hermes --profile full --allow build,database,web-testing,admin
# Проектная установка и обновление
python scripts/toolkit.py install --agent codex --profile minimal --scope project --project-dir .
python scripts/toolkit.py update --agent hermes --profile developer
python scripts/toolkit.py uninstall --agent hermes
```

## Ограничения и BLOCKED

- Исполнение скиллов на платформе 1С и в живом агенте (кроме обнаружения Hermes) не
  выполнялось: нет выделенной разрешённой среды для этапа 1. QA-сценарии — в матрице.
- Codex CLI и Claude Code CLI на стенде отсутствуют → живая проверка BLOCKED.
- 7 новых платформ подтверждены только официальной документацией (`DOCUMENTED`);
  Windsurf — `FALLBACK` (docs.windsurf.com перенаправлен на документацию Devin),
  фактический путь `.windsurf/skills` сохранён как legacy-совместимость.
- Playwright/Chromium не устанавливались; `install-deps` только сформировал план.
- Готовых XSD-файлов в закреплённой ревизии нет: `v8-xsd-fetch` загружает схемы по
  требованию из явно указанного источника; сетевой сценарий в этапе 1 не исполнялся.
- Настройка `settings.json` hooks и сквозной веб-цикл — этап 2.
- Публикация ветки в GitHub не выполнялась, если у среды нет учётных данных git;
  локальные коммиты и команда push указаны в итоговом сообщении.

## Инструкция QA

Кратко: `docs/qa-handoff-stage1.md`. Запускать на изолированном стенде/временных
каталогах, не использовать рабочие ИБ; при отсутствии среды писать BLOCKED с
воспроизводимыми командами, а не PASS.
