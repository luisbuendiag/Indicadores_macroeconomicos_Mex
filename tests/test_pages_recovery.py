"""Regresiones del despliegue de recuperación sin llamadas a GitHub ni a Pages."""
import json
import subprocess
from pathlib import Path
from textwrap import dedent

import pytest

ROOT = Path(__file__).resolve().parents[1]
FLOWS = ROOT / ".github/workflows"
FLOW = (FLOWS / "deploy-pages.yml").read_text(encoding="utf-8")
CHECK = dedent(FLOW.split("        id: check\n", 1)[1].split("        run: |\n", 1)[1]
               .split("      - id: deployment\n", 1)[0])
SHA = "a" * 40
ARTIFACT = {"id": 123, "name": "github-pages-2", "size_in_bytes": 120,
            "expired": False, "workflow_run": {"id": 42, "head_sha": SHA}}


def test_publicacion_automatica_unica_y_recuperacion():
    normal = (FLOWS / "update-data.yml").read_text(encoding="utf-8")
    assert "  push:\n    branches:\n      - main" in normal
    assert "actions/deploy-pages@" in normal
    assert FLOW.split("\non:\n")[1].split("\npermissions:")[0].startswith("  workflow_dispatch:\n")
    assert "  push:" not in FLOW and "  schedule:" not in FLOW
    assert "name: Desplegar a GitHub Pages\n" in FLOW and "Recuperación {0}" in FLOW
    assert "      recovery_slot:" in FLOW and "inputs.recovery_slot" in FLOW
    assert "group: pages\n  cancel-in-progress: false" in FLOW
    assert "if: github.ref == 'refs/heads/main'" in FLOW
    assert "steps.package.outputs.artifact_id" in FLOW
    assert FLOW.count("name: github-pages-${{ github.run_attempt }}") == 2
    assert FLOW.index("actions/upload-pages-artifact@") < FLOW.index("id: check") < FLOW.index("actions/deploy-pages@")
    assert "if: steps.check.outputs.publish == 'true'" in FLOW


def simulate(tmp_path, *, artifacts=None, delayed=False, remote=SHA, offline=False):
    if artifacts is None:
        artifacts = [ARTIFACT]
    # Se ejecuta el bloque real con dobles de red, reloj y Git. El primer intento es inmediato.
    mocks = r"""
        curl() {
          [[ "$*" == '-fsS --max-time 8 https://api.github.com/repos/owner/repo/actions/runs/42/artifacts?name=github-pages-2' ]] || exit 9
          echo query >> events
          if [[ "$DELAYED" == yes && $(grep -c query events) == 1 ]]; then
            echo '{"total_count":0,"artifacts":[]}'
          else
            echo "$REPLY_JSON"
          fi
        }
        sleep() { echo "wait $1" >> events; }
        git() {
          [[ "$*" == 'ls-remote --exit-code origin refs/heads/main' ]] || exit 9
          echo git >> events
          if [[ "$OFFLINE" == yes ]]; then return 2; fi
          printf '%s\trefs/heads/main\n' "$REMOTE"
        }
    """
    out = tmp_path / "outputs"
    out.touch()
    env = {"GITHUB_API_URL": "https://api.github.com", "GITHUB_REPOSITORY": "owner/repo",
           "GITHUB_RUN_ID": "42", "GITHUB_RUN_ATTEMPT": "2", "ARTIFACT_ID": "123",
           "GITHUB_OUTPUT": str(out), "GITHUB_SHA": SHA, "REMOTE": remote,
           "DELAYED": "yes" if delayed else "no", "OFFLINE": "yes" if offline else "no",
           "REPLY_JSON": json.dumps({"total_count": len(artifacts), "artifacts": artifacts})}
    result = subprocess.run(["bash", "-c", dedent(mocks) + CHECK], env=env, cwd=tmp_path,
                            text=True, capture_output=True, timeout=10)
    return result, out.read_text().strip(), (tmp_path / "events").read_text().splitlines()


@pytest.mark.parametrize("delayed", [False, True])
def test_paquete_visible_y_propagacion_tardia(tmp_path, delayed):
    result, output, events = simulate(tmp_path, delayed=delayed)
    assert result.returncode == 0 and output == "publish=true", result.stderr
    assert events == (["query", "wait 1"] if delayed else []) + ["query", "git"]


@pytest.mark.parametrize("artifacts", [
    [], [ARTIFACT, ARTIFACT], [dict(ARTIFACT, id=124)], [dict(ARTIFACT, name="github-pages-1")],
    [dict(ARTIFACT, expired=True)], [dict(ARTIFACT, size_in_bytes=0)],
    [dict(ARTIFACT, size_in_bytes="0")],
    [dict(ARTIFACT, workflow_run={"id": 43, "head_sha": SHA})],
    [dict(ARTIFACT, workflow_run={"id": 42, "head_sha": "b" * 40})],
])
def test_no_publicar_sin_paquete_exacto(tmp_path, artifacts):
    result, output, events = simulate(tmp_path, artifacts=artifacts)
    assert result.returncode != 0 and not output
    assert events == ["query", "wait 1", "query", "wait 2", "query", "wait 4", "query", "wait 8", "query"]


def test_main_avanza_durante_la_espera(tmp_path):
    result, output, events = simulate(tmp_path, remote="b" * 40, delayed=True)
    assert result.returncode == 0 and not output and "::notice::" in result.stdout
    assert events[-1] == "git"


def test_git_inaccesible_no_equivale_a_main_vigente(tmp_path):
    result, output, _ = simulate(tmp_path, offline=True)
    assert result.returncode != 0 and not output
