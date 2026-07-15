# AI Testing Workbench

AI Testing Workbench 是一个从零构建的测试分析工作台。当前第一阶段不接入 LLM，使用 LangGraph `StateGraph` 编排一条安全、确定性的项目扫描流程：

```text
START
  -> initialize_run
  -> validate_workspace
  -> scan_project
  -> write_scan_artifacts
  -> finalize_run
  -> END
```

第一阶段只读取指定 workspace，绝不修改被测项目。所有输出写入本项目的 `artifacts/<project>/runs/<run_id>/`。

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

artifacts:
  root: artifacts
```

`allowed_parent` 是 workspace 访问上限，命令行传入的项目必须是它的子目录。`.env` 不能覆盖 allowed parent、artifact root、忽略规则或文件读取上限。

如需本地环境变量：

```powershell
Copy-Item .env.example .env
```

第一阶段仅使用 `WORKBENCH_LOG_LEVEL`。`DEEPSEEK_API_KEY` 是后续 LLM 阶段的预留项。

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
         └─ execution_summary.json
```

- `run.json`：当前状态、步骤、错误摘要和文件索引。
- `trajectory.jsonl`：节点开始、完成、失败及耗时事件。
- `project_manifest.json`：确定性扫描得到的代码结构。
- `execution_summary.json`：供终端或未来页面展示的步骤摘要。

Scanner 只识别代码结构，例如 routes、controllers、models、前端页面、组件、服务、框架和入口文件；它不声称理解注册、登录、文章等业务模块。业务理解留给后续 LLM Project Analyzer。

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

测试使用 pytest 临时目录构造微型全栈 fixture，不默认读取真实 RealWorld。覆盖 workspace 越界、路径穿越、敏感文件、大文件、artifact 隔离、结构扫描、成功流程和失败轨迹保留。

## 当前范围与下一阶段

当前没有 LLM、FastAPI、Streamlit、自动执行测试、Shell 工具或源码编辑能力。

下一阶段计划加入受控源码摘录和 Project Analyzer。模型返回普通 JSON 文本后，只使用 `json.loads` 和 Pydantic 在本地校验，不使用 `response_format` 或 `with_structured_output`。
