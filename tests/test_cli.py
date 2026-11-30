"""Tests del contrato CLI de mother (--help, -h, --version, -v, listar, doctor --json)."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from mother import __version__, cli


def _correr_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "mother", *args],
        capture_output=True,
        text=True,
        timeout=15,
    )


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_help_flags(flag: str) -> None:
    res = _correr_cli(flag)
    assert res.returncode == 0
    assert "mother" in res.stdout


@pytest.mark.parametrize("flag", ["-v", "--version"])
def test_version_flags(flag: str) -> None:
    res = _correr_cli(flag)
    assert res.returncode == 0
    assert __version__ in res.stdout


def test_sin_subcomando_muestra_ayuda(capsys: pytest.CaptureFixture[str]) -> None:
    rc = cli.main([])
    assert rc == 0
    assert "mother" in capsys.readouterr().out


def test_subcomando_invalido_retorna_error_uso() -> None:
    res = _correr_cli("comando-inexistente")
    assert res.returncode == 2


def test_listar_json_sin_red(capsys: pytest.CaptureFixture[str]) -> None:
    rc = cli.main(["--sin-red", "listar", "--json"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert isinstance(data, list)
    assert len(data) > 0
