from __future__ import annotations

from pathlib import Path

from testing_workbench.config import load_settings


def test_load_settings_reads_deepseek_environment(monkeypatch, tmp_path: Path):
    project_root = tmp_path / "workbench"
    allowed_parent = tmp_path / "projects"
    allowed_parent.mkdir()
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
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-secret")
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://example.test/")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-test")
    monkeypatch.setenv("DEEPSEEK_TIMEOUT_SECONDS", "240")
    monkeypatch.setenv("DEEPSEEK_MAX_RETRIES", "1")

    settings = load_settings(config_path, project_root=project_root)

    assert settings.model.api_key.get_secret_value() == "sk-test-secret"
    assert settings.model.base_url == "https://example.test"
    assert settings.model.model == "deepseek-test"
    assert settings.llm.timeout_seconds == 240
    assert settings.llm.max_retries == 1
    assert "sk-test-secret" not in repr(settings.model)
