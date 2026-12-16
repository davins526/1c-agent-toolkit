#!/usr/bin/env python3
"""Render the human skill catalog without downloading or executing dependencies."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def read_catalog(root: Path) -> dict:
    return json.loads((root / "catalog/skills.json").read_text(encoding="utf-8-sig"))


def cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def render(catalog: dict) -> str:
    skills = sorted(catalog["skills"], key=lambda entry: (entry["category"], entry["id"]))
    rows = [
        "# Каталог скиллов",
        "",
        "Этот файл сформирован из [skills.json](../catalog/skills.json).",
        "Обновить: `python scripts/generate_catalog.py`; проверить: `python scripts/generate_catalog.py --check`.",
        "",
        f"В каталоге: **{len(skills)}** скиллов. Статус runtime приведён отдельно от проверки пакета.",
        "Пути в каталоге относятся к закреплённым upstream-исходникам; установка получает выбранные файлы по lock-файлу.",
        "",
        "| Идентификатор | Назначение | Категория | Статус | Риск | Runtime | Источник |",
        "|---|---|---|---|---|---|---|",
    ]
    for item in skills:
        rows.append("| " + " | ".join([
            f"`{cell(item['id'])}`",
            cell(item["description"]),
            cell(item["category"]),
            cell(item["status"]),
            cell(item["risk"]),
            cell(item["testing"]["runtime"]),
            f"[upstream]({item['source_url']})",
        ]) + " |")
    rows += [
        "",
        "## Совместимость",
        "",
        "Списки ниже обозначают целевые адаптеры размещения файлов. Они не подтверждают обнаружение и исполнение скилла каждым агентом.",
        "Сверяйте фактический статус хостов в [матрице адаптеров](../adapters/registry.json).",
        "",
        "| Идентификатор | Адаптеры | Теги | Зависимости | Python-зависимости | Opt-in возможности | Лицензия |",
        "|---|---|---|---|---|---|---|",
    ]
    for item in skills:
        rows.append("| " + " | ".join([
            f"`{cell(item['id'])}`",
            cell(", ".join(item["supported_agents"])),
            cell(", ".join(item["tags"])),
            cell(", ".join(item["dependencies"]) or "—"),
            cell(", ".join(item.get("python_dependencies", [])) or "—"),
            cell(", ".join(item.get("capabilities", [])) or "—"),
            cell(item["license"]),
        ]) + " |")
    rows.append("")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--check", action="store_true", help="Fail if docs/catalog.md differs")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        rendered = render(read_catalog(root))
        target = root / "docs/catalog.md"
        if args.check:
            if not target.is_file() or target.read_text(encoding="utf-8") != rendered:
                print("Catalog Markdown is missing or outdated: run python scripts/generate_catalog.py", file=sys.stderr)
                return 1
            print("Catalog Markdown is current.")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(rendered, encoding="utf-8", newline="\n")
            print(f"Generated {target}")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Cannot generate catalog: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
