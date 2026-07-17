# Project Context Instructions

在处理本项目中的任务之前，请先阅读：

- `PROJECT_CONTEXT.md`
- `README.md`
- 与当前任务直接相关的源码、配置文件和测试文件

## 上下文使用原则

- `PROJECT_CONTEXT.md` 用于记录项目背景、历史进展和重要上下文。
- 历史内容仅用于帮助理解项目，不代表永久不变的开发要求。
- 用户在当前对话中提出的最新要求优先于历史上下文。
- 不要将过去的计划自动视为当前仍需执行的任务。
- 不要根据历史内容擅自确定项目未来的开发方向。
- 当文档描述与当前代码不一致时，以当前代码和用户最新说明为准。
- 回答项目现状之前，应先检查实际文件，不要只依赖历史总结。
- 除非用户明确要求，否则不要修改 `PROJECT_CONTEXT.md`。
- 对不确定的信息，应明确说明或询问用户，不要自行补全。

## Word 开发日志

- 每次修改源码、配置、测试或项目文档时，都要同步更新 `docs/development_log_entries.yaml`。
- 日志只记录实际完成的改动、改动目的、产出、验证结果和总结，不记录未确认方案。
- 更新 YAML 后运行 `python scripts/generate_development_log.py`，重新生成 `docs/AI_Testing_Workbench_开发日志.docx`。
- 提交或交付前确认 YAML 与 Word 文档内容一致，且日志中不包含 API Key、完整 Prompt、完整模型响应或敏感源码。
