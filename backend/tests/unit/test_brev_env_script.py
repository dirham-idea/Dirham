"""`scripts/brev.sh env` / `use` against a throwaway .env (issue #63 §7):
idempotent, never overwrites a set value, generates the vLLM key exactly
once, and never writes a secret to stdout/stderr."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "brev.sh"

pytestmark = pytest.mark.skipif(
    not (shutil.which("bash") and shutil.which("openssl")), reason="needs bash + openssl"
)


def run(env_file: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        env={"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "BREV_ENV_FILE": str(env_file),
             "BREV_STATE_DIR": str(env_file.parent), "BREV_NO_RECREATE": "1"},
        capture_output=True, text=True, check=True,
    )


def keys(env_file: Path) -> dict:
    return dict(line.split("=", 1) for line in env_file.read_text().splitlines() if "=" in line and not line.startswith("#"))


def test_env_fills_missing_keys_and_generates_the_key_once(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_PROVIDER=ollama\nBREV_PROFILE=h100\nBREV_LLM_API_KEY=\n")

    first = run(env_file, "env")
    values = keys(env_file)
    key = values["BREV_LLM_API_KEY"]

    assert re.fullmatch(r"[0-9a-f]{64}", key)
    assert env_file.read_text().count("BREV_LLM_API_KEY=") == 1
    assert values["BREV_PROFILE"] == "h100"          # never overwritten
    assert values["LLM_PROVIDER"] == "ollama"        # env never touches the provider
    assert values["BREV_LLM_BASE_URL"] == "http://host.docker.internal:8001/v1"
    assert key not in first.stdout + first.stderr    # the secret is never printed
    assert "BREV_LLM_API_KEY (generated)" in first.stdout

    before = env_file.read_text()
    second = run(env_file, "env")
    assert env_file.read_text() == before            # idempotent
    assert key not in second.stdout + second.stderr


def test_use_switches_only_the_provider(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_PROVIDER=ollama   # comment\nOLLAMA_MODEL=qwen3:14b\n")

    run(env_file, "use", "brev")
    assert keys(env_file)["LLM_PROVIDER"] == "brev"
    assert keys(env_file)["OLLAMA_MODEL"] == "qwen3:14b"

    run(env_file, "use", "ollama")
    assert keys(env_file)["LLM_PROVIDER"] == "ollama"


def test_use_rejects_an_unknown_provider(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_PROVIDER=ollama\n")
    with pytest.raises(subprocess.CalledProcessError):
        run(env_file, "use", "groq")
    assert keys(env_file)["LLM_PROVIDER"] == "ollama"
