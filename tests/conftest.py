from __future__ import annotations

import json
from pathlib import Path

import pytest

from testing_workbench.config import load_settings


@pytest.fixture
def project_environment(tmp_path: Path):
    allowed_parent = tmp_path / "projects"
    workspace = allowed_parent / "realworld"
    backend = workspace / "backend"
    frontend = workspace / "frontend"
    (backend / "routes").mkdir(parents=True)
    (backend / "controllers").mkdir()
    (backend / "models").mkdir()
    (frontend / "src" / "routes").mkdir(parents=True)
    (frontend / "src" / "components").mkdir()
    (frontend / "src" / "services").mkdir()
    (workspace / "node_modules" / "ignored").mkdir(parents=True)

    (workspace / "package.json").write_text(
        json.dumps({"scripts": {"test": "vitest"}}), encoding="utf-8"
    )
    (workspace / "README.md").write_text(
        "# Fixture RealWorld\nA bounded full-stack fixture.\n", encoding="utf-8"
    )
    (backend / "package.json").write_text(
        json.dumps(
            {
                "dependencies": {"express": "4", "sequelize": "6"},
                "scripts": {"start": "node index.js"},
            }
        ),
        encoding="utf-8",
    )
    (frontend / "package.json").write_text(
        json.dumps(
            {
                "dependencies": {"react": "18"},
                "devDependencies": {"vite": "4"},
            }
        ),
        encoding="utf-8",
    )
    (backend / "index.js").write_text("require('express')\n", encoding="utf-8")
    (backend / "routes" / "users.js").write_text("router.post('/login')\n", encoding="utf-8")
    (backend / "controllers" / "users.js").write_text("function login() {}\n", encoding="utf-8")
    (backend / "models" / "User.js").write_text("class User {}\n", encoding="utf-8")
    (frontend / "src" / "main.jsx").write_text("import React from 'react'\n", encoding="utf-8")
    (frontend / "src" / "routes" / "Home.jsx").write_text("export default Home\n", encoding="utf-8")
    (frontend / "src" / "components" / "Nav.jsx").write_text("export default Nav\n", encoding="utf-8")
    (frontend / "src" / "services" / "api.js").write_text("export const api = {}\n", encoding="utf-8")
    (workspace / ".env").write_text("SECRET=hidden\n", encoding="utf-8")
    (workspace / "node_modules" / "ignored" / "file.js").write_text("ignored\n", encoding="utf-8")

    project_root = tmp_path / "workbench"
    (project_root / "config").mkdir(parents=True)
    config_path = project_root / "config" / "default.yaml"
    config_path.write_text(
        f"""app:
  name: ai-testing-workbench
workspace:
  allowed_parent: {allowed_parent.as_posix()!r}
  default_project: realworld
  max_file_size_kb: 50
scanner:
  ignored_directories: [node_modules, .git, dist, build, coverage]
  denied_file_patterns: [.env, '.env.*', '*.key', '*.db', '*.sqlite']
artifacts:
  root: artifacts
""",
        encoding="utf-8",
    )
    settings = load_settings(config_path, project_root=project_root)
    return settings, workspace, allowed_parent, project_root


@pytest.fixture
def valid_summary_payload():
    reference = {
        "path": "backend/routes/users.js",
        "reason": "Defines the observed login route",
    }
    return {
        "project_name": "realworld",
        "architecture": {
            "frontend": [],
            "backend": [
                {
                    "name": "Express routes",
                    "description": "Backend route layer",
                    "certainty": "observed",
                    "source_references": [reference],
                }
            ],
            "database": [],
        },
        "business_modules": [
            {
                "name": "User login",
                "description": "A login route is present",
                "related_features": ["login"],
                "certainty": "observed",
                "source_references": [reference],
            }
        ],
        "api_endpoints": [
            {
                "method": "POST",
                "path": "/login",
                "description": "Observed route declaration",
                "authentication_required": "unknown",
                "request_fields": [],
                "response_summary": "unknown",
                "certainty": "observed",
                "source_references": [reference],
            }
        ],
        "ui_pages": [],
        "business_flows": [],
        "permission_rules": [],
        "risk_areas": [],
        "source_references": [reference],
    }


@pytest.fixture
def valid_design_payload():
    reference = {
        "path": "backend/routes/users.js",
        "reason": "Defines the observed login route used by this test",
    }
    return {
        "test_points": [
            {
                "point_id": "TP-LOGIN-001",
                "module": "User login",
                "title": "Valid login request",
                "test_type": "functional",
                "priority": "P0",
                "source_references": [reference],
            }
        ],
        "test_cases": [
            {
                "case_id": "TC-LOGIN-001",
                "module": "User login",
                "title": "Login route accepts a valid request",
                "priority": "P0",
                "test_type": "api",
                "precondition": "A registered user exists",
                "steps": ["Send a valid request to the observed login route"],
                "expected_result": "The route returns a successful login response",
                "source_references": [reference],
            }
        ],
    }


@pytest.fixture
def passing_review_payload():
    return {
        "coverage_score": 90,
        "passed": True,
        "missing_modules": [],
        "missing_scenarios": [],
        "duplicate_case_ids": [],
        "duplicate_point_ids": [],
        "duplicate_cases": [],
        "invalid_source_references": [],
        "revision_instructions": [],
        "revision_count": 0,
    }
