#!/usr/bin/env python
"""Publish the committed repository to a Hugging Face Space (Docker SDK). Run it yourself; it never needs a token in chat.

    huggingface-cli login                       # once; paste your token into the terminal prompt
    export NEON_DATABASE_URL='postgresql://...' # optional: stored as the Space secret DATABASE_URL (never printed)
    python deploy/hf/deploy.py <hf-username> [space-name]

The Space is built from `git archive HEAD` (tracked files only), with deploy/hf/Dockerfile as its Dockerfile and a Space README header.
Uploads are normal commits to the Space repository (no force push).
"""
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    user, name = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "twiggy-genie")
    repo_id = f"{user}/{name}"
    if subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip():
        print("working tree has uncommitted changes; commit first so the Space matches a commit")
        return 1
    api = HfApi()
    api.whoami()  # fails with a clear message when not logged in
    api.create_repo(repo_id, repo_type="space", space_sdk="docker", exist_ok=True)
    if os.environ.get("NEON_DATABASE_URL"):
        api.add_space_secret(repo_id, "DATABASE_URL", os.environ["NEON_DATABASE_URL"])
        print("DATABASE_URL secret set (value not shown)")
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "src.tar"
        subprocess.run(["git", "archive", "--format=tar", "-o", str(archive), "HEAD"], cwd=ROOT, check=True)
        stage = Path(tmp) / "stage"
        stage.mkdir()
        with tarfile.open(archive) as t:
            t.extractall(stage, filter="data") if hasattr(tarfile, "data_filter") else t.extractall(stage)
        (stage / "Dockerfile").write_text((ROOT / "deploy/hf/Dockerfile").read_text())
        (stage / "README.md").write_text((ROOT / "deploy/hf/space_readme_header.md").read_text() + (ROOT / "README.md").read_text())
        for junk in ("evals/results", "docs/PHASE4_BASELINE.md"):
            p = stage / junk
            if p.is_dir():
                subprocess.run(["rm", "-rf", str(p)], check=True)
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        api.upload_folder(folder_path=str(stage), repo_id=repo_id, repo_type="space", commit_message=f"deploy {commit}")
    print(f"uploaded. Build logs: https://huggingface.co/spaces/{repo_id}  |  live URL: https://{user.lower()}-{name.lower()}.hf.space")
    return 0


if __name__ == "__main__":
    sys.exit(main())
