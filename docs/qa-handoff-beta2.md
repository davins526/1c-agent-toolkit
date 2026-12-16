# QA handoff — v0.3.0-beta.2 (повторная независимая приёмка)

Ветка `feature/full-toolkit-integration`, база `7ec1a07`, целевая версия
`0.3.0-beta.2`. Изменения перечислены в [stage1-beta2-report.md](stage1-beta2-report.md),
политика CLI — в [cli-policy.md](cli-policy.md).

## Что перепроверить (минимальная матрица)

| ID | Проверка | Команды/условия | Ожидание |
|---|---|---|---|
| P-1 | CLI policy negative | Временная ИБ + `.v8-project.json`: prod, unconfirmed, unknown path, symlink/alt path, `-AdditionalV8Arguments`, `-AdditionalIbcmdArguments`, `-Password`, root `v8args` | `CLI policy denied: ...`, rc≠0, до запуска 1cv8/ibcmd |
| P-2 | CLI policy positive/read_only | temp base `environment:test, confirmed_test_copy:true, read_only:true`; затем `read_only:false`; `db-dump-*`, `db-load-*`, `db-update`, `db-run` (нужен `allow_code:true`) | read разрешён; запись/исполнение по флагам; `cli_policy` в Python и PowerShell |
| P-3 | secure credentials | пароль в `.v8-project.json` без/с `secureCommandLine:true`; `-Password` в CLI | без флага/в CLI — отказ; с `secureCommandLine:true` — запуск через `/@` файл |
| P-4 | web-test policy | URL не в реестре / prod / read_only / test+`read_only:false`; `--web` | по правилам; внешние страницы только с `webTest.allowExternalPages:true` |
| P-5 | isolation diagnose | `.v8-project.json` с production-путём, доступным учётной записи агента; `toolkit.py diagnose --strict` | `security.isolation=NOT_ISOLATED`, предупреждение, rc=1; в изолированной среде — без production-доступа |
| P-6 | runtime switch | установить minimal Python; `update --runtime powershell`; verify | `.ps1` установлен, `.py`-дубль удалён; `update --runtime python` обратно |
| P-7 | tooling extras | `install --scope project --with-upstream-tools` | `switch.py` отсутствует; `.v8-project.example.json`/docs есть; uninstall удаляет extras |
| P-8 | hook tests | `node .toolkit/sources/cc-1c-skills-tooling/84ea5e.../hooks/test/run.mjs` | `ALL OK: 64 passed`; lock 428 файлов, `tests/common/fsutil.mjs` в lock |
| P-9 | skill deps | отдельная установка `--skill erf-build --allow build`, `--skill erf-dump --allow build` | ставятся `epf-build`/`epf-dump`, пути в SKILL.md существуют; скан 81 скилла без незадекларированных ссылок |
| P-10 | install-deps | `install-deps --skill web-test --allow web-testing --apply`; при необходимости `TOOLKIT_PLAYWRIGHT_TIMEOUT` | npm через node-cli без Access denied/UnicodeDecodeError; Chromium с `INSTALLATION_COMPLETE`, `chrome.exe` существует; recovery при timeout |
| P-11 | Apache SRVROOT | распаковать Apache в произвольный каталог (можно без автоскачивания), `web-publish -ApachePath ...` | `Define SRVROOT` обновлён, httpd запускается; без `wsap24.dll` — внятная подсказка |
| P-12 | minor | uninstall с пустыми/пользовательскими каталогами; offline с пустым кэшем; NOTICE | пустые каталоги Toolkit удалены, пользовательские сохранены; подсказка `fetch`; NOTICE актуален |

## Подготовка окружения
- Python 3.11+ с зависимостями из `requirements-upstream.txt` (или `install-deps`).
- 1С 8.3/8.5 для live-тестов; для `web-publish` нужен `wsap24.dll` (есть в 8.5.1.1529,
  отсутствует в 8.3.27.1688 — это штатно диагностируется).
- Node.js 18+; для установки зависимостей используется `node + npm-cli.js`, `.cmd`-shim
  не требуется.
- Apache можно распаковывать в любой каталог — SRVROOT патчится.
- Для реальной изоляции используйте отдельный хост/учётную запись и SSH MCP-шлюз
  (`docs/onec-runtime.md`). Наличие shell у агента с доступом к рабочей ИБ означает
  неизолированное окружение, даже если все проверки guard проходят.

## Ожидаемые BLOCKED (не дефекты Toolkit)
- веб-клиент 1С без лицензии — `web-test` ограничен минимальным `--web` сценарием;
- `v8-xsd-fetch` при GitHub API rate limit (403) — понятная ошибка/ручная загрузка;
- отсутствие CLI 13/14 других агентных платформ — проверяется только размещение файлов;
- отсутствие второго хоста/SSH-сервера — SSH-приёмка остаётся обязательной для Stable;
- изолированный запуск Hermes при занятом host gateway — ограничение Hermes.

## Критерии готовности beta.2
Все P-1…P-12 PASS (или BLOCKED только по инфраструктуре с доказательством), старые
8 patches и 50 ID/8 профилей сохранены, статус Stable не присваивается до закрытия
SSH-приёмки и независимого подтверждения.
