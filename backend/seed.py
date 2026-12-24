"""Seed default admin user, sample billing project, and the 5 seeded bug task records.

NOTE: This seeds ONLY user/project/bug-task metadata. It does NOT fabricate benchmark runs
or agent execution results. Real benchmark records are produced by executing the benchmark runner.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import select

# Ensure backend root is importable
BACKEND_ROOT = Path(__file__).resolve().parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.entities import BugTask, Project, User


def seed_database() -> None:
    settings = get_settings()
    config_path = settings.benchmarks_dir / "benchmark_config.json"
    bench_cfg = json.loads(config_path.read_text(encoding="utf-8"))

    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == settings.seed_admin_email))
        if admin is None:
            admin = User(
                email=settings.seed_admin_email,
                username=settings.seed_admin_username,
                hashed_password=hash_password(settings.seed_admin_password),
                role="admin",
                is_active=True,
            )
            db.add(admin)
            db.flush()
            print(f"Created seed admin user: {admin.email}")
        else:
            print(f"Seed admin user already exists: {admin.email}")

        project = db.scalar(
            select(Project).where(
                Project.owner_id == admin.id,
                Project.name == "Sample Billing Repository",
            )
        )
        if project is None:
            project = Project(
                owner_id=admin.id,
                name="Sample Billing Repository",
                description="Topic 9 billing & invoice processing repository used for autonomous debugging and the 5-bug benchmark.",
                repo_name=bench_cfg.get("repository", "sample-python-repository"),
                default_test_target="",
                language="python",
                is_seed=True,
            )
            db.add(project)
            db.flush()
            print(f"Created seed project: {project.name} ({project.id})")
        else:
            print(f"Seed project already exists: {project.name} ({project.id})")

        created_bugs = 0
        for item in bench_cfg.get("bugs", []):
            existing = db.scalar(
                select(BugTask).where(
                    BugTask.project_id == project.id,
                    BugTask.bug_key == item["bug_key"],
                )
            )
            if existing is None:
                db.add(
                    BugTask(
                        project_id=project.id,
                        bug_key=item["bug_key"],
                        category=item["category"],
                        title=item["title"],
                        description=item["description"],
                        difficulty=item["difficulty"],
                        target_test=item["target_test"],
                        bug_patch_path=item["bug_patch"],
                        expected_behavior=item["expected_behavior"],
                        is_seed=True,
                    )
                )
                created_bugs += 1

        db.commit()
        print(f"Seed complete. New bug tasks added: {created_bugs}")


if __name__ == "__main__":
    seed_database()
