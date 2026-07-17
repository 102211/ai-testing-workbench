from __future__ import annotations

from collections import Counter
from html import escape
from string import Template

from testing_workbench.schemas import (
    ProjectSummary,
    ReviewReport,
    SourceReference,
    TestCaseSet,
    TestPointSet,
    TestScope,
)


HTML_REPORT_SCHEMA_VERSION = "1.0"


def _text(value: object) -> str:
    return escape(str(value), quote=True)


def _list_items(values: list[str]) -> str:
    if not values:
        return '<li class="empty">无</li>'
    return "".join(f"<li>{_text(value)}</li>" for value in values)


def _references(references: list[SourceReference]) -> str:
    if not references:
        return '<li class="empty">无</li>'
    return "".join(
        "<li><code>"
        + _text(reference.path)
        + "</code><span>"
        + _text(reference.reason)
        + "</span></li>"
        for reference in references
    )


def _options(values: list[str]) -> str:
    return "".join(
        f'<option value="{_text(value)}">{_text(value)}</option>' for value in values
    )


def _metric_cards(
    case_count: int,
    point_count: int,
    review: ReviewReport,
    revision_count: int,
) -> str:
    metrics = (
        ("测试点", point_count),
        ("测试用例", case_count),
        ("Review 得分", review.coverage_score),
        ("修订次数", revision_count),
    )
    return "".join(
        '<div class="metric"><span class="metric-label">'
        + _text(label)
        + '</span><strong class="metric-value">'
        + _text(value)
        + "</strong></div>"
        for label, value in metrics
    )


def _stat_rows(counter: Counter[str], *, include_priorities: bool = False) -> str:
    keys = ["P0", "P1", "P2"] if include_priorities else sorted(counter, key=str.casefold)
    if not keys:
        return '<li class="empty">无</li>'
    return "".join(
        f'<li><span>{_text(key)}</span><strong>{counter.get(key, 0)}</strong></li>'
        for key in keys
    )


def _test_points(points: TestPointSet) -> str:
    rows: list[str] = []
    for point in points.test_points:
        rows.append(
            "<tr>"
            f"<td><code>{_text(point.point_id)}</code></td>"
            f"<td>{_text(point.module)}</td>"
            f"<td>{_text(point.title)}</td>"
            f"<td><span class=\"badge\">{_text(point.test_type)}</span></td>"
            f"<td><span class=\"badge priority-{_text(point.priority.lower())}\">"
            f"{_text(point.priority)}</span></td>"
            "</tr>"
        )
    return "".join(rows)


def _test_cases(cases: TestCaseSet) -> str:
    cards: list[str] = []
    for case in cases.test_cases:
        search_text = " ".join((case.case_id, case.title, case.module)).casefold()
        steps = "".join(f"<li>{_text(step)}</li>" for step in case.steps)
        cards.append(
            '<article class="test-case"'
            f' data-module="{_text(case.module)}"'
            f' data-priority="{_text(case.priority)}"'
            f' data-test-type="{_text(case.test_type)}"'
            f' data-search="{_text(search_text)}">'
            '<div class="case-heading"><div>'
            f'<code class="case-id">{_text(case.case_id)}</code>'
            f"<h3>{_text(case.title)}</h3>"
            f'<p class="module-name">{_text(case.module)}</p>'
            "</div><div class=\"badges\">"
            f'<span class="badge priority-{_text(case.priority.lower())}">{_text(case.priority)}</span>'
            f'<span class="badge">{_text(case.test_type)}</span>'
            "</div></div>"
            '<dl class="case-details">'
            f"<dt>前置条件</dt><dd>{_text(case.precondition)}</dd>"
            f"<dt>预期结果</dt><dd>{_text(case.expected_result)}</dd>"
            "</dl>"
            f'<h4>执行步骤</h4><ol class="steps">{steps}</ol>'
            f'<h4>来源依据</h4><ul class="references">{_references(case.source_references)}</ul>'
            "</article>"
        )
    return "".join(cards)


def _invalid_sources(report: ReviewReport) -> str:
    values = [
        f"{item.item_id}: {item.path} — {item.reason}"
        for item in report.invalid_source_references
    ]
    return _list_items(values)


def render_test_cases_html(
    *,
    run_id: str,
    project_name: str,
    generated_at: str,
    run_status: str,
    app_version: str,
    project_summary: ProjectSummary,
    test_points: TestPointSet,
    test_cases: TestCaseSet,
    review_report: ReviewReport,
    test_scope: TestScope,
    revision_count: int,
) -> str:
    """Render a self-contained test report from validated data without an LLM."""

    cases = test_cases.test_cases
    points = test_points.test_points
    analyzer_modules = sorted(
        {module.name for module in project_summary.business_modules},
        key=str.casefold,
    )
    case_modules = sorted({case.module for case in cases}, key=str.casefold)
    point_modules = {point.module for point in points}
    included_modules = sorted(set(case_modules) | point_modules, key=str.casefold)
    priorities = Counter(case.priority for case in cases)
    test_types = Counter(case.test_type for case in cases)
    modules = Counter(case.module for case in cases)
    scope_layers = ["前端" if layer == "frontend" else "后端" for layer in test_scope.layers]
    scope_types = ["功能性测试" if value == "functional" else value for value in test_scope.test_types]
    review_scope = review_report.scope or test_scope
    review_scope_text = (
        f"{review_scope.scope_name}；层级：{', '.join(review_scope.layers)}；"
        f"类型：{', '.join(review_scope.test_types)}"
    )
    failed_notice = (
        '<p class="warning">当前结果已保存，但 Reviewer 未完全通过。</p>'
        if not review_report.passed
        else ""
    )

    template = Template(
        """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src 'none'; font-src 'none'; connect-src 'none'">
  <title>$page_title</title>
  <style>
    :root { color-scheme: light; --ink: #172033; --muted: #667085; --line: #d8dee9; --surface: #f7f9fc; --brand: #3157d5; --ok: #087a55; --warn: #9a3412; }
    * { box-sizing: border-box; }
    body { margin: 0; color: var(--ink); background: #eef2f7; font-family: "Microsoft YaHei", "Segoe UI", sans-serif; line-height: 1.55; }
    main { width: min(1180px, calc(100% - 32px)); margin: 24px auto 56px; }
    header, section { background: #fff; border: 1px solid var(--line); border-radius: 14px; padding: 24px; margin-bottom: 18px; box-shadow: 0 8px 30px rgba(33, 47, 71, .05); }
    h1, h2, h3, h4 { margin-top: 0; }
    h1 { margin-bottom: 8px; font-size: 28px; }
    h2 { font-size: 20px; }
    h3 { margin-bottom: 4px; font-size: 17px; }
    h4 { margin: 18px 0 8px; }
    code { overflow-wrap: anywhere; }
    .subtitle, .muted, .module-name { color: var(--muted); }
    .run-grid, .metrics, .stats-grid { display: grid; gap: 12px; }
    .run-grid { grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); margin-top: 20px; }
    .run-grid div { padding: 12px; background: var(--surface); border-radius: 9px; }
    .run-grid span { display: block; color: var(--muted); font-size: 12px; }
    .metrics { grid-template-columns: repeat(auto-fit, minmax(145px, 1fr)); }
    .metric { padding: 16px; border: 1px solid var(--line); border-radius: 10px; }
    .metric-label { display: block; color: var(--muted); }
    .metric-value { font-size: 24px; }
    .scope-grid, .review-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(270px, 1fr)); gap: 18px; }
    .scope-box { padding: 16px; border-radius: 10px; background: var(--surface); }
    .scope-box ul, .review-grid ul { margin-bottom: 0; }
    .excluded { border-left: 4px solid #d97706; }
    .included { border-left: 4px solid var(--ok); }
    .stats-grid { grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); }
    .stat-card { border: 1px solid var(--line); border-radius: 10px; padding: 16px; }
    .stat-card ul { list-style: none; padding: 0; margin: 0; }
    .stat-card li { display: flex; justify-content: space-between; padding: 5px 0; border-bottom: 1px solid #edf0f5; }
    .warning { padding: 12px 14px; color: var(--warn); background: #fff7ed; border: 1px solid #fed7aa; border-radius: 8px; font-weight: 700; }
    .review-grid > div { padding: 14px; background: var(--surface); border-radius: 9px; }
    .filters { display: grid; grid-template-columns: minmax(220px, 2fr) repeat(3, minmax(140px, 1fr)) auto; gap: 10px; align-items: end; }
    label span { display: block; margin-bottom: 5px; color: var(--muted); font-size: 12px; }
    input, select, button { width: 100%; min-height: 40px; border: 1px solid #b9c2d0; border-radius: 8px; padding: 8px 10px; background: #fff; color: var(--ink); }
    button { cursor: pointer; background: var(--brand); color: #fff; border-color: var(--brand); font-weight: 700; }
    .result-count { margin: 14px 0; color: var(--muted); }
    .test-case { padding: 20px; margin: 12px 0; border: 1px solid var(--line); border-radius: 11px; }
    .test-case[hidden] { display: none; }
    .case-heading { display: flex; justify-content: space-between; gap: 16px; }
    .case-id { color: var(--brand); font-weight: 700; }
    .badges { display: flex; gap: 7px; align-items: start; }
    .badge { display: inline-block; padding: 3px 8px; border-radius: 99px; background: #e8edff; color: #2946a5; font-size: 12px; white-space: nowrap; }
    .priority-p0 { background: #fee2e2; color: #b42318; }
    .priority-p1 { background: #ffedd5; color: #9a3412; }
    .priority-p2 { background: #dcfce7; color: #087a55; }
    .case-details { display: grid; grid-template-columns: 90px 1fr; gap: 7px 12px; }
    .case-details dt { color: var(--muted); font-weight: 700; }
    .case-details dd { margin: 0; }
    .references { padding-left: 20px; }
    .references li { margin-bottom: 6px; }
    .references span { display: block; color: var(--muted); }
    .table-wrap { overflow-x: auto; }
    table { width: 100%; border-collapse: collapse; }
    th, td { padding: 10px; text-align: left; border-bottom: 1px solid var(--line); vertical-align: top; }
    th { background: var(--surface); }
    .empty { color: var(--muted); }
    @media (max-width: 820px) { .filters { grid-template-columns: 1fr 1fr; } .case-heading { display: block; } .badges { margin-top: 8px; } }
    @media (max-width: 520px) { main { width: min(100% - 18px, 1180px); } header, section { padding: 16px; } .filters { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
<main>
  <header>
    <p class="subtitle">AI Testing Workbench 离线测试资产报告</p>
    <h1>$project_name</h1>
    <div class="run-grid">
      <div><span>Run ID</span><strong>$run_id</strong></div>
      <div><span>生成时间</span><strong>$generated_at</strong></div>
      <div><span>报告生成时运行状态</span><strong>$run_status</strong></div>
      <div><span>Workbench / Schema</span><strong>v$app_version / $schema_version</strong></div>
      <div><span>Reviewer</span><strong>$review_score / $review_passed</strong></div>
      <div><span>Revision Count</span><strong>$revision_count</strong></div>
    </div>
  </header>

  <section aria-labelledby="metrics-title">
    <h2 id="metrics-title">结果概览</h2>
    <div class="metrics">$metric_cards</div>
  </section>

  <section aria-labelledby="scope-title">
    <h2 id="scope-title">测试范围</h2>
    <div class="scope-grid">
      <div class="scope-box included"><h3>当前报告覆盖</h3><ul>
        <li>层级：$scope_layers</li><li>类型：$scope_types</li><li>Analyzer 识别模块：$analyzer_modules</li><li>纳入测试的模块：$included_modules</li>
      </ul></div>
      <div class="scope-box excluded"><h3>当前阶段暂不包含</h3><ul>
        <li>后端 API 测试</li><li>权限测试</li><li>边界测试</li><li>安全测试</li><li>数据库测试</li><li>自动化脚本执行</li>
      </ul><p>以上属于后续版本范围，不应视为当前报告的遗漏缺陷。</p></div>
    </div>
  </section>

  <section aria-labelledby="stats-title">
    <h2 id="stats-title">确定性统计</h2>
    <div class="stats-grid">
      <div class="stat-card"><h3>按模块</h3><ul>$module_stats</ul></div>
      <div class="stat-card"><h3>按优先级</h3><ul>$priority_stats</ul></div>
      <div class="stat-card"><h3>按测试类型</h3><ul>$type_stats</ul></div>
    </div>
  </section>

  <section aria-labelledby="review-title">
    <h2 id="review-title">Review 结果</h2>
    $failed_notice
    <p><strong>Coverage Score：</strong>$review_score　<strong>Passed：</strong>$review_passed　<strong>Revision Count：</strong>$revision_count</p>
    <p><strong>评审范围：</strong>$review_scope</p>
    <p class="muted">以下内容为 review_report.json 中的原始评审记录；范围外建议不等同于当前缺陷。</p>
    <div class="review-grid">
      <div><h3>Missing Modules</h3><ul>$missing_modules</ul></div>
      <div><h3>Missing Scenarios</h3><ul>$missing_scenarios</ul></div>
      <div><h3>Duplicate Case IDs</h3><ul>$duplicate_case_ids</ul></div>
      <div><h3>Duplicate Point IDs</h3><ul>$duplicate_point_ids</ul></div>
      <div><h3>Duplicate Cases</h3><ul>$duplicate_cases</ul></div>
      <div><h3>Invalid Source References</h3><ul>$invalid_sources</ul></div>
      <div><h3>Revision Instructions</h3><ul>$revision_instructions</ul></div>
      <div><h3>Out Of Scope</h3><ul>$out_of_scope</ul></div>
    </div>
  </section>

  <section aria-labelledby="points-title">
    <h2 id="points-title">测试点（$point_count）</h2>
    <div class="table-wrap"><table><thead><tr><th>Point ID</th><th>模块</th><th>标题</th><th>类型</th><th>优先级</th></tr></thead><tbody>$test_points</tbody></table></div>
  </section>

  <section aria-labelledby="cases-title">
    <h2 id="cases-title">测试用例（$case_count）</h2>
    <div class="filters" aria-label="测试用例筛选">
      <label><span>关键词</span><input id="case-search" type="search" placeholder="搜索 case_id、标题或模块"></label>
      <label><span>模块</span><select id="module-filter"><option value="">全部模块</option>$module_options</select></label>
      <label><span>优先级</span><select id="priority-filter"><option value="">全部优先级</option>$priority_options</select></label>
      <label><span>测试类型</span><select id="type-filter"><option value="">全部类型</option>$type_options</select></label>
      <button id="clear-filters" type="button">清空筛选</button>
    </div>
    <p class="result-count">当前显示 <strong id="visible-case-count">$case_count</strong> / $case_count 条用例</p>
    <div id="test-case-list">$test_cases</div>
  </section>
</main>
<script>
(() => {
  "use strict";
  const cards = Array.from(document.querySelectorAll(".test-case"));
  const search = document.getElementById("case-search");
  const moduleFilter = document.getElementById("module-filter");
  const priorityFilter = document.getElementById("priority-filter");
  const typeFilter = document.getElementById("type-filter");
  const count = document.getElementById("visible-case-count");
  const clear = document.getElementById("clear-filters");

  function applyFilters() {
    const keyword = search.value.trim().toLocaleLowerCase();
    let visible = 0;
    cards.forEach((card) => {
      const matches = (!keyword || card.dataset.search.includes(keyword))
        && (!moduleFilter.value || card.dataset.module === moduleFilter.value)
        && (!priorityFilter.value || card.dataset.priority === priorityFilter.value)
        && (!typeFilter.value || card.dataset.testType === typeFilter.value);
      card.hidden = !matches;
      if (matches) visible += 1;
    });
    count.textContent = String(visible);
  }

  [search, moduleFilter, priorityFilter, typeFilter].forEach((control) => {
    control.addEventListener("input", applyFilters);
    control.addEventListener("change", applyFilters);
  });
  clear.addEventListener("click", () => {
    search.value = "";
    moduleFilter.value = "";
    priorityFilter.value = "";
    typeFilter.value = "";
    applyFilters();
  });
})();
</script>
</body>
</html>
"""
    )
    return template.substitute(
        page_title=_text(f"{project_name} 测试用例报告"),
        project_name=_text(project_name),
        run_id=_text(run_id),
        generated_at=_text(generated_at),
        run_status=_text(run_status),
        app_version=_text(app_version),
        schema_version=_text(HTML_REPORT_SCHEMA_VERSION),
        review_score=_text(review_report.coverage_score),
        review_passed=_text(str(review_report.passed).lower()),
        revision_count=_text(revision_count),
        metric_cards=_metric_cards(len(cases), len(points), review_report, revision_count),
        scope_layers=_text("、".join(scope_layers)),
        scope_types=_text("、".join(scope_types)),
        analyzer_modules=_text("、".join(analyzer_modules) or "无"),
        included_modules=_text("、".join(included_modules) or "无"),
        module_stats=_stat_rows(modules),
        priority_stats=_stat_rows(priorities, include_priorities=True),
        type_stats=_stat_rows(test_types),
        failed_notice=failed_notice,
        review_scope=_text(review_scope_text),
        missing_modules=_list_items(review_report.missing_modules),
        missing_scenarios=_list_items(review_report.missing_scenarios),
        duplicate_case_ids=_list_items(review_report.duplicate_case_ids),
        duplicate_point_ids=_list_items(review_report.duplicate_point_ids),
        duplicate_cases=_list_items(review_report.duplicate_cases),
        invalid_sources=_invalid_sources(review_report),
        revision_instructions=_list_items(review_report.revision_instructions),
        out_of_scope=_list_items(review_report.out_of_scope),
        point_count=len(points),
        test_points=_test_points(test_points),
        case_count=len(cases),
        module_options=_options(case_modules),
        priority_options=_options(sorted(priorities)),
        type_options=_options(sorted(test_types)),
        test_cases=_test_cases(test_cases),
    )
