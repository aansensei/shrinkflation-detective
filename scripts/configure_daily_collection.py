"""Configure the repository's existing daily collector without printing credentials."""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.database import application_database_url

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPOSITORY = "aansensei/shrinkflation-detective"


def set_repository_secret(gh: str, repository: str, name: str, value: str) -> None:
    # stdin keeps the value out of shell history, argv and console output.
    result = subprocess.run(
        [gh, "secret", "set", name, "--repo", repository],
        input=value,
        text=True,
        capture_output=True,
    )
    if result.returncode:
        raise RuntimeError(f"Could not configure Actions secret {name}")
    print(f"Configured Actions secret: {name}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=DEFAULT_REPOSITORY)
    parser.add_argument(
        "--ref", required=True, help="Reviewed remote branch containing the collector"
    )
    parser.add_argument("--with-database", action="store_true")
    parser.add_argument("--no-run", action="store_true")
    args = parser.parse_args()
    gh = shutil.which("gh")
    if not gh:
        print("GitHub CLI is required. Install it, then rerun this script.")
        return 1
    os.chdir(ROOT)
    try:
        result = subprocess.run([gh, "auth", "status"], capture_output=True)
        if result.returncode:
            raise RuntimeError("Run gh auth login on this machine, then rerun collection setup")
        remote = subprocess.run(
            [
                gh,
                "api",
                f"repos/{args.repo}/contents/.github/workflows/daily_crawl.yml",
                "-X",
                "GET",
                "-f",
                f"ref={args.ref}",
            ],
            capture_output=True,
            text=True,
        )
        if remote.returncode:
            raise RuntimeError("The reviewed workflow branch is not accessible on GitHub")
        contents = base64.b64decode(json.loads(remote.stdout)["content"]).decode()
        if "services.ingestion.run_open_prices" not in contents:
            raise RuntimeError("Remote workflow is not the reviewed open-data collector")
        configured = 0
        if args.with_database:
            url = application_database_url()
            if not url:
                raise RuntimeError("Configure DATABASE_URL or NEON_DB_URL locally first")
            set_repository_secret(gh, args.repo, "DATABASE_URL", url)
            configured = 1
        if not args.no_run:
            result = subprocess.run(
                [
                    gh,
                    "workflow",
                    "run",
                    "daily_crawl.yml",
                    "--ref",
                    args.ref,
                    "--repo",
                    args.repo,
                ],
                capture_output=True,
            )
            if result.returncode:
                raise RuntimeError("GitHub could not dispatch the reviewed collection workflow")
        report = {
            "repository": args.repo,
            "workflow": "daily_crawl.yml",
            "ref": args.ref,
            "source": "Open Prices public exports",
            "secrets_configured": configured,
            "dispatched": not args.no_run,
        }
        report_path = ROOT / "raw_data/daily_collection_setup.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(
            f"Collection workflow: https://github.com/{args.repo}/actions/workflows/daily_crawl.yml"
        )
        print("Scheduled runs require the reviewed workflow on the default branch.")
        print("Inspect the manual run before treating GitHub collection as verified.")
        return 0
    except Exception as exc:
        # Only deliberate setup messages are safe to show. HTTP exceptions may contain tokens.
        if type(exc) is RuntimeError:
            print(str(exc))
        else:
            print(f"Collection setup failed ({type(exc).__name__}). Credentials were not printed.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
