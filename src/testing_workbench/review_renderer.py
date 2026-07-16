from __future__ import annotations

from testing_workbench.schemas import ReviewReport


def _list_section(title: str, items: list[str]) -> list[str]:
    lines = [f"## {title}", ""]
    if not items:
        return [*lines, "- 无", ""]
    return [*lines, *(f"- {item}" for item in items), ""]


def render_review_report_markdown(report: ReviewReport) -> str:
    """Render the final review report without another model call."""

    lines = [
        "# 测试设计 Review 报告",
        "",
        f"- Scope：**{report.scope.scope_name if report.scope else 'unknown'}**",
        f"- Coverage Score：**{report.coverage_score}**",
        f"- Passed：**{str(report.passed).lower()}**",
        f"- Revision Count：**{report.revision_count}**",
        "",
    ]
    lines.extend(_list_section("Missing Modules", report.missing_modules))
    lines.extend(_list_section("Missing Scenarios", report.missing_scenarios))
    invalid = [
        f"{item.item_id}: `{item.path}` — {item.reason}"
        for item in report.invalid_source_references
    ]
    lines.extend(_list_section("Invalid Source References", invalid))
    lines.extend(_list_section("Revision Instructions", report.revision_instructions))
    lines.extend(_list_section("Out Of Scope", report.out_of_scope))
    return "\n".join(lines).rstrip() + "\n"
