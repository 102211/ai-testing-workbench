# AI Testing Workbench v0.2.0

AI Testing Workbench 是一个从零构建的测试分析工作台。当前已接入受控的 Project Analyzer，使用 LangGraph `StateGraph` 编排固定流程：

```text
START
  -> initialize_run
  -> validate_workspace
  -> scan_project
  -> build_project_context
  -> write_context_artifacts
  -> analyze_project
  -> write_summary_artifacts
  -> design_tests
  -> review_tests
       | score < 85 and revision_count < configured max_revisions
       +-> prepare_revision -> design_tests
       | otherwise
       +-> write_test_artifacts
  -> generate_html_report
  -> finalize_run
  -> END
```

工作流只读取指定 workspace，绝不修改被测项目。Context Builder 使用确定性 Python 逻辑选择受限源码，Project Analyzer 使用注入式 LLM 生成经过 Pydantic 和来源路径校验的摘要。所有输出写入本项目的 `artifacts/<project>/runs/<run_id>/`。

## 环境要求

- Python 3.12 或 3.13
- Windows 是当前主要运行环境
- 被测 RealWorld 默认位于 `D:/工作/agent/practise-projects/realworld`

## 安装

建议使用独立虚拟环境：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

## 配置

安全配置位于 `config/default.yaml`：

```yaml
workspace:
  allowed_parent: "D:/工作/agent/practise-projects"
  default_project: "realworld"
  max_file_size_kb: 50

context:
  max_files: 12
  max_chars_per_file: 4000
  max_total_chars: 20000

llm:
  timeout_seconds: 180
  max_retries: 2

review:
  passing_score: 85
  max_revisions: 1

test_design:
  scope_name: frontend-functional-mvp
  layers: [frontend]
  test_types: [functional]
  max_modules: 3
  max_test_points: 8
  max_test_cases: 10
  max_steps_per_case: 5
  max_output_tokens: 4096

artifacts:
  root: artifacts
```

`allowed_parent` 是 workspace 访问上限，命令行传入的项目必须是它的子目录。`.env` 不能覆盖 allowed parent、artifact root、忽略规则或文件读取上限。

如需本地环境变量：

```powershell
Copy-Item .env.example .env
```

在本地 `.env` 中填写模型配置：

```dotenv
DEEPSEEK_API_KEY=你的_API_Key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_TIMEOUT_SECONDS=180
DEEPSEEK_MAX_RETRIES=2
```

`.env` 已被 Git 忽略，API Key 不会写入 State、trajectory 或生成物。模型调用使用普通文本响应，再由 `json.loads` 和 Pydantic 本地校验；不使用 `response_format` 或 `with_structured_output`。

DeepSeek 使用 OpenAI 兼容 Python SDK。超时和连接类错误由 SDK 在
`max_retries` 范围内处理，Workbench 不再叠加外层重试。当前一次请求超时为
180 秒、最多重试 2 次；如仍不足，可以把超时提高到 300 秒，但不建议设置为无限等待。

## 运行

扫描默认项目：

```powershell
python -m testing_workbench
```

显式指定 allowed parent 下的项目：

```powershell
python -m testing_workbench --workspace "D:\工作\agent\practise-projects\realworld"
```

成功后终端输出 `run_id`、状态、run 目录和生成文件。

## 生成物

每次执行创建独立目录：

```text
artifacts/
└─ realworld/
   └─ runs/
      └─ run_<timestamp>_<id>/
         ├─ run.json
         ├─ trajectory.jsonl
         ├─ project_manifest.json
         ├─ project_context.json
         ├─ project_summary.json
         ├─ project_summary.md
         ├─ test_points.json
         ├─ test_cases.json
         ├─ review_report.json
         ├─ review_report.md
         ├─ test_cases.html
         └─ execution_summary.json
```

- `run.json`：当前状态、步骤、错误摘要和文件索引。
- `trajectory.jsonl`：节点开始、完成、失败及耗时事件。
- `project_manifest.json`：确定性扫描得到的代码结构。
- `project_context.json`：按固定优先级选择的受限源码上下文，当前最多 12 个文件、单文件 4000 字符、总计 20000 字符。
- `project_summary.json`：LLM 生成并经 Pydantic 与来源路径校验的项目分析。
- `project_summary.md`：由 Python 根据 JSON 摘要确定性渲染的 Markdown。
- `test_points.json`：Test Designer 生成并经 Pydantic 校验的测试点。
- `test_cases.json`：包含步骤、预期结果、优先级、类型和来源的详细测试用例。
- `review_report.json`：最终覆盖得分、通过状态、缺失项、重复 ID、非法来源和修订意见。
- `review_report.md`：由 Python 根据最终 Review JSON 确定性渲染的报告。
- `test_cases.html`：由 Python 根据已校验 JSON 确定性生成的离线测试报告，包含范围说明、统计、Review、测试点、测试用例以及本地搜索和筛选。
- `execution_summary.json`：供终端或未来页面展示的步骤摘要和最终生成文件清单。

HTML 不调用模型，不包含源码正文，也不依赖服务器、CDN、在线字体或外部 JavaScript。
运行完成后可以直接在文件管理器中双击 `test_cases.html`，也可以使用：

```powershell
Start-Process "artifacts\realworld\runs\<run_id>\test_cases.html"
```

Scanner 只识别代码结构；Context Builder 只选择并截断安全文件；Project Analyzer 只能依据 Context Builder 提供的文件内容理解业务。所有模型来源引用必须精确匹配 `project_context.json` 中的路径。

`project_manifest.json` 和 `project_context.json` 会在调用模型前写入。即使模型超时或返回无效结果，这两个诊断文件也会保留。

Test Reviewer 以 85 分为通过线。低于通过线时，工作流会把 Reviewer 的
`revision_instructions`、上一轮测试点和测试用例交回 Designer。当前 MVP 最多执行
一次修订；修订后即使仍未通过，也会保存当前资产并在报告中标记
`passed=false`。

当前默认范围是 `frontend-functional-mvp`：只分析前端上下文，只生成
`functional` 类型测试，最多覆盖 3 个模块、生成 8 个测试点和 10 条测试用例，
每条用例最多 5 个步骤。后端、API、异常、边界和权限覆盖暂列为范围外内容，
Reviewer 不应因这些未覆盖项扣分。完整项目模式所支持的测试类型仍限定为
`functional`、`exception`、`boundary`、`permission`、`api`、`ui`，优先级仅允许
`P0`、`P1`、`P2`。

## 安全边界

- workspace 必须位于配置的 `allowed_parent` 下。
- 文件工具只接受 workspace 相对路径。
- 拒绝绝对路径、盘符路径和 `..` 路径穿越。
- 不跟随逃逸 workspace 的 symlink 或 Windows Junction。
- 忽略 `node_modules`、`.git`、`dist`、`build`、`coverage`。
- 拒绝 `.env`、密钥、证书和常见数据库数据文件。
- 单个文本文件最多读取 50KB。
- `search_code` 使用纯 Python，不执行 Bash、PowerShell、`rg` 或未知脚本。
- artifact 工具只能写入当前 run 目录，且 artifact 根目录与 workspace 必须分离。

## 测试

```powershell
python -m pytest
```

测试使用 pytest 临时目录构造微型全栈 fixture，不默认读取真实 RealWorld。覆盖 workspace 越界、路径穿越、敏感文件、大文件、artifact 隔离、结构扫描、成功流程、HTML 转义与统计、生成文件一致性和失败轨迹保留。

## 开发日志

结构化日志源文件位于 `docs/development_log_entries.yaml`，Word 版本位于
`docs/AI_Testing_Workbench_开发日志.docx`。每次修改代码、配置、测试或文档后，
同步更新 YAML 并重新生成 Word 文档：

```powershell
python scripts/generate_development_log.py
```

Word 日志记录每次改动的目的、涉及文件、产出、验证结果和总结，不记录 API Key、
完整 Prompt、完整模型响应或敏感源码。

## 当前范围

当前仅支持前端功能性 MVP 和离线 HTML 测试资产报告。当前没有后端/API 测试扩展、FastAPI、Streamlit、自动执行测试、Shell 工具或源码编辑能力。
