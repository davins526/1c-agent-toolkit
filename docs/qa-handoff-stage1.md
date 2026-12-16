# Передача тестировщику — этап 1 (`0.3.0-beta.1`)

Ветка: `feature/full-toolkit-integration`. Базовая ревизия: `adf897c` (v0.2.0-beta.2).
Этап 1: полный набор 81/81, платформы/scope, установщик/diagnose/deps, безопасность и лицензии.
Этап 2 (сборка/веб-цикл/сквозные сценарии) не начат. Независимая приёмка — за тестировщиком;
разработчик не объявляет PASS за тестировщика. Рабочие ИБ не использовать.

## Критерии приёмки и минимальные инженерные проверки

| Критерий ТЗ | Реализация | Инженерная проверка (выполнена) | Независимая проверка QA |
|---|---|---|---|
| 81/81 доступны, соответствие ID автоматическое | `catalog/dependency-lock.json` (402 файла) + `catalog/skills.json` (81) | `validate.py --full --cache .toolkit/sources`: `Catalog: 81 records... lock/catalog ID sets match (81 skills)`; `test_stage1` проверяет множество 81 и 31 новых | Установить `full` в temp-home, сравнить 81 каталог с lock/каталогом; проверить отсутствие лишних/потерянных ID |
| Сохранены прежние ID, CLI, 8 patches, защищённый MCP | 8 профилей сохранили 50 ID; patches без изменений; `mcp.py` не изменён | `test_defect_fixes` (8 patches/9 сценариев), `test_toolkit`, `test_mcp`; `unittest discover`: 79 тестов OK (1 skip POSIX на Windows) | Повторить старые команды install/update/verify/uninstall, dry-run, offline; проверить 8 исправленных скриптов |
| Зависимости/файлы новых скиллов воспроизводимы, недоступное диагностируется | lock всех файлов (включая .ps1, .mjs, package.json), `requirements-runtime.lock`, `diagnose`, `install-deps` | `smoke.py`: 15/15 адаптеров, 75 Python-скриптов синтаксис; `diagnose` реально нашёл 1С 8.5.1/8.3.27 и отметил отсутствие Playwright/браузеров | `fetch` с чистой сети, `--offline` установка, `diagnose --strict` на целевом хосте, план `install-deps` |
| Матрица тестов 31 скилла, старых компонентов, платформ, режимов | этот файл | см. таблицы ниже | выполнить/отметить BLOCKED по каждому пункту |
| Hermes/Codex/Claude Code приоритет; остальные не объявлять проверенными | статусы адаптеров в `adapters/registry.json` | Hermes CLI v1.0.4: изолированный `HERMES_HOME`, `hermes skills list` → `81 local — 81 enabled` (только обнаружение); Codex/Claude CLI на стенде отсутствуют → BLOCKED | Повторить обнаружение Hermes и, при наличии, Codex/Claude |
| Безопасность/лицензии beta.2 сохранены | ROCTUP/SSH/MCP не тронуты; opt-in `--allow`; `.v8-project`/web-test не обходят изоляцию; MIT/GPL уведомления и лицензии зависимостей в `NOTICE`/`third-party` | `validate.py` проверяет секреты/лицензии/JSON/ссылки; установка вне opt-in отклоняется до записи | Проверить negative-сценарии: `database`/`web`/`admin`/`build` без `--allow`; чужой файл; symlink; project manifest |

## Матрица 31 нового скилла

Все 31 имеют: закреплённые байты в lock, проверенный `SKILL.md` frontmatter (name/description),
Python-синтаксис в `smoke.py`, покрытие установки/verify/uninstall через профили/`full`.
Runtime-исполнение скиллов в этапе 1 не выполнялось (BLOCKED без разрешённой тестовой среды);
сценарий ниже — что именно проверяет тестировщик.

| ID | Opt-in capability | Зависимости | Категория / риск | Сценарий независимой проверки |
|---|---|---|---|---|
| `cf-init` | — | — | configuration-management / source-change | Во временном каталоге создать пустую конфигурацию; проверить Configuration.xml и cf-validate. |
| `cf-edit` | — | lxml | configuration-management / source-change | Копия тестовой XML-выгрузки: изменить свойство/состав, сверить diff и cf-validate. |
| `cfe-transfer` | — | lxml | configuration-management / source-change | Копия расширения и конфигурации: перенести объект, сверить результат и отсутствие лишних изменений. |
| `support-edit` | admin | lxml | configuration-management / source-change | Копия XML: изменить настройку поддержки, проверить cf-validate; только разрешённая среда. |
| `db-cfe-admin` | admin | — | database / live-runtime | Изолированная тестовая ИБ: операция с расширением через CLI; проверить состояние через db-list/клиент; negative без opt-in. |
| `db-create` | database | — | database / live-runtime | Изолированная файловая ИБ во временном каталоге: создать, убедиться в появлении файла ИБ, открыть в 1С. |
| `db-dump-cf` | database | — | database / live-runtime | Изолированная тестовая ИБ: выгрузить CF, проверить размер/формат и повторную загрузку в другую пустую ИБ. |
| `db-dump-dt` | database | — | database / live-runtime | Изолированная тестовая ИБ: выгрузить DT, проверить размер/формат и загрузку в другую пустую ИБ. |
| `db-dump-xml` | database | — | database / live-runtime | Изолированная тестовая ИБ: выгрузить XML, проверить структуру и cf-validate. |
| `db-list` | database | — | database / source-change | Копия .v8-project.json для temp-среды: список/регистрация баз, проверить JSON без production. |
| `db-load-cf` | database | — | database / live-runtime | Temp ИБ + CF из фикстуры: загрузить, проверить объекты через db-dump-xml/клиент. |
| `db-load-dt` | database | — | database / live-runtime | Temp ИБ + DT из фикстуры: загрузить, проверить объекты через db-dump-xml/клиент. |
| `db-load-git` | database | — | database / live-runtime | Temp ИБ + локальный тестовый git-репозиторий: загрузить, проверить объекты и отсутствие доступа к рабочему репо. |
| `db-load-xml` | database | — | database / live-runtime | Temp ИБ + XML-выгрузка: загрузить, проверить объекты; negative на чужой/рабочий путь. |
| `db-repo` | admin | — | database / live-runtime | Temp ИБ + локальный тестовый репозиторий: подключение/история; убедиться, что рабочий репозиторий не затронут. |
| `db-run` | database | — | database / live-runtime | Temp ИБ: запуск клиента/конфигуратора с ограничением времени, проверить запуск процесса и отсутствие production-адресов. |
| `db-update` | database | — | database / live-runtime | Temp ИБ с изменённой конфигурацией: обновить БД, подтвердить успешное завершение и проверить клиентом. |
| `epf-build` | build | — | development / live-runtime | Temp XML внешней обработки + 1С: собрать EPF, проверить загрузку/повторный дамп. |
| `epf-dump` | build | — | development / live-runtime | Temp EPF из фикстуры: выгрузить XML, сверить объекты и запуск epf-build обратно. |
| `erf-build` | build | — | development / live-runtime | Temp XML внешнего отчёта + 1С: собрать ERF, проверить загрузку/повторный дамп. |
| `erf-dump` | build | — | development / live-runtime | Temp ERF из фикстуры: выгрузить XML, сверить объекты и запуск erf-build обратно. |
| `form-remove` | — | lxml | development / source-change | Копия XML с формой и ссылками: удаление при ссылках заблокировано; на копии без ссылок удаляет и cf-validate проходит. |
| `meta-remove` | — | lxml | metadata / source-change | Копия XML с объектом и ссылками: отказ при ссылках; принудительное удаление только на копии; cf-validate. |
| `template-remove` | — | lxml | documentation / source-change | Копия XML с макетом: удалить макет, проверить ссылки/валидацию. |
| `web-info` | web-testing | psutil | web / read-only | Temp проект с публикацией на локальном Apache/IIS: вывести сведения; не использовать рабочую публикацию. |
| `web-publish` | admin | psutil | web / live-runtime | Temp проект + локальный веб-сервер: опубликовать temp-ИБ, проверить URL/статус; negative при отсутствии прав/изоляции. |
| `web-stop` | admin | psutil | web / live-runtime | Temp публикация: остановить, проверить статус; убедиться, что чужие сайты не затронуты. |
| `web-test` | web-testing | node>=18, playwright | web / live-runtime | Temp ИБ + локальный web-клиент: установить Playwright через install-deps --apply, войти под целевой ролью, выполнить действие, сверить результат через MCP/БД, сохранить видео. |
| `web-unpublish` | admin | psutil | web / live-runtime | Temp публикация: снять публикацию, проверить каталог/статус, негативный сценарий на чужую публикацию. |
| `img-grid` | — | Pillow | utilities / read-only | PNG-фикстура во временном каталоге: запустить, проверить размер/содержимое выходного изображения (Pillow). |
| `v8-xsd-fetch` | — | — | utilities / network | Temp каталог: загрузить XSD по явному источнику, проверить файлы и сетевой отказ; не запускать на рабочем проекте. |

Минимальная команда для каждого скилла (изолированный дом, без рабочей ИБ):

```bash
H=.toolkit/trial-stage1
python scripts/toolkit.py install --agent hermes --home "$H" --skill <id> --allow <cap> --dry-run
python scripts/toolkit.py install --agent hermes --home "$H" --skill <id> --allow <cap>
python scripts/toolkit.py verify --agent hermes --home "$H"
```

## Матрица изменённых старых компонентов

| Компонент | Изменение | Проверка |
|---|---|---|
| `catalog/dependency-lock.json` | 402 файла primary + 25 tooling (2 компонента) | `validate --full --cache`, `smoke.py` |
| `catalog/skills.json` | 31 запись, `capabilities`, `runtime_dependencies`, версия `0.3.0-beta.1`; старые 50 ID сохранены | `test_stage1`, `generate_catalog.py --check` |
| `catalog/profiles.json` | 8 старых профилей без новых опасных возможностей; `full` = 81; добавлены `build`/`database`/`web`/`admin` | `test_stage1` membership; QA opt-in negative |
| `adapters/registry.json` | 15 агентов, project paths, статусы, формат Agent Skills | `validate.py`, project-scope smoke/цикл 15/15 |
| `scripts/toolkit.py` | scope/runtime/allow/interactive/hermes-profile/hooks/tools/diagnose/install-deps/manifest isolation | `test_toolkit`, `test_stage1`, smoke; QA проверить CLI и отрицательные случаи |
| `scripts/validate.py`, `schemas/skills.schema.json` | проверка lock↔catalog ID, capabilities, статусов, форматов, risk enum | `validate --full`; negative-тест подменить ID один раз |
| `scripts/patches.py`, `patches/*` | без изменений (8 patches) | `test_defect_fixes` |
| `scripts/mcp.py`, `mcp/*`, `scripts/onec_runtime.py` | без изменений (изоляция beta.2 сохранена) | `test_mcp`, `test_onec_runtime`; QA не запускать production |
| `scripts/install.ps1`, `update.ps1`, `uninstall.ps1` | новые необязательные параметры, старые значения по умолчанию сохранены | QA на Windows PowerShell; Bash-обёртки передают аргументы как раньше |
| `scripts/smoke.py`, `tests/test_stage1.py` | smoke для 15 агентов с opt-in для `full`; новые тесты | запуск обоих |
| `README*.md`, `docs/install.md`, `docs/compatibility.md`, `docs/catalog.md`, `NOTICE`, `third-party/README.md` | документация/лицензии этапа 1 | `validate.py` ссылки/fences; вычитка QA |

## Матрица платформ (15 агентов)

Файловый цикл install → повтор → verify → update → uninstall: `smoke.py` PASS для всех 15 (user scope, `minimal`;
Hermes отдельно `full`). Project scope install/verify/uninstall: проверено 15/15 на temp-проектах.
Обнаружение живым агентом: Hermes CLI v1.0.4 — PASS (81/81 в изолированном `HERMES_HOME`);
Codex и Claude Code — BLOCKED (CLI отсутствуют на стенде); остальные 12 — не проверялись (только файловые адаптеры).

| ID | Личный путь | Проектный путь | Статус реестра | Live-проверка |
|---|---|---|---|---|
| hermes | `~/.hermes/skills/` (+`HERMES_HOME`, профили) | `.hermes/skills/` | VERIFIED (discovery) | PASS: `hermes skills list` 81/81 |
| claude-code | `~/.claude/skills/` | `.claude/skills/` | DOCUMENTED | BLOCKED (нет CLI) |
| codex | `~/.agents/skills/` | `.agents/skills/` | DOCUMENTED | BLOCKED (нет CLI) |
| opencode | `~/.config/opencode/skills/` | `.opencode/skills/` | DOCUMENTED | не запускался |
| cursor | `~/.cursor/skills/` | `.cursor/skills/` | DOCUMENTED | не запускался |
| github-copilot | `~/.copilot/skills/` | `.github/skills/` | DOCUMENTED | не запускался |
| gemini-cli | `~/.gemini/skills/` | `.gemini/skills/` | DOCUMENTED | не запускался |
| deepseek-harness | `~/.dsh/skills/` | `.dsh/skills/` | DOCUMENTED | не запускался |
| augment | `~/.augment/skills/` | `.augment/skills/` | DOCUMENTED | не запускался |
| cline | `~/.cline/skills/` | `.cline/skills/` | DOCUMENTED | не запускался |
| kilo-code | `~/.kilo/skills/` | `.kilo/skills/` | DOCUMENTED | не запускался |
| kiro | `~/.kiro/skills/` | `.kiro/skills/` | DOCUMENTED | не запускался |
| roo-code | `~/.roo/skills/` | `.roo/skills/` | DOCUMENTED | не запускался |
| windsurf | `~/.config/devin/skills/` | `.devin/skills/` | FALLBACK | не запускался |
| yandex-code-assistant | `~/.codeassistant/skills/` | `.codeassistant/skills/` | DOCUMENTED | не запускался |

## Матрица режимов установки

| Режим | Команда/условие | Статус инженерной проверки | Что проверить QA |
|---|---|---|---|
| user scope | `--scope user` (по умолчанию) | PASS (`test_toolkit`, `test_stage1`, smoke) | путь и manifest в temp-home |
| project scope | `--scope project --project-dir <dir>` | PASS (15/15 temp-проекты; hooks/tools в `test_stage1`) | manifest в `.1c-agent-toolkit/<agent>/`, удаление extras |
| Hermes profiles | `--hermes-profile <name>` / `HERMES_HOME` | PASS (`test_stage1` изоляция манифестов) | два профиля не смешивают manifest |
| runtime python | `--runtime python` (default) | PASS (81/81 установка, verify 570 файлов) | `.ps1`-дубли с `.py` не устанавливаются; `win-file-dialog.ps1` web-test остался |
| runtime powershell | `--runtime powershell` | PASS для `cf-edit` на Windows PowerShell 5.1 (`test_stage1`+ручной прогон) | переписанные команды, отсутствие `.py`-дублей; на Linux без `pwsh` — ошибка |
| interactive | `--interactive` | PASS (unit + ручной ввод через stdin, 45 скиллов developer установлены) | значения по умолчанию, отказ от capability → ошибка opt-in |
| capabilities | без `--allow` vs с `--allow` | PASS (`test_stage1` negative до записи) | `build`/`database`/`web-testing`/`admin` |
| dry-run | `--dry-run` | PASS (`test_toolkit`, `test_stage1`) | нет сети и записи, нет manifest |
| conflict/rollback | чужой файл / правка owned | PASS (`test_toolkit`) | `--replace-local` бэкап; symlink отклонён |
| update/uninstall | `update`, `uninstall` | PASS (smoke 15 агентов; project extras) | повтор флагов scope/extras |
| offline/fetch | `fetch`, `--offline` | PASS (локальный кэш 427 файлов; cache validate) | чистая загрузка сети, отсутствие неожиданных файлов |
| hooks/tools | `--with-hooks` / `--with-upstream-tools` | PASS (`test_stage1`: claude-code/opencode; ручной прогон claude-code) | license/provenance, удаление при uninstall |
| diagnose/install-deps | `diagnose`, `install-deps [--apply]` | PASS (read-only план; диагностика реального хоста) | `--apply` только на разрешённой машине; Playwright только для web-test |
