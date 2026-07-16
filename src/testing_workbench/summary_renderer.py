from __future__ import annotations

from testing_workbench.schemas import ProjectSummary, SourceReference


def _references(references: list[SourceReference]) -> str:
    if not references:
        return "- 来源：未提供（unknown）"
    return "\n".join(f"- 来源：`{ref.path}` — {ref.reason}" for ref in references)


def _named_section(title: str, items: list) -> list[str]:
    lines = [f"## {title}", ""]
    if not items:
        return [*lines, "暂无已确认内容。", ""]
    for item in items:
        lines.extend(
            [
                f"### {item.name}",
                "",
                item.description,
                "",
                f"确定性：`{item.certainty}`",
                "",
                _references(item.source_references),
                "",
            ]
        )
    return lines


def render_project_summary_markdown(summary: ProjectSummary) -> str:
    """Render Markdown deterministically from a validated JSON summary."""

    lines = [f"# {summary.project_name} 项目摘要", ""]
    lines.extend(["## 架构", ""])
    for label, components in (
        ("前端", summary.architecture.frontend),
        ("后端", summary.architecture.backend),
        ("数据库", summary.architecture.database),
    ):
        lines.extend([f"### {label}", ""])
        if not components:
            lines.extend(["暂无已确认内容。", ""])
            continue
        for component in components:
            lines.extend(
                [
                    f"- **{component.name}**：{component.description}（{component.certainty}）",
                    _references(component.source_references),
                ]
            )
        lines.append("")

    lines.extend(_named_section("业务模块", summary.business_modules))

    lines.extend(["## API 接口", ""])
    if not summary.api_endpoints:
        lines.extend(["暂无已确认内容。", ""])
    for endpoint in summary.api_endpoints:
        lines.extend(
            [
                f"### {endpoint.method.upper()} {endpoint.path}",
                "",
                endpoint.description,
                "",
                f"- 鉴权：`{endpoint.authentication_required}`",
                f"- 请求字段：{', '.join(endpoint.request_fields) or '未确认'}",
                f"- 响应摘要：{endpoint.response_summary}",
                f"- 确定性：`{endpoint.certainty}`",
                _references(endpoint.source_references),
                "",
            ]
        )

    lines.extend(_named_section("UI 页面", summary.ui_pages))
    lines.extend(_named_section("业务流程", summary.business_flows))
    lines.extend(_named_section("权限规则", summary.permission_rules))
    lines.extend(_named_section("风险区域", summary.risk_areas))
    lines.extend(["## 总体来源", "", _references(summary.source_references), ""])
    return "\n".join(lines).rstrip() + "\n"

