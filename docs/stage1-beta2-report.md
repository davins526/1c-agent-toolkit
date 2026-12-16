# Отчёт об исправлении дефектов приёмки этапа 1 — v0.3.0-beta.2

Дата: 16.12.2026. База: `7ec1a07` (`feature/full-toolkit-integration`).
Цель: устранить первопричины подтверждённых дефектов независимой приёмки beta.1,
подготовить beta.2 к повторной независимой приёмке. Этап 2 не начинался, рабочие ИБ
не изменялись, предыдущие восемь corrective patches сохранены.

## Сводка исправлений

### D-9a — безопасность CLI (Critical/High)
**Первопричина:** CLI-скрипты скиллов вызывали 1cv8/ibcmd напрямую и не проверяли
`.v8-project.json`; production/read_only/confirmed_test_copy игнорировались, opt-in
`--allow` действовал только при установке, пароль по умолчанию попадал в argv.

**Исправление:**
- Добавлен runtime guard (`guards/cli_policy.py`, `.ps1`, `.mjs`) и его автоматическая
  инъекция в entry-point-скрипты live-скиллов (`build`/`database`/`web-testing`/`admin`)
  и `web-test/scripts/run.mjs`. Lock upstream и 8 старых patches не изменены.
- Deny-by-default: база должна быть явно зарегистрирована в `.v8-project.json`;
  production запрещён; обязательны `confirmed_test_copy: true`, для записи —
  `read_only: false`; для исполнения BSL/ENTERPRISE — `allow_code: true`; поддержаны
  `allowed_capabilities`/`allowed_operations`; отклоняются альтернативные пути,
  symlink/junction, `AdditionalV8Arguments`/`AdditionalIbcmdArguments`/root
  `v8args`/`ibcmdargs`, пароли в CLI-аргументах, несовпадающий `RepositoryPath`.
- Пароль в записи базы допустим только с `secureCommandLine: true` и только для
  скриптов с поддержкой защищённой командной строки (иначе отказ).
- `web-test` проверяет `webUrl` по реестру (`environment: test`,
  `confirmed_test_copy: true`, `read_only: false`, опционально `allowed_capabilities`);
  внешние страницы — только при явном `webTest.allowExternalPages: true`.
- `diagnose` получил секцию `security`: при доступности production-пути/непроверенном
  production-сервере возвращает `isolation: NOT_ISOLATED` и предупреждение;
  `diagnose --strict` возвращает код 1. Документировано, что guard — defense in depth,
  а граница — OS ACL/сеть/права 1С; SSH-архитектура MCP (`scripts/onec_runtime.py`,
  `mcp/*`) не изменялась (`git diff adf897c` пуст).
- Документы: `docs/cli-policy.md`, `rules/onec-runtime.md`, `docs/install.md`.

**Доказательства:** `tests/test_beta2.py::CliPolicyTests` (prod/unconfirmed/unknown/alt
path/launch args/password/read_only/allow_code/capabilities/secureCommandLine/PS1/JS/
diagnose isolation); ручной прогон установленного `db-dump-xml.py`/`.ps1` на
production-записи отклонён до запуска 1С (`CLI policy denied`, без `Running: 1cv8`).

### D-4a — upstream tooling (Medium)
**Первопричина:** `switch.py` ревизии 84ea5e ищет `.claude/skills` относительно своего
`repo_root`; при упаковке в `.1c-agent-toolkit/upstream` `repo_root` указывал на
`.1c-agent-toolkit`, каталог отсутствовал. Hook-тест импортировал `tests/common/fsutil.mjs`,
не включённый в tooling-lock.

**Исправление:**
- Неработоспособный дубликат `switch.py`/`switch-to-*.py` больше не упаковывается
  `--with-upstream-tools`; runtime-переключение интегрировано в установщик:
  `toolkit.py update --runtime powershell|python` (проверено тестом
  `test_update_runtime_switches_python_to_powershell`). Из extras остались
  `.v8-project.example.json`, `requirements.txt` и руководства.
- В tooling-lock добавлен оригинальный upstream `tests/common/fsutil.mjs` (commit
  84ea5e, Git blob sha `a6c8feaa...`, lock 428 файлов); `node hooks/test/run.mjs`
  проходит: **64 passed, 0 failed**.
- Проверена совместимость ревизий: skills 052f5bb + tooling hooks 84ea5e (hook-тесты и
  ручные прогоны support-guard/skill-suggester), 8 patches применяются к 052f5bb.

### D-erf — зависимости скиллов (Medium)
**Первопричина:** `erf-build`/`erf-dump` вызывают скрипты `epf-build`/`epf-dump`, но
`dependencies` в каталоге были пусты; при установке отдельного скилла путь в SKILL.md
указывал на отсутствующий скрипт. Сканирование всех 81 скилла выявило только эти две
незадекларированные зависимости.

**Исправление:** в `catalog/skills.json` добавлены `erf-build → epf-build`,
`erf-dump → epf-dump`. Тесты: установка отдельных `--skill erf-build --allow build`
и `--skill erf-dump --allow build` ставит зависимый скрипт; регрессионный тест
сканирует все 81 скилл и сверяет ссылки на `.../scripts/` с `dependencies`.

### D-8a — установка Playwright (Medium)
**Первопричина:** `install_deps` запускал `npm.cmd`/`npx.cmd` через
`subprocess.run(text=True)`; на Windows это давало `Access denied` для bundled shim,
а cp866-вывод падал `UnicodeDecodeError` в потоке чтения и терял диагностику.

**Исправление:** добавлены `run_capture` (байтовый захват, безопасное декодирование
`utf-8/locale/cp866/cp1251`, тайм-аут с kill process tree, полный вывод в ошибках),
`find_node_tooling` (node + `node_modules/npm/bin/npm-cli.js`, без `.cmd`),
`_npm_status` для `diagnose` (доступность и версия npm через node cli). `install-deps`
использует node+npm-cli и `node playwright/cli.js install chromium`, печатает хвост
вывода/тайм-аут, не теряет диагностику.

**Доказательство:** в среде приёмки `install-deps --apply` для web-test прошёл
за 55 с (npm ci + Chromium fallback); `diagnose` показывает npm version 12.2.2 через
`node-cli` вместо `Access is denied`.

### D-8b — Chromium и Apache (Medium)
**Первопричина:** на стенде штатный `playwright install chromium` (Playwright 1.58.2
на Node 26) скачивает архив, затем зависает на распаковке (`oopDownloadBrowserMain`,
извлечено 3 файла); ручная stdlib-распаковка того же zip занимает ~11 с. Кроме того,
`web-publish` патчил `Define SRVROOT` только в ветке автоскачивания Apache, а при
ручной распаковке в нестандартный путь Apache падал `ServerRoot must be a valid directory`.

**Исправление:**
- `install-deps`: тайм-аут (`TOOLKIT_PLAYWRIGHT_TIMEOUT`, по умолчанию 180 с),
  обнаружение partial-состояния, безопасная очистка `__dirlock` и неполных
  `chromium-*` только после сбоя, fallback-скачивание и распаковка stdlib `zipfile`
  с проверкой путей и записью обязательного маркера `INSTALLATION_COMPLETE`;
  диагностика в JSON (`playwright_recovery`). `playwright_status`/`diagnose`
  проверяют реальный `chrome.exe` и маркер, а не пустой каталог.
- Новые overlay-патчи `qa-web-publish-srroot-py` и `qa-web-publish-srroot-ps1`
  (manifest: 8 прежних + 2 новых): `Define SRVROOT` патчится и для уже распакованного
  Apache; при отсутствии `wsap24.dll` выводится подсказка о модуле веб-сервера 1С и
  версии платформы. `patches.py` не пытается компилировать `.ps1` как Python.
- Защитные механизмы ОС/платформы не отключались.

**Доказательство:** реальный прогон `install-deps --apply` с
`TOOLKIT_PLAYWRIGHT_TIMEOUT=12`: recovery зафиксировал timeout, удалил `__dirlock`,
fallback создал `chromium-1208/chrome-win64/chrome.exe` + `INSTALLATION_COMPLETE`,
rc=0. Патч web-publish проверен тестом и применением к pinned-исходнику.

### Мелкие замечания
- **L-3:** `uninstall` удаляет пустые каталоги скиллов/extras, принадлежащие Toolkit,
  сохраняя каталоги с пользовательскими/чужими файлами (`prune_empty_owned_dirs`).
- **L-3:** сообщение offline-кэша дополнено подсказкой выполнить `toolkit.py fetch`.
- **L-10:** `NOTICE` актуализирован: зафиксировано распространение pinned upstream
  исходников по Git blob hashes с сохранением MIT-лицензий.

## Изменения инфраструктурных ограничений
Не являются дефектами Toolkit и не «исправлялись» отключением защит:
отсутствие лицензии веб-клиента 1С, GitHub API rate limit (`v8-xsd-fetch`),
отсутствие CLI других агентных платформ, отсутствие второго хоста для SSH-приёмки,
ограничение Hermes «один gateway на хост». Для них добавлены/уточнены диагностика и
инструкции в `docs/install.md`, `docs/cli-policy.md`, `docs/qa-handoff-beta2.md`.

## Тесты и проверка
- `python -m unittest discover -s tests -v` — все тесты проходят (включая новый
  `tests/test_beta2.py`); `tests/test_defect_fixes.py` подтверждает сохранность старых
  8 patches (их байты неизменны) и наличие 2 новых.
- `node .toolkit/sources/cc-1c-skills-tooling/<84ea5e>/hooks/test/run.mjs` — 64 passed.
- `python scripts/validate.py --full --cache .toolkit/sources` — 0 ошибок, lock 428 файлов.
- `python scripts/smoke.py` — адаптеры/упаковка проходят (live-исполнение других
  платформ не заявляется).

## Версионирование
`toolkit.py`, `scripts/release.py`, `catalog/skills.json`, README/CHANGELOG обновлены
до **0.3.0-beta.2**. Статус Stable не присваивается; SSH-приёмка предыдущей версии
остаётся обязательным условием стабильного релиза.
