from __future__ import annotations

from pathlib import Path

from docx import Document

from scripts.generate_development_log import generate


def test_development_log_generates_a_readable_word_document(tmp_path: Path):
    project_root = Path(__file__).resolve().parents[1]
    source = project_root / "docs" / "development_log_entries.yaml"
    output = tmp_path / "development-log.docx"

    generate(source, output)

    assert output.is_file()
    assert output.stat().st_size > 0
    document = Document(output)
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert "AI Testing Workbench 开发日志" in text
    assert "Frontend Functional MVP" in text
    assert "已知限制" in text
    assert len(document.tables) >= 2
