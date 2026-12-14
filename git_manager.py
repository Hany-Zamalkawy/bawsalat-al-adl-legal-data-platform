"""Git repository helper with safety checks against committing secrets or raw dumps."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from config import BASE_DIR

logger = logging.getLogger("git_manager")

_FORBIDDEN_FILENAMES = frozenset({"credentials.json", "gcp_key.json", "token.json"})
_FORBIDDEN_DIRS = frozenset({"raw_data", "processed_data", "cache", "output"})
_FORBIDDEN_SUFFIXES = frozenset({".key", ".pem"})
_ALLOWED_ENV_TEMPLATES = frozenset({".env.example", ".env.local.example"})


def _is_sensitive_path(raw_path: str) -> bool:
    """Return True if a Git status path refers to credentials, active .env, or data dumps."""
    candidate = raw_path.strip().strip('"')
    if " -> " in candidate:
        candidate = candidate.split(" -> ", 1)[1].strip().strip('"')

    path = Path(candidate)
    name = path.name

    if name in _FORBIDDEN_FILENAMES:
        return True
    if path.suffix.lower() in _FORBIDDEN_SUFFIXES:
        return True
    if any(part in _FORBIDDEN_DIRS for part in path.parts):
        return True
    if (name == ".env" or name.startswith(".env.")) and name not in _ALLOWED_ENV_TEMPLATES:
        return True

    return False


class GitPipelineManager:
    """Safely inspect, stage, and commit version-controlled pipeline files."""

    def __init__(self, repo_dir: Path = BASE_DIR) -> None:
        self.repo_dir = repo_dir

    def _run_git(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=str(self.repo_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def is_git_repo(self) -> bool:
        result = self._run_git(["rev-parse", "--is-inside-work-tree"])
        return result.returncode == 0

    def init_repo(self) -> bool:
        if self.is_git_repo():
            return True
        result = self._run_git(["init", "-b", "main"])
        if result.returncode == 0:
            logger.info("Initialized Git repository on branch 'main'.")
            return True
        logger.error("Git init failed: %s", result.stderr.strip())
        return False

    def check_untracked_sensitive_files(self) -> list[str]:
        """Return any status lines referencing credentials, active .env, or data directories."""
        result = self._run_git(["status", "--porcelain"])
        if result.returncode != 0:
            return []

        violations: list[str] = []
        for line in result.stdout.splitlines():
            if len(line) < 4:
                continue
            path_part = line[3:]
            if _is_sensitive_path(path_part):
                violations.append(line.strip())
        return violations

    def stage_pipeline_files(self) -> bool:
        """Stage tracked modifications while refusing if sensitive files are exposed."""
        violations = self.check_untracked_sensitive_files()
        if violations:
            logger.error("Aborted staging due to exposed sensitive paths: %s", violations)
            return False
        result = self._run_git(["add", "-u"])
        return result.returncode == 0

    def commit_changes(self, commit_message: str) -> str | None:
        """Create a commit from staged changes if the working tree is safe."""
        status = self._run_git(["status", "--porcelain"])
        if not status.stdout.strip():
            logger.info("Git working directory is clean; nothing to commit.")
            return None

        violations = self.check_untracked_sensitive_files()
        if violations:
            logger.error(
                "Refusing to commit; sensitive or bulk data files detected: %s",
                violations,
            )
            return None

        result = self._run_git(["commit", "-m", commit_message])
        if result.returncode == 0:
            rev = self._run_git(["rev-parse", "--short", "HEAD"])
            short_sha = rev.stdout.strip()
            logger.info("Created Git commit %s: %s", short_sha, commit_message.splitlines()[0])
            return short_sha

        logger.warning("Git commit skipped: %s", (result.stdout or result.stderr).strip())
        return None

    def get_summary(self) -> dict[str, str]:
        branch = self._run_git(["branch", "--show-current"]).stdout.strip()
        last_commit = self._run_git(["log", "-1", "--oneline"]).stdout.strip()
        return {
            "branch": branch or "main",
            "last_commit": last_commit or "No commits yet",
        }


if __name__ == "__main__":
    manager = GitPipelineManager()
    manager.init_repo()
    print("Git Status:", manager.get_summary())
