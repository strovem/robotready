"""Unit tests validating unified CI workflow (.github/workflows/verify.yml) and portable Dockerfile."""

from __future__ import annotations

import ast
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VERIFY_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "verify.yml"
LEGACY_CI_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"
DOCKERFILE_PATH = REPO_ROOT / "Dockerfile"
GITIGNORE_PATH = REPO_ROOT / ".gitignore"


def test_unified_verify_workflow_exists_without_duplicate_ci_and_no_pyyaml_dependency() -> None:
    assert VERIFY_WORKFLOW_PATH.is_file(), f"Missing {VERIFY_WORKFLOW_PATH}"
    assert not LEGACY_CI_PATH.exists(), "Duplicate ci.yml must not coexist with verify.yml"

    source_ast = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    for node in ast.walk(source_ast):
        if isinstance(node, ast.Import):
            assert all(alias.name != "yaml" for alias in node.names)
        if isinstance(node, ast.ImportFrom):
            assert node.module != "yaml"


def test_verify_workflow_covers_frontend_backend_cli_and_playwright_e2e() -> None:
    text = VERIFY_WORKFLOW_PATH.read_text(encoding="utf-8")
    assert re.search(r"(?m)^on:\s*$", text)
    assert "push:" in text
    assert "pull_request:" in text
    assert "workflow_dispatch:" in text
    assert 'python-version: "3.12"' in text
    assert 'node-version: "24"' in text
    assert "pip install -r backend/requirements.lock.txt" in text
    assert "npm ci && npm run typecheck && npm run build && npm test" in text
    assert "pytest -q" in text
    assert "python -m robotready.cli --profile narrow_robot_v1 --start N_HUB --end N_DEST_A" in text
    assert "python web/tests/browser.py" in text

    # Ensure frontend builds web/dist before backend pytest & Playwright run
    assert text.index("npm run build") < text.index("pytest -q")
    assert text.index("pytest -q") < text.index("python web/tests/browser.py")


def test_dockerfile_is_portable_without_mandatory_ca_secret_mount() -> None:
    docker_text = DOCKERFILE_PATH.read_text(encoding="utf-8")
    assert "--mount=type=secret,id=ca" not in docker_text
    assert "ROBOTREADY_PUBLIC_DEMO=1" in docker_text
    assert "USER 65532:65532" in docker_text
    assert "npm ci --ignore-scripts" in docker_text
    assert "uvicorn" in docker_text


def test_gitignore_excludes_weights_samples_and_node_modules() -> None:
    gitignore = GITIGNORE_PATH.read_text(encoding="utf-8")
    for required in ("models/weights/", "data/vision_samples/", "web/node_modules/", "dist/"):
        assert required in gitignore
