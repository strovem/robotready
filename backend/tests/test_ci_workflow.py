"""Offline validation tests for the GitHub Actions CI workflow (`.github/workflows/ci.yml`).

Validates workflow structure, triggers, job configurations, Node/Python setup,
web/dist pre-build for FastAPI dashboard serving tests, gitignored weight/sample
exclusions, and CLI smoke test without requiring PyYAML.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from robotready import cli

REPO_ROOT = Path(__file__).resolve().parents[2]
CI_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"
GITIGNORE_PATH = REPO_ROOT / ".gitignore"
WEB_PACKAGE_JSON_PATH = REPO_ROOT / "web" / "package.json"
WEB_LOCKFILE_PATH = REPO_ROOT / "web" / "package-lock.json"
BACKEND_PYPROJECT_PATH = REPO_ROOT / "backend" / "pyproject.toml"
BACKEND_LOCKFILE_PATH = REPO_ROOT / "backend" / "requirements.lock.txt"
TEST_VISION_PATH = REPO_ROOT / "backend" / "tests" / "test_vision.py"
VISION_MANIFEST_PATH = REPO_ROOT / "data" / "manifests" / "vision_manifest.json"
VISION_EVAL_PATH = REPO_ROOT / "docs" / "evaluation" / "m3_vision_evaluation.json"


def _read_ci_lines() -> list[str]:
    assert CI_WORKFLOW_PATH.is_file(), f"Missing CI workflow at {CI_WORKFLOW_PATH}"
    text = CI_WORKFLOW_PATH.read_text(encoding="utf-8")
    assert text.strip(), "CI workflow file must not be empty"
    assert "\t" not in text, "YAML files must use spaces, not tab characters"
    return text.splitlines()


def _extract_indented_block(lines: list[str], key: str, indent: int) -> list[str]:
    """Return lines belonging to a YAML mapping key at the given indentation."""
    prefix = " " * indent
    header_re = re.compile(rf"^{re.escape(prefix)}{re.escape(key)}:\s*(?:#.*)?$")
    start_idx: int | None = None
    for idx, line in enumerate(lines):
        if header_re.match(line):
            start_idx = idx + 1
            break
    assert start_idx is not None, f"Missing YAML key '{key}:' at indent {indent}"

    block: list[str] = []
    for line in lines[start_idx:]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            block.append(line)
            continue
        cur_indent = len(line) - len(line.lstrip(" "))
        if cur_indent <= indent:
            break
        block.append(line)
    return block


def _extract_steps(job_lines: list[str]) -> list[str]:
    """Split a job's `steps:` section into individual step text chunks."""
    steps_block = _extract_indented_block(job_lines, "steps", indent=4)
    steps: list[str] = []
    current: list[str] = []
    for line in steps_block:
        if re.match(r"^\s{6}-\s+", line):
            if current:
                steps.append("\n".join(current))
            current = [line]
        elif current:
            current.append(line)
    if current:
        steps.append("\n".join(current))
    assert steps, "Job must define at least one step under steps:"
    return steps


def test_ci_workflow_exists_and_no_pyyaml_dependency() -> None:
    lines = _read_ci_lines()
    joined = "\n".join(lines)
    assert re.search(r"^name:\s+\S+", joined, re.MULTILINE)
    assert re.search(r"^on:\s*$", joined, re.MULTILINE)
    assert re.search(r"^jobs:\s*$", joined, re.MULTILINE)

    # Confirm this test module validates CI purely via stdlib (no PyYAML import)
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    imported_roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".")[0])
    assert "yaml" not in imported_roots


def test_ci_triggers_on_main_push_and_pull_request() -> None:
    lines = _read_ci_lines()
    on_block = _extract_indented_block(lines, "on", indent=0)

    for trigger in ("push", "pull_request"):
        trigger_block = _extract_indented_block(on_block, trigger, indent=2)
        trigger_text = "\n".join(trigger_block)
        assert re.search(
            r"^\s{4}branches:\s*\[\s*main\s*\]\s*$",
            trigger_text,
            re.MULTILINE,
        ) or (
            re.search(r"^\s{4}branches:\s*$", trigger_text, re.MULTILINE)
            and re.search(r"^\s{6}-\s+main\s*$", trigger_text, re.MULTILINE)
        ), f"Trigger '{trigger}' must target main branch"


def test_frontend_tests_job_configuration_and_order() -> None:
    lines = _read_ci_lines()
    jobs_block = _extract_indented_block(lines, "jobs", indent=0)
    frontend_block = _extract_indented_block(jobs_block, "frontend-tests", indent=2)
    frontend_text = "\n".join(frontend_block)

    assert re.search(r"^\s{4}runs-on:\s+ubuntu-latest\s*$", frontend_text, re.MULTILINE)

    steps = _extract_steps(frontend_block)
    assert any("uses: actions/checkout@v4" in s for s in steps)

    node_steps = [s for s in steps if "uses: actions/setup-node@v4" in s]
    assert len(node_steps) == 1
    node_step = node_steps[0]
    assert re.search(r'node-version:\s*"22"', node_step)
    assert re.search(r'cache:\s*"npm"', node_step)
    assert "cache-dependency-path: web/package-lock.json" in node_step

    # Verify referenced web metadata files exist and define expected scripts
    assert WEB_LOCKFILE_PATH.is_file()
    pkg = json.loads(WEB_PACKAGE_JSON_PATH.read_text(encoding="utf-8"))
    for script_name in ("typecheck", "build", "test"):
        assert script_name in pkg["scripts"]

    # Verify working-directory: web and command execution order
    expected_commands = ["npm ci", "npm run typecheck", "npm run build", "npm test"]
    cmd_positions: list[int] = []
    for cmd in expected_commands:
        matched_indices = [
            idx
            for idx, step in enumerate(steps)
            if "working-directory: web" in step and re.search(rf"\b{re.escape(cmd)}\b", step)
        ]
        assert matched_indices, f"Expected '{cmd}' with working-directory: web in frontend-tests"
        cmd_positions.append(matched_indices[0])

    assert cmd_positions == sorted(cmd_positions), (
        f"Frontend commands out of order: {list(zip(expected_commands, cmd_positions))}"
    )


def test_backend_tests_job_builds_web_first_and_runs_offline_suite() -> None:
    lines = _read_ci_lines()
    jobs_block = _extract_indented_block(lines, "jobs", indent=0)
    backend_block = _extract_indented_block(jobs_block, "backend-tests", indent=2)
    backend_text = "\n".join(backend_block)

    assert re.search(r"^\s{4}runs-on:\s+ubuntu-latest\s*$", backend_text, re.MULTILINE)

    steps = _extract_steps(backend_block)
    assert any("uses: actions/checkout@v4" in s for s in steps)

    node_idx = next(
        (
            i
            for i, s in enumerate(steps)
            if "uses: actions/setup-node@v4" in s and re.search(r'node-version:\s*"22"', s)
        ),
        None,
    )
    assert node_idx is not None, "backend-tests must set up Node.js 22"

    web_build_idx = next(
        (
            i
            for i, s in enumerate(steps)
            if "npm --prefix web ci && npm --prefix web run build" in s
        ),
        None,
    )
    assert web_build_idx is not None, (
        "backend-tests must build web/dist via 'npm --prefix web ci && npm --prefix web run build'"
    )

    python_idx = next(
        (
            i
            for i, s in enumerate(steps)
            if "uses: actions/setup-python@v5" in s
            and re.search(r'python-version:\s*"3\.12"', s)
        ),
        None,
    )
    assert python_idx is not None, "backend-tests must set up Python 3.12"

    pip_idx = next(
        (
            i
            for i, s in enumerate(steps)
            if "pip install -r backend/requirements.lock.txt && pip install --no-build-isolation --no-deps -e ./backend"
            in s
        ),
        None,
    )
    assert pip_idx is not None, "backend-tests must install pinned backend lockfile & editable package"

    excluded_expr = (
        "not test_real_segformer_onnx_inference_on_authorized_sample "
        "and not test_vision_api_status_and_real_analyze_endpoints"
    )
    pytest_idx = next(
        (
            i
            for i, s in enumerate(steps)
            if "working-directory: backend" in s
            and f'pytest -v -k "{excluded_expr}"' in s
        ),
        None,
    )
    assert pytest_idx is not None, (
        "backend-tests must run offline pytest exclusion filter inside working-directory: backend"
    )

    cli_cmd = "python -m robotready.cli --profile narrow_robot_v1 --start N_HUB --end N_DEST_A"
    cli_idx = next(
        (
            i
            for i, s in enumerate(steps)
            if "working-directory: backend" in s and cli_cmd in s
        ),
        None,
    )
    assert cli_idx is not None, "backend-tests must run CLI smoke check inside working-directory: backend"

    # Critical ordering constraints: Node 22 -> web/dist build -> pytest, Python 3.12 -> pip install -> pytest
    assert node_idx < web_build_idx < pytest_idx
    assert python_idx < pip_idx < pytest_idx
    assert pytest_idx < cli_idx


def test_ci_assumptions_match_gitignore_and_repo_files() -> None:
    assert BACKEND_PYPROJECT_PATH.is_file()
    assert BACKEND_LOCKFILE_PATH.is_file()
    assert VISION_MANIFEST_PATH.is_file()
    assert VISION_EVAL_PATH.is_file()

    gitignore = GITIGNORE_PATH.read_text(encoding="utf-8")
    assert "dist/" in gitignore
    assert "models/weights/" in gitignore
    assert "data/vision_samples/" in gitignore

    vision_tests_src = TEST_VISION_PATH.read_text(encoding="utf-8")
    assert "def test_real_segformer_onnx_inference_on_authorized_sample(" in vision_tests_src
    assert "def test_vision_api_status_and_real_analyze_endpoints(" in vision_tests_src


def test_ci_cli_smoke_command_succeeds_offline(capsys) -> None:
    exit_code = cli.main(
        ["--profile", "narrow_robot_v1", "--start", "N_HUB", "--end", "N_DEST_A"]
    )
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "narrow_robot_v1" in captured.out
    assert "['S01', 'S02', 'S05']" in captured.out
    assert "status=found" in captured.out
