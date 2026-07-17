from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

import yaml
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = PROJECT_ROOT / "docs" / "development_log_entries.yaml"
DEFAULT_OUTPUT = PROJECT_ROOT / "docs" / "AI_Testing_Workbench_开发日志.docx"


def _set_font(style, name: str, size: int) -> None:
    style.font.name = name
    style.font.size = Pt(size)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), name)


def _add_bullets(document: Document, values: list[str]) -> None:
    if not values:
        document.add_paragraph("无")
        return
    for value in values:
        document.add_paragraph(str(value), style="List Bullet")


def generate(source: Path, output: Path) -> None:
    data = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
    metadata = data.get("metadata") or {}
    entries = data.get("entries") or []
    if not entries:
        raise ValueError("development log must contain at least one entry")

    document = Document()
    section = document.sections[0]
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.2)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.4)

    styles = document.styles
    _set_font(styles["Normal"], "Microsoft YaHei", 10)
    _set_font(styles["Title"], "Microsoft YaHei", 24)
    _set_font(styles["Heading 1"], "Microsoft YaHei", 16)
    _set_font(styles["Heading 2"], "Microsoft YaHei", 13)

    title = document.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.add_run(metadata.get("title", "开发日志"))
    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.add_run(f"项目：{metadata.get('project', '')}\n")
    subtitle.add_run(f"生成日期：{date.today().isoformat()}")

    document.add_heading("文档说明", level=1)
    document.add_paragraph(metadata.get("purpose", ""))
    document.add_paragraph(metadata.get("confidentiality", ""))

    for index, entry in enumerate(entries):
        if index:
            document.add_section(WD_SECTION.NEW_PAGE)
        document.add_heading(f"{entry['date']}  {entry['title']}", level=1)
        document.add_paragraph(f"状态：{entry.get('status', '')}")

        document.add_heading("改动目标", level=2)
        document.add_paragraph(entry.get("objective", ""))

        document.add_heading("代码与配置改动", level=2)
        changes = entry.get("changes") or []
        table = document.add_table(rows=1, cols=3)
        table.style = "Table Grid"
        headers = table.rows[0].cells
        headers[0].text = "范围或文件"
        headers[1].text = "改动内容"
        headers[2].text = "改动目的"
        for change in changes:
            cells = table.add_row().cells
            cells[0].text = str(change.get("area", ""))
            cells[1].text = str(change.get("change", ""))
            cells[2].text = str(change.get("purpose", ""))

        document.add_heading("产出", level=2)
        _add_bullets(document, entry.get("outputs") or [])

        document.add_heading("验证结果", level=2)
        _add_bullets(document, entry.get("verification") or [])

        limitations = entry.get("known_limitations") or []
        if limitations:
            document.add_heading("已知限制", level=2)
            _add_bullets(document, limitations)

        document.add_heading("本次总结", level=2)
        document.add_paragraph(entry.get("summary", ""))

    document.core_properties.title = metadata.get("title", "开发日志")
    document.core_properties.subject = metadata.get("purpose", "")
    document.core_properties.author = "AI Testing Workbench"
    output.parent.mkdir(parents=True, exist_ok=True)
    document.save(output)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate the Word development log")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    generate(args.source.resolve(), args.output.resolve())
    print(args.output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
