# v0.3.0-beta.2

- Исправлены D-9a (CLI policy + diagnose isolation), D-4a (tooling/hook tests/runtime switch via update), D-erf (erf deps), D-8a (npm/node и decoding), D-8b (Chromium fallback, Apache SRVROOT, wsap24 diagnostics), L-3/L-10. См. docs/stage1-beta2-report.md и docs/qa-handoff-beta2.md. 81 скилл, 2 компонента lock (428 файлов), 10 patches (8 сохранённых + 2 новых web-publish). Independent acceptance pending; no Stable.

# v0.2.0-beta.2

- D-02. Mandatory migration to isolated OpenSSH forced command, ROCTUP loopback bind and Bearer rejection probes. Rotate old tokens. [Setup](https://github.com/davins526/1c-agent-toolkit/blob/v0.2.0-beta.2/docs/onec-runtime.md).
- D-01. Checkout-local LF and strict SHA-256 verification of canonical Git bytes.
- D-03. Validate parameters against advertised tool schemas before forwarding.
- [Synthetic benchmark](https://github.com/davins526/1c-agent-toolkit/tree/v0.2.0-beta.2/benchmark) prepared, not executed. 50 skills, 8 patches. Independent 1C and SSH acceptance pending.
