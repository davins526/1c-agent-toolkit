# Политика безопасности CLI и live-операций 1С

Скиллы с возможностями `build`, `database`, `web-testing`, `admin` могут запускать
платформу 1С, менять конфигурацию/данные, публиковать веб-клиент и исполнять BSL.
Установочный `--allow` подтверждает намерение оператора, но **не является границей
безопасности**: агент с shell и правами ОС может обойти любую Python/JSON-обёртку.

## Что проверяется при каждом запуске

В установленные entry-point-скрипты (Python, PowerShell) и `web-test/scripts/run.mjs`
встроен runtime guard (`_toolkit_policy.py/.ps1/.mjs`, исходники в `guards/`):

- Операция разрешается только для базы, явно зарегистрированной в `.v8-project.json`
  рядом с текущим проектом. Неизвестный путь/сервер или подмена пути отклоняются.
- Запрещены `AdditionalV8Arguments`/`AdditionalIbcmdArguments`, root `v8args`/`ibcmdargs`
  и любые параметры запуска платформы, меняющие адресацию или аутентификацию.
- Учётные данные в командной строке (`-Password`, `-RepositoryPassword`) запрещены.
  Пароль хранится в `.v8-project.json` (можно `secret://...`), а для его передачи
  платформе без argv требуется `"secureCommandLine": true` (кроме скриптов без такой
  поддержки — для них пароль в записи базы запрещён).
- `production`-базы закрыты для CLI live-операций полностью.
- Для `test` обязательны `"confirmed_test_copy": true` и явное
  `"read_only": false` для операций записи. `read_only: true`/`read_only_identity: true`
  разрешают только чтение (`db-dump-*`, `db-cfe-admin list/check`, `db-repo report/dump-cfg`).
- `allow_code: true` требуется для исполнения (`db-run`/`web-test` берут это из своей
  политики; web-test требует `read_only: false` и `confirmed_test_copy: true`).
- Необязательные `allowed_capabilities` (например `["database"]`) и
  `allowed_operations` (`["read"]`, `["write"]`, `["exec"]`) дополнительно сужают доступ.
- `RepositoryPath` должен совпадать с зарегистрированным `repository.path`.
- Символические ссылки/junction в пути базы и repo отклоняются.

Пример записи `.v8-project.json`:

```json
{
  "v8path": "C:/Program Files/1cv8/8.3.27.1688/bin",
  "databases": [
    {
      "id": "test-copy",
      "environment": "test",
      "confirmed_test_copy": true,
      "read_only": false,
      "allow_code": true,
      "secureCommandLine": true,
      "allowed_capabilities": ["database", "admin"],
      "path": "C:/qa/test-copy",
      "webUrl": "http://localhost:9192/test-copy"
    }
  ]
}
```

## web-test

Для web-publish/stop/unpublish нужен отдельный экземпляр Apache для одной тестовой базы. Укажите абсолютный apachePath без ссылок, appName, allowed_capabilities с admin и approved_admin_actions с точными именами разрешённых команд. Передавайте -ApachePath явно, для публикации/удаления также -AppName. -All запрещён. Никогда не регистрируйте общий Apache.
Для web-test test укажите --url=URL, каждый дополнительный контекст проходит проверку. Нужны webUrl, environment=test, confirmed_test_copy=true, read_only=false и allow_code=true. Пароли в argv и внешние страницы запрещены.

## Реальная граница безопасности

Runtime guard — defense in depth и диагностика, а не граница. Если учётная запись ОС,
из-под которой работает агент, имеет доступ к файлам/сети рабочей ИБ, окружение
считается **неизолированным**. Toolkit диагностирует это командой:

```bash
python scripts/toolkit.py diagnose --agent hermes --strict
```

В секции `security` отчета будет `isolation: "NOT_ISOLATED"` и предупреждение, если
production-путь доступен с хоста агента или production-сервер не проверен на сетевую
изоляцию (`--strict` возвращает код 1). Для реального разграничения:

1. Агент работает на отдельном хосте/учётной записи без доступа к файлам, консоли,
   сетям и HTTP-портам production-баз; тестовая ВМ одноразовая и не имеет маршрута к production.
2. Запрещены общие папки, проброс портов, туннели; права 1С выданы минимальные
   (для production — только чтение через утверждённые инструменты наблюдения).
3. Для MCP используется существующая SSH-архитектура с ForceCommand (`docs/onec-runtime.md`);
   запрещён прямой HTTP/доступ к токенам/registry.
4. Права NTFS/ACL и firewall проверяются оператором; toolkit не может подтвердить их
   изнутри процесса агента.

## Ограничения инфраструктуры

Отсутствие лицензии веб-клиента 1С, GitHub API rate limit, отсутствие CLI других
агентных платформ, второго хоста для SSH и ограничение «один Hermes gateway на хост»
не являются дефектами Toolkit. Диагностика (`diagnose`) и документы
(`docs/install.md`, `docs/qa-handoff-beta2.md`) описывают подготовку окружения и
ожидаемые BLOCKED-статусы.
