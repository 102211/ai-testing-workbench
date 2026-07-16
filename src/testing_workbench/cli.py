from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from testing_workbench.config import load_settings
from testing_workbench.llm import DeepSeekLLM
from testing_workbench.workflow import run_workflow


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Scan a project with the AI Testing Workbench")
    parser.add_argument(
        "--workspace",
        type=Path,
        help="Absolute project path under the configured allowed_parent",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings()
    llm = DeepSeekLLM(settings.model, settings.llm)
    state = run_workflow(settings, args.workspace, llm=llm)
    output = {
        "run_id": state["run_id"],
        "status": state["status"],
        "current_step": state["current_step"],
        "run_directory": state["run_directory"],
        "generated_files": state.get("generated_files", []),
        "errors": state.get("errors", []),
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if state["status"] == "completed" else 1
