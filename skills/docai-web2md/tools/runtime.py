"""Runtime discovery and bootstrap for the docai-web2md CLI.

This module intentionally uses only the Python standard library.  It is loaded
before ``convert.py`` imports third-party packages, so the skill can recover
from being launched by a system ``python3`` that does not have the project
dependencies installed.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Iterable, Sequence

BOOTSTRAP_ENV = "DOCAI_WEB2MD_BOOTSTRAPPED"
CORE_MODULES = ("requests", "bs4", "markdownify")
UV_PACKAGES = (
    "requests",
    "beautifulsoup4",
    "markdownify",
    "pymupdf",
    "playwright",
    "wespy",
)
CHECK_MODULES_CODE = (
    "import importlib.util, sys; "
    "sys.exit(0 if all(importlib.util.find_spec(name) is not None "
    "for name in sys.argv[1:]) else 1)"
)


def _normalise_modules(modules: Iterable[str] | None) -> tuple[str, ...]:
    return tuple(modules or CORE_MODULES)


def modules_available(
    python: str | os.PathLike[str] | None = None,
    modules: Iterable[str] | None = None,
) -> bool:
    """Return whether *python* can import all requested modules.

    The current interpreter can be checked in-process.  Other interpreters
    are probed with a short, isolated subprocess so importing this module does
    not mutate or load packages from another environment.
    """

    module_names = _normalise_modules(modules)
    if python is None or Path(python).resolve() == Path(sys.executable).resolve():
        return all(importlib.util.find_spec(name) is not None for name in module_names)

    try:
        result = subprocess.run(
            [str(python), "-c", CHECK_MODULES_CODE, *module_names],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def find_project_root(script_path: str | os.PathLike[str]) -> Path | None:
    """Find the nearest ancestor containing a project configuration file."""

    script = Path(script_path).resolve()
    for parent in (script.parent, *script.parents):
        if (parent / "pyproject.toml").is_file():
            return parent
    return None


def _add_candidate(candidates: list[Path], candidate: str | os.PathLike[str]) -> None:
    path = Path(candidate).expanduser()
    if not path.is_file() or not os.access(path, os.X_OK):
        return
    # Keep the symlink path intact.  uv/venv interpreters use the location of
    # the executable to find ``pyvenv.cfg``; resolving ``.venv/bin/python`` to
    # the shared base interpreter would silently lose the virtualenv.
    absolute = path.absolute()
    if absolute not in candidates:
        candidates.append(absolute)


def local_python_candidates(project_root: Path | None) -> list[Path]:
    """Return interpreters from active and conventional local environments."""

    candidates: list[Path] = []
    for env_var in ("VIRTUAL_ENV", "CONDA_PREFIX"):
        environment = os.environ.get(env_var)
        if environment:
            environment_path = Path(environment)
            _add_candidate(candidates, environment_path / "bin" / "python")
            _add_candidate(candidates, environment_path / "bin" / "python3")

    if project_root:
        for directory in (".venv", "venv", "env"):
            environment_path = project_root / directory
            _add_candidate(candidates, environment_path / "bin" / "python")
            _add_candidate(candidates, environment_path / "bin" / "python3")

    return candidates


def manager_python_candidates(project_root: Path | None) -> list[Path]:
    """Ask installed environment managers for their project interpreter.

    These commands are read-only discovery operations.  We deliberately do
    not create environments through Poetry/Pipenv because uv is the only
    manager for which this skill has a lockfile-backed project definition.
    """

    if project_root is None:
        return []

    candidates: list[Path] = []
    commands = (
        ("poetry", ("env", "info", "--executable")),
        ("pipenv", ("--py",)),
        ("pyenv", ("which", "python")),
    )
    for manager, arguments in commands:
        executable = shutil.which(manager)
        if not executable:
            continue
        try:
            result = subprocess.run(
                [executable, *arguments],
                cwd=project_root,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if result.returncode != 0:
            continue
        # Poetry/Pipenv print one path; taking the last non-empty line also
        # tolerates informational output from shell plugins.
        for line in reversed(result.stdout.splitlines()):
            value = line.strip()
            if value:
                _add_candidate(candidates, value)
                break
    return candidates


def _uv_preflight(
    uv: str,
    project_root: Path | None,
    working_dir: Path,
    modules: Sequence[str],
) -> tuple[bool, str, Path | None]:
    """Let uv create/synchronise the project environment and verify imports."""

    cache_candidates: tuple[Path | None, ...] = (None, _fallback_uv_cache())
    last_detail = ""
    for cache_dir in cache_candidates:
        if project_root:
            environment_args = ["--project", str(project_root)]
        else:
            environment_args = [
                argument for package in UV_PACKAGES for argument in ("--with", package)
            ]
        command = [
            uv,
            "run",
            *environment_args,
            "python",
            "-c",
            CHECK_MODULES_CODE,
            *modules,
        ]
        environment = os.environ.copy()
        if cache_dir:
            environment["UV_CACHE_DIR"] = str(cache_dir)
        try:
            result = subprocess.run(
                command,
                cwd=working_dir,
                env=environment,
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            last_detail = str(exc)
            continue
        if result.returncode == 0:
            return True, "", cache_dir
        last_detail = (result.stderr or result.stdout).strip().replace("\n", " ")

    return False, last_detail[-500:], None


def _fallback_uv_cache() -> Path:
    """Return a writable fallback cache location for restricted environments."""

    cache_dir = Path(tempfile.gettempdir()) / "docai-web2md-uv-cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _run_with_uv(
    uv: str,
    project_root: Path | None,
    script_path: Path,
    argv: Sequence[str],
    cache_dir: Path | None = None,
) -> int:
    """Run the CLI in the uv-managed project environment."""

    if project_root:
        environment_args = ["--project", str(project_root)]
        working_dir = project_root
    else:
        environment_args = [
            argument for package in UV_PACKAGES for argument in ("--with", package)
        ]
        working_dir = script_path.parent
    command = [uv, "run", *environment_args, "python", str(script_path), *argv]
    environment = os.environ.copy()
    environment[BOOTSTRAP_ENV] = "1"
    if cache_dir:
        environment["UV_CACHE_DIR"] = str(cache_dir)
    result = subprocess.run(command, cwd=working_dir, env=environment, check=False)
    return result.returncode


def _run_with_python(python: Path, script_path: Path, argv: Sequence[str]) -> int:
    """Run the CLI with a verified interpreter and return its exit code."""

    environment = os.environ.copy()
    environment[BOOTSTRAP_ENV] = "1"
    result = subprocess.run(
        [str(python), str(script_path), *argv],
        cwd=script_path.parent,
        env=environment,
        check=False,
    )
    return result.returncode


def _missing_dependency_message(
    missing_modules: Sequence[str],
    project_root: Path | None,
    uv_error: str | None,
) -> str:
    package_names = {
        "requests": "requests",
        "bs4": "beautifulsoup4",
        "markdownify": "markdownify",
    }
    packages = " ".join(package_names.get(name, name) for name in missing_modules)
    lines = [
        "docai-web2md 无法找到可用的 Python 运行环境。",
        f"当前解释器: {sys.executable}",
        f"缺少依赖: {', '.join(missing_modules)}",
    ]
    if project_root:
        lines.append(f"已尝试使用 uv 项目: {project_root}")
    if uv_error:
        lines.append(f"uv 最近一次错误: {uv_error}")
    lines.extend(
        [
            "可手动修复:",
            (
                f"  uv run --project {project_root} python {Path(__file__).resolve().parent / 'convert.py'} <URL>"
                if project_root
                else f"  uv run --with requests --with beautifulsoup4 --with markdownify python {Path(__file__).resolve().parent / 'convert.py'} <URL>"
            ),
            f"  python3 -m pip install {packages}",
        ]
    )
    return "\n".join(lines)


def ensure_runtime(
    script_path: str | os.PathLike[str],
    argv: Sequence[str] | None = None,
    modules: Iterable[str] | None = None,
) -> None:
    """Ensure the CLI runs with dependencies, re-executing when necessary.

    Order:
      1. Current interpreter, if its core imports already work.
      2. Existing local/activated virtual environments.
      3. ``uv run`` for the nearest ``pyproject.toml`` (creates/syncs ``.venv``).
      4. Poetry, Pipenv, or pyenv-provided interpreters.
      5. A clear error from the original ``python3`` interpreter.

    Re-execution is guarded by an environment variable so a broken uv or
    virtual environment cannot cause an infinite bootstrap loop.
    """

    script = Path(script_path).resolve()
    arguments = tuple(argv if argv is not None else sys.argv[1:])
    module_names = _normalise_modules(modules)

    if modules_available(modules=module_names):
        return

    project_root = find_project_root(script)
    if os.environ.get(BOOTSTRAP_ENV):
        missing = [
            name for name in module_names if importlib.util.find_spec(name) is None
        ]
        raise RuntimeError(_missing_dependency_message(missing, project_root, None))

    for candidate in local_python_candidates(project_root):
        if modules_available(candidate, module_names):
            raise SystemExit(_run_with_python(candidate, script, arguments))

    uv_error = None
    uv = shutil.which("uv")
    if uv:
        ready, detail, cache_dir = _uv_preflight(
            uv, project_root, script.parent, module_names
        )
        if ready:
            raise SystemExit(
                _run_with_uv(uv, project_root, script, arguments, cache_dir)
            )
        uv_error = detail or "uv 未能创建或同步环境"

    for candidate in manager_python_candidates(project_root):
        if modules_available(candidate, module_names):
            raise SystemExit(_run_with_python(candidate, script, arguments))

    missing = [name for name in module_names if importlib.util.find_spec(name) is None]
    raise RuntimeError(_missing_dependency_message(missing, project_root, uv_error))
