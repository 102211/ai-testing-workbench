from __future__ import annotations

from testing_workbench.html_renderer import render_test_cases_html
from testing_workbench.schemas import (
    ProjectSummary,
    ReviewReport,
    TestCaseSet as CaseSet,
    TestPointSet as PointSet,
    TestScope as ScopeModel,
)


def _project_summary(project_name: str = "realworld") -> ProjectSummary:
    return ProjectSummary.model_validate(
        {
            "project_name": project_name,
            "architecture": {"frontend": [], "backend": [], "database": []},
            "business_modules": [],
            "api_endpoints": [],
            "ui_pages": [],
            "business_flows": [],
            "permission_rules": [],
            "risk_areas": [],
            "source_references": [],
        }
    )


def _scope() -> ScopeModel:
    return ScopeModel.model_validate(
        {
            "scope_name": "frontend-functional-mvp",
            "layers": ["frontend"],
            "test_types": ["functional"],
            "max_modules": 3,
            "max_test_points": 8,
            "max_test_cases": 10,
            "max_steps_per_case": 5,
            "max_output_tokens": 4096,
        }
    )


def _points(title: str = "正确登录") -> PointSet:
    return PointSet.model_validate(
        {
            "test_points": [
                {
                    "point_id": "TP-LOGIN-001",
                    "module": "用户登录",
                    "title": title,
                    "test_type": "functional",
                    "priority": "P0",
                    "source_references": [
                        {
                            "path": "frontend/src/routes/Login.jsx",
                            "reason": "定义登录表单",
                        }
                    ],
                },
                {
                    "point_id": "TP-ARTICLE-001",
                    "module": "文章管理",
                    "title": "查看文章",
                    "test_type": "functional",
                    "priority": "P1",
                    "source_references": [
                        {
                            "path": "frontend/src/routes/Article.jsx",
                            "reason": "定义文章页面",
                        }
                    ],
                },
            ]
        }
    )


def _cases(title: str = "正确账号登录成功") -> CaseSet:
    return CaseSet.model_validate(
        {
            "test_cases": [
                {
                    "case_id": "TC-LOGIN-001",
                    "module": "用户登录",
                    "title": title,
                    "priority": "P0",
                    "test_type": "functional",
                    "precondition": "存在已注册用户",
                    "steps": ["打开登录页", "输入账号并提交"],
                    "expected_result": "进入已登录状态",
                    "source_references": [
                        {
                            "path": "frontend/src/routes/Login.jsx",
                            "reason": "定义登录表单和提交操作",
                        }
                    ],
                },
                {
                    "case_id": "TC-ARTICLE-001",
                    "module": "文章管理",
                    "title": "打开文章详情",
                    "priority": "P1",
                    "test_type": "functional",
                    "precondition": "文章列表存在文章",
                    "steps": ["打开首页", "选择一篇文章"],
                    "expected_result": "显示文章详情",
                    "source_references": [
                        {
                            "path": "frontend/src/routes/Article.jsx",
                            "reason": "定义文章详情展示",
                        }
                    ],
                },
            ]
        }
    )


def _review(*, passed: bool = True) -> ReviewReport:
    return ReviewReport.model_validate(
        {
            "coverage_score": 88 if passed else 72,
            "passed": passed,
            "missing_modules": [],
            "missing_scenarios": [],
            "duplicate_case_ids": [],
            "duplicate_point_ids": [],
            "duplicate_cases": [],
            "invalid_source_references": [],
            "revision_instructions": [],
            "revision_count": 1,
            "scope": _scope().model_dump(mode="json"),
            "out_of_scope": ["layer:backend", "test_type:api"],
        }
    )


def _render(
    *,
    project_name: str = "realworld",
    points: PointSet | None = None,
    cases: CaseSet | None = None,
    review: ReviewReport | None = None,
) -> str:
    return render_test_cases_html(
        run_id="run_20260717_test",
        project_name=project_name,
        generated_at="2026-07-17T00:00:00+00:00",
        run_status="running",
        app_version="0.2.0",
        project_summary=_project_summary(project_name),
        test_points=points or _points(),
        test_cases=cases or _cases(),
        review_report=review or _review(),
        test_scope=_scope(),
        revision_count=1,
    )


def test_html_contains_report_data_statistics_scope_and_controls():
    html = _render()

    assert "realworld" in html
    assert "run_20260717_test" in html
    assert "前端" in html and "功能性测试" in html
    assert "后端 API 测试" in html and "自动化脚本执行" in html
    assert "TP-LOGIN-001" in html and "TC-LOGIN-001" in html
    assert "88" in html and "true" in html
    assert "frontend/src/routes/Login.jsx" in html
    assert "定义登录表单和提交操作" in html
    assert "测试点（2）" in html and "测试用例（2）" in html
    assert "用户登录</span><strong>1</strong>" in html
    assert "P0</span><strong>1</strong>" in html
    assert "P1</span><strong>1</strong>" in html
    assert "P2</span><strong>0</strong>" in html
    assert "functional</span><strong>2</strong>" in html
    assert 'id="case-search"' in html
    assert 'id="module-filter"' in html
    assert 'id="priority-filter"' in html
    assert 'id="type-filter"' in html
    assert 'id="clear-filters"' in html
    assert 'id="visible-case-count">2' in html
    assert '<option value="functional">functional</option>' in html
    assert '<option value="api">api</option>' not in html


def test_html_is_self_contained_and_escapes_untrusted_text():
    payload = '<script>alert(1)</script><img src=x onerror=alert(2)>'
    cases = _cases(title=payload)
    html = _render(project_name=payload, points=_points(title=payload), cases=cases)

    assert payload not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;img src=x onerror=alert(2)&gt;" in html
    assert "<img" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "<link" not in html.casefold()
    assert "connect-src 'none'" in html
    assert "innerHTML" not in html


def test_html_shows_empty_review_lists_and_failed_review_warning():
    html = _render(review=_review(passed=False))

    assert "当前结果已保存，但 Reviewer 未完全通过。" in html
    assert "72" in html and "false" in html
    assert html.count('<li class="empty">无</li>') >= 7
    assert "范围外建议不等同于当前缺陷" in html


def test_html_rendering_is_deterministic_for_identical_inputs():
    assert _render() == _render()
