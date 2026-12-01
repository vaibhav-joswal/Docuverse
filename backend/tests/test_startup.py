import os
import subprocess
from pathlib import Path


def test_startup_reads_secret_files_before_migrations(tmp_path):
    settings = tmp_path / "secrets"
    settings.mkdir()
    (settings / "DATABASE_URL").write_text("postgresql://database.invalid/documind\n")
    (settings / "JWT_SECRET").write_text("file-secret")
    (settings / "GROQ_API_KEY").write_text("provider-test-key\n")

    for command in ("alembic", "uvicorn"):
        stub = tmp_path / command
        stub.write_text(
            "#!/bin/sh\n"
            'test "$DATABASE_URL" = "postgresql://database.invalid/documind" && '
            'test "$JWT_SECRET" = "environment-secret" && test "$GROQ_API_KEY" = "provider-test-key"\n'
        )
        stub.chmod(0o700)

    config = os.environ.copy()
    config.pop("DATABASE_URL", None)
    config.pop("GROQ_API_KEY", None)
    config.update({
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "DOCUMIND_SECRET_FILES_DIR": str(settings),
        "JWT_SECRET": "environment-secret",
    })
    result = subprocess.run(
        ["sh", str(Path(__file__).resolve().parents[1] / "start.sh")],
        env=config, check=True, capture_output=True,
    )
    assert not result.stdout and not result.stderr
