# Project Context

## 项目简介

这是一个正在持续开发的 AI Testing Workbench 项目，当前项目名为 `ai-testing-workbench`，Python 包名为 `testing_workbench`。

项目当前使用 Python 3.12、LangGraph、Pydantic、PyYAML 和 python-dotenv，目标是以安全、可审计的方式分析本地被测项目并生成测试资产。

本文档用于记录项目背景、已经完成的工作、当前状态以及需要在后续对话中继续使用的上下文。

本文档不是固定需求文档，也不代表项目未来只能按照已有方案开发。后续开发方向以用户最新确认的要求为准。

## 当前状态

项目第一阶段骨架已经完成并通过测试。

当前只实现无 LLM 的确定性项目扫描流程，没有接入 DeepSeek、FastAPI、Streamlit 或自动测试执行能力，也不会修改被测项目源码。

当前 LangGraph 工作流为：

```text
START
  → initialize_run
  → validate_workspace
  → scan_project
  → write_scan_artifacts
  → finalize_run
  → END
```

项目具体状态仍应结合当前代码、`README.md`、测试文件、运行生成物和 Git 记录确认。

## 已完成内容

以下内容已经实际实现并验证：

- 创建了精简的 Python 项目结构和 `pyproject.toml`。
- Python 版本范围配置为 `>=3.12,<3.14`。
- 实现了 YAML 配置和 `.env` 读取。
- 配置中区分了 `workspace.allowed_parent` 和本次运行的 workspace。
- 安全相关路径配置不能通过 `.env` 扩大。
- 实现了精简的 LangGraph `TestingState`。
- 实现了 Workspace 路径安全校验：
  - workspace 必须位于配置的 `allowed_parent` 下；
  - 拒绝 `..` 路径穿越；
  - 文件工具拒绝绝对路径、盘符路径和越界路径；
  - 路径边界使用规范化路径和 `commonpath` 判断，不使用字符串 `startswith`；
  - 扫描时不跟随 symlink 或 Windows Junction。
- 实现了只读 Workspace 工具：
  - `list_files`；
  - `read_file`；
  - `search_code`。
- 实现了受限的 `write_artifact` 工具。
- 单个文本文件读取硬上限为 50KB。
- 默认忽略 `node_modules`、`.git`、`dist`、`build` 和 `coverage`。
- 默认拒绝读取 `.env`、密钥、证书和常见数据库数据文件。
- `search_code` 使用纯 Python，不执行 Bash、PowerShell、`rg` 或未知脚本。
- Artifact 根目录配置为当前项目的 `artifacts/`，运行时动态生成：

  ```text
  artifacts/<project_name>/runs/<run_id>/
  ```

- 项目名会经过安全清洗，不直接使用未经处理的用户输入作为目录名。
- 实现了纯 Python Project Scanner，当前只识别代码结构，不声称理解业务模块。
- Scanner 当前可以识别：
  - 项目目录结构；
  - 语言和框架；
  - manifests 和 package scripts；
  - 入口文件；
  - 后端 routes、controllers、models、migrations；
  - 前端页面、components、services；
  - 已有测试文件。
- 实现了 JSONL trajectory 执行日志。
- 使用统一步骤包装器记录节点开始、完成、失败和耗时。
- 流程开始时立即创建 `run.json` 和 `trajectory.jsonl`。
- 每个步骤都会原子更新 `run.json`。
- 中途失败时会保留失败步骤、错误类型和安全错误摘要。
- 成功运行会生成：
  - `run.json`；
  - `trajectory.jsonl`；
  - `project_manifest.json`；
  - `execution_summary.json`。
- 已编写 pytest 测试，覆盖核心路径安全、文件工具、Artifact 隔离、Scanner、成功工作流和失败记录。
- 当前测试结果为 `6 passed`，代码覆盖率为 86%。
- 已使用以下真实项目完成只读 smoke scan：

  ```text
  D:\工作\agent\practise-projects\realworld
  ```

- 真实扫描识别了 166 个安全文件，以及 Express、Sequelize、React、Vite、后端分层和前端 routes/components/services。
- RealWorld 扫描前后 Git 状态一致，Workbench 没有修改被测项目。
- RealWorld 在扫描前已经存在以下未提交修改，扫描后没有新增变化：
  - `package.json`；
  - `package-lock.json`。
- 已完成 `README.md`，包含安装、配置、运行、安全边界、生成物和测试说明。

## 当前正在处理的内容

- 第一阶段已经完成，目前没有正在实施的固定任务。
- 以用户当前对话中的最新要求为准。

## 重要历史背景

- 项目最初曾讨论过基于 `agent-service-toolkit` 实现，但该方向后来被明确放弃。
- 当前项目是从空目录独立创建的，不基于 `agent-service-toolkit`，也不直接复制 Trae Agent。
- 项目只参考了 Trae Agent 的部分设计思想，包括模块化工具、YAML 配置、trajectory 执行日志和步骤摘要。
- 第一阶段明确采用固定 LangGraph Workflow，而不是自主多 Agent。
- 第一阶段明确不接入 LLM，先验证安全、确定性的扫描闭环。
- 曾讨论过后续可能加入 Project Analyzer、Test Designer、Test Reviewer、Review 修订循环、FastAPI 和简单页面，但这些都不是当前已经确认实施的功能，不能视为现有能力或永久要求。
- 后续如果接入 DeepSeek，之前确认的兼容思路是模型返回普通 JSON 文本，再使用 `json.loads` 和 Pydantic 本地校验；不使用 `response_format` 或 `with_structured_output`。该内容目前尚未实现。
- Scanner 与未来 Analyzer 的职责需要保持区分：
  - Scanner 发现代码结构；
  - 未来的 Analyzer 才负责理解注册、登录、文章、评论等业务含义。

## 已知问题

- 项目依赖本次安装到了当前全局 Python 3.12 环境，而不是项目独立虚拟环境。
- pip 报告当前全局环境存在 `wsproto` 与 `h11` 的版本冲突。Workbench 当前测试和扫描不受影响，但后续开发建议按 `README.md` 创建并使用项目独立 `.venv`。
- 当前测试没有把 UNC 路径、Windows Junction 创建、原子写入异常恢复和大规模项目性能测试作为阻塞项。
- 当前没有 LLM、API 服务、复杂前端、自动执行测试或源码编辑能力。
- 当前工作目录在项目创建时不是 Git 仓库；是否初始化 Git 应由用户后续决定。

## 最近一次工作交接

### 日期

2026-07-15

### 本次完成

- 从空目录创建了 AI Testing Workbench 第一阶段项目骨架。
- 实现并验证了 Workspace 安全边界、只读文件工具、Artifact 写入、Project Scanner、trajectory 和最小 LangGraph 工作流。
- 完成 pytest 测试、覆盖率检查、README 和真实 RealWorld 只读 smoke scan。
- 创建本 `PROJECT_CONTEXT.md`，用于后续对话交接。

### 尚未完成

- 没有接入任何 LLM。
- 没有实现 Project Analyzer、Test Designer、Test Reviewer 或测试计划生成。
- 没有实现 Review 条件循环。
- 没有实现 FastAPI 或 Streamlit 页面。
- 没有执行 RealWorld 的自动化测试，也没有启动其服务或连接数据库。
- 没有初始化 Git 仓库。

以上内容只表示当前尚未实现，不代表已经确认下一步一定实施。

### 下一次继续时需要注意

- 开始工作前先读取本文件、`README.md`、当前代码和测试，不要只依赖历史对话。
- 不要修改 `D:\工作\agent\practise-projects\realworld` 中的源码。
- 所有被测项目读取必须继续受 `allowed_parent` 和 workspace 相对路径规则约束。
- 所有生成物必须继续写入 Workbench 自己的 `artifacts/`，不能写进被测项目。
- RealWorld 当前已有 `package.json` 和 `package-lock.json` 的用户修改，不要覆盖、还原或误认为是 Workbench 产生的修改。
- 后续若增加 LLM，应继续保持 Scanner 的确定性职责，并控制送入模型的源码范围和大小。
- 后续更新本文件时，只记录实际完成并验证的事实、当前问题和必要交接信息；不要把临时讨论或未确认方案写成永久要求。
