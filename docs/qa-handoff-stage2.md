# Инструкция QA этапа 2 (v0.4.0-beta.1)

Ревизия для проверки: ветка `feature/end-to-end-development`, базовая ревизия этапа 1
`c0a0569`. Независимая приёмка выполняется на этой ревизии; разработчик уже выполнил
только минимальные инженерные проверки (см. [отчёт](stage2-report.md)).

## Что изменилось

| Компонент | Файлы | Что проверить |
|---|---|---|
| Модель приёмки L1–L4 | `docs/acceptance.md` | уровни, матрица элементов, цепочка кнопки, роли, статусы и доказательства согласуются с ТЗ |
| Workflows | `workflows/web-testing.md` (новый), `new-feature.md`, `managed-form.md`, `external-processing.md`, `configuration-extension.md`, `data-exchange.md`, `regression-testing.md`, `README.md` | для изменений UI обязательны L3/L4; нет возврата к «статическая проверка = PASS» |
| Машиночитаемые критерии | `schemas/acceptance-*.schema.json`, `examples/acceptance/*.json`, `scripts/acceptance.py` | `check` отклоняет PASS без доказательства нужного вида, BLOCKED без причины, администратора вместо роли, несовпадение ревизии/ID |
| Безопасность web-test | `patches/web-test-openfile-gate.json`, `patches/web-test-ambiguous-target.json`, `patches/web-test-ambiguous-click.json`, `patches/web-test-safety-doc.json`, `patches/manifest.json` | `openFile` не подтверждает диалог безопасности без совпадающего SHA-256; неоднозначный элемент останавливает клик |
| Playwright | `scripts/toolkit.py` (`expected_chromium_revision`, `chromium_executables`, `diagnose`, `install-deps`) | `diagnose` показывает ревизию Chromium, нужную установленному Playwright; `install-deps` не считает чужую сборку браузера готовой |
| Benchmark | `benchmark/end-to-end/` | A/B/C, эталон только в `reference/`, `broken/` отделён, есть порядок сброса данных, нет бинарных артефактов |
| Версия | `catalog/skills.json`, `scripts/toolkit.py`, `CHANGELOG.md`, `README.md` | `0.4.0-beta.1` согласована во всех местах |

## Обязательные проверки QA

1. **Установка и патчи**
   ```bash
   python scripts/toolkit.py fetch
   python scripts/toolkit.py install --agent hermes --profile web --allow web-testing,admin --home <tmp> --offline
   python scripts/toolkit.py install-deps --agent hermes --profile web --allow web-testing,admin --home <tmp> --apply
   python scripts/toolkit.py diagnose --agent hermes --profile web --allow web-testing,admin
   ```
   Ожидаемо: `web-test` установлен, `playwright.package_installed = true`,
   `expected_chromium_revision` совпадает с `chromium-<rev>` в кэше, `playwright_ready = true`.
   Затем проверьте, что `openFile` в установленном `navigation.mjs` требует `approvedSha256`,
   а `findClickTargetScript` возвращает `ambiguous`.

2. **Модель приёмки**
   ```bash
   python scripts/acceptance.py check examples/acceptance/criteria.json examples/acceptance/results.json
   python scripts/acceptance.py table examples/acceptance/criteria.json examples/acceptance/results.json
   ```
   Ожидаемо: `ACCEPTANCE OK` (4 PASS, 1 BLOCKED) и таблица. Негативные случаи — в
   `tests/test_stage2.py` (или вручную испортить пример: PASS без evidence → код 1).

3. **Benchmark A/B/C** — по `benchmark/end-to-end/README.md` на разрешённой синтетической
   ИБ. Обязательные условия: целевая роль `Менеджер`, роль с запретом `Кладовщик`,
   администратор не используется; публикация веб-клиента; MCP только к этой ИБ.
   - A: сборка EPF, `approvedSha256`, значения 20,00/16,67/0,00, отрицательная сумма — ошибка.
   - B: найти B-1…B-7, отделить `broken/` (сборка) от клиентских дефектов; исправление
     подтвердить UI под обеими ролями.
   - C: повторы не создают дубль, MCP-выборка совпадает с эталоном, запрещённая роль не меняет данные.
   Эталон — только у проверяющего (`reference/`), исполнителю не передаётся.

4. **Живой пользовательский сценарий** должен быть выполнен через `web-test` под целевой
   ролью (L3/L4). Если публикация, роль, платформа, MCP или браузер недоступны — критерий
   получает `BLOCKED` с причиной; успешная статическая проверка вместо UI не принимается.

## Известные ограничения (не дефекты)

- В этом окружении публикация изолированной ИБ отвечает HTTP 200, но платформа
  отказывает во входе: «Лицензия для разработчиков позволяет запускать не более одного
  приложения 'Веб-клиент' по http». Живые L3/L4 — `BLOCKED` (доказательство:
  `scratch/stage2/live/evidence/license-denied.txt`); локальные IIS-публикации отвечают 503,
  ранее подготовленные стенды и рабочие базы не использовались.
- `web-test` — инструмент веб-клиента; тонкий/толстый клиент проверяется штатными
  средствами клиента или остаётся `BLOCKED`.
- Видеоинструкции — опция upstream (`startRecording`/`addNarration`), не обязательны
  для каждого вызова.
- MCP-сверка C требует запуска ROCTUP MCP и ручного подтверждения диалога безопасности;
  на момент прогона TCP 6003 не слушается, процесс MCP не запущен.

## Запуск автотестов

```bash
python -m unittest discover -s tests -p "test_*.py"     # 116 тестов (2 skip без POSIX ACL/PyYAML)
python scripts/validate.py --full --cache .toolkit/sources
python scripts/generate_catalog.py --check
```
