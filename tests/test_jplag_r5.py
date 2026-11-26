"""Pruebas R5 de aprovisionamiento y diagnóstico opcional de JPlag en mother."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from mother import cli


def test_aprovisionar_jplag_verifica_sha256_valido_e_invalido(tmp_path: Path):
    fuente = tmp_path / "jplag-src.jar"
    contenido = b"PK\x03\x04dummy-jplag-jar"
    fuente.write_bytes(contenido)
    sha = hashlib.sha256(contenido).hexdigest()

    destino_ok = tmp_path / "jars" / "jplag.jar"
    ok, msg = cli.aprovisionar_jplag(destino=destino_ok, url=fuente.as_uri(), sha256_esperado=sha)
    assert ok is True, msg
    assert destino_ok.read_bytes() == contenido

    destino_bad = tmp_path / "jars" / "jplag_bad.jar"
    ok_bad, msg_bad = cli.aprovisionar_jplag(
        destino=destino_bad,
        url=fuente.as_uri(),
        sha256_esperado="0" * 64,
    )
    assert ok_bad is False
    assert "SHA-256 inválido" in msg_bad
    assert not destino_bad.exists()


def test_instalar_setup_jplag_simular_y_doctor(tmp_path: Path, monkeypatch, capsys):
    manifiesto_path = Path(__file__).resolve().parents[1] / "src" / "mother" / "ecosistema.toml"
    rc = cli.main(["--sin-red", "--manifiesto", str(manifiesto_path), "instalar", "--setup-jplag", "--simular"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "jplag.jar" in out

    jar = tmp_path / "jplag.jar"
    jar.write_bytes(b"jar")
    monkeypatch.setenv("JPLAG_JAR", str(jar))
    chequeos = {c["nombre"]: c for c in cli._chequeos_base()}
    assert chequeos["jplag"]["requerido"] is False
    assert chequeos["jplag"]["ok"] is True
    assert json.dumps(chequeos["jplag"])
