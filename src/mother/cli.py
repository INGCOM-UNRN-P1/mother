"""mother — instalador, actualizador y diagnóstico del ecosistema de Programación 1.

_(MU/TH/UR 6000, la computadora de la Nostromo.)_

Solo usa la biblioteca estándar (Python ≥ 3.11) y `uv`: tiene que poder correr
antes de que haya cualquier otra herramienta instalada, y distribuirse como un
único archivo `mother.pyz`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from mother import __version__
from mother.manifiesto import Manifiesto, ManifiestoInvalido, Repo, cargar, resolver_manifiesto

SCHEMA_VERSION = "1.0.0"
URL_UV = "https://docs.astral.sh/uv/getting-started/installation/"
JPLAG_JAR_DEFAULT = Path.home() / ".local" / "share" / "p1-tools" / "jars" / "jplag.jar"
JPLAG_URL_DEFAULT = "https://github.com/jplag/JPlag/releases/download/v5.1.0/jplag-5.1.0-jar-with-dependencies.jar"
JPLAG_SHA256_ENV = "JPLAG_SHA256"


@dataclass
class Resultado:
    rc: int
    salida: str
    error: str


def entorno_herramientas() -> dict[str, str]:
    """Entorno para ejecutar las herramientas: salida sin colores y en UTF-8.

    PYTHONIOENCODING: con la salida capturada, en Windows las herramientas escribirían en cp1252 y
    fallarían con UnicodeEncodeError ante un ✓ o un → (p. ej., en su `doctor --json`).
    """
    return dict(os.environ, NO_COLOR="1", TERM="dumb", COLUMNS="200", PYTHONIOENCODING="utf-8")


def correr(args: list[str], timeout: float = 120.0) -> Resultado:
    # Se ejecuta la ruta que encontró shutil.which, el mismo criterio con que se decide si una
    # herramienta está instalada. En Windows, CreateProcess solo prueba la extensión .exe (no ve los
    # lanzadores .cmd/.bat que sí encuentra which) y busca en la carpeta actual antes que en el PATH.
    ejecutable = shutil.which(args[0]) or args[0]
    try:
        proc = subprocess.run([ejecutable, *args[1:]], capture_output=True, encoding="utf-8", errors="replace",
                              timeout=timeout, env=entorno_herramientas(), stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return Resultado(127, "", f"no se encontró {args[0]}")
    except subprocess.TimeoutExpired:
        return Resultado(124, "", f"no terminó en {timeout:.0f} s")
    return Resultado(proc.returncode, proc.stdout, proc.stderr)


def _perfiles(args: argparse.Namespace) -> list[str] | None:
    return args.perfil or None


def _instaladas(repos: list[Repo]) -> list[Repo]:
    return [r for r in repos if r.ejecutables and shutil.which(r.ejecutables[0])]


def _tabla(filas: list[list[str]], encabezado: list[str]) -> str:
    anchos = [max(len(str(x)) for x in col) for col in zip(encabezado, *filas, strict=True)]
    lineas = ["  ".join(str(c).ljust(a) for c, a in zip(encabezado, anchos, strict=True)),
              "  ".join("─" * a for a in anchos)]
    lineas += ["  ".join(str(c).ljust(a) for c, a in zip(fila, anchos, strict=True)) for fila in filas]
    return "\n".join(lineas)


# ── comandos ─────────────────────────────────────────────────────────────────────────────

def cmd_listar(args: argparse.Namespace, manifiesto: Manifiesto) -> int:
    repos = manifiesto.seleccionar(_perfiles(args))
    if args.json:
        print(json.dumps([{"nombre": r.nombre, "paquete": r.paquete, "ejecutables": r.ejecutables,
                           "perfiles": r.perfiles, "requisito": r.requisito_git(),
                           "instalada": bool(_instaladas([r]))} for r in repos], ensure_ascii=False, indent=2))
        return 0
    filas = [[r.nombre, ", ".join(r.perfiles), "sí" if _instaladas([r]) else "no"] for r in repos]
    print(_tabla(filas, ["herramienta", "perfiles", "instalada"]))
    print(f"\nManifiesto: {manifiesto.origen}")
    return 0


def aprovisionar_jplag(
    destino: Path | None = None,
    url: str = JPLAG_URL_DEFAULT,
    sha256_esperado: str | None = None,
    simular: bool = False,
) -> tuple[bool, str]:
    """Descarga y verifica opcionalmente por SHA-256 el JAR de JPlag en destino."""
    ruta = destino or Path(os.environ.get("JPLAG_JAR", str(JPLAG_JAR_DEFAULT)))
    esperado = (sha256_esperado if sha256_esperado is not None else os.environ.get(JPLAG_SHA256_ENV, "")).strip().lower()
    if simular:
        return True, f"$ descarga {url} -> {ruta}"
    try:
        with urllib.request.urlopen(url, timeout=60) as resp:
            contenido = resp.read()
    except (OSError, ValueError) as exc:
        return False, f"No se pudo descargar jplag.jar desde {url}: {exc}"
    calculado = hashlib.sha256(contenido).hexdigest().lower()
    if esperado and calculado != esperado:
        return False, f"SHA-256 inválido para jplag.jar: esperado {esperado}, obtenido {calculado}"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido)
    return True, f"jplag.jar instalado en {ruta} (sha256={calculado})"


def cmd_instalar(args: argparse.Namespace, manifiesto: Manifiesto) -> int:
    if args.desde_archivo:
        return _instalar_offline(args)
    setup_jplag = getattr(args, "setup_jplag", False)
    if not args.perfil and not args.todo and not setup_jplag:
        print("Indicá qué instalar: --perfil estudiante|analisis|docente|contenido|aula (repetible) o --todo.",
              file=sys.stderr)
        return 2
    if args.editable and not args.local:
        print("--editable solo tiene sentido con --local RAIZ (los clones que se van a editar).", file=sys.stderr)
        return 2
    if not args.simular and (args.perfil or args.todo) and shutil.which("uv") is None:
        print(f"Error: mother instala con uv y no está en el PATH. Instalalo siguiendo {URL_UV}", file=sys.stderr)
        return 1
    fallidas = []
    seleccionados = (
        manifiesto.seleccionar(
            None if args.todo else _perfiles(args),
            excluir=getattr(args, "excluir", None),
        )
        if (args.perfil or args.todo)
        else []
    )
    for repo in seleccionados:
        comando = ["uv", "tool", "install"]
        if args.forzar:
            comando.append("--force")
        if args.local and args.editable:
            # Modo docente: los cambios en el clon se ven sin reinstalar (lo que hacía install_tools.sh).
            comando += ["--editable", repo.requisito_local(args.local)]
        elif args.local:
            # --reinstall-package: sin él uv reutiliza una rueda cacheada y se prueba código viejo.
            comando += ["--reinstall-package", repo.paquete, repo.requisito_local(args.local)]
        else:
            comando.append(repo.requisito_git())
        print("$ " + " ".join(f'"{c}"' if " " in c else c for c in comando), flush=True)
        if not args.simular and subprocess.run(comando).returncode != 0:
            fallidas.append(repo.nombre)
    if (
        getattr(args, "setup_construct", False)
        and any(r.nombre == "construct" for r in seleccionados)
        and "construct" not in fallidas
    ):
        cmd_setup = ["construct", "setup"] + (["--forzar"] if args.forzar else [])
        print("$ " + " ".join(cmd_setup), flush=True)
        if not args.simular and subprocess.run(cmd_setup).returncode != 0:
            fallidas.append("construct (setup)")
    if setup_jplag:
        ok_jplag, msg_jplag = aprovisionar_jplag(simular=args.simular)
        print(msg_jplag, flush=True)
        if not ok_jplag:
            fallidas.append("jplag.jar")
    if fallidas:
        print(f"\nNo se pudieron instalar: {', '.join(fallidas)}", file=sys.stderr)
        return 1
    return 0


def _instalar_offline(args: argparse.Namespace) -> int:
    """`instalar --desde-archivo`: el paquete de `empaquetar-offline`, sin red (mother.offline)."""
    from mother.offline import ErrorDePaquete, instalar_desde_archivo
    from mother.reparar import directorios_uv

    if not args.desde_archivo.is_file():
        print(f"Error: no existe {args.desde_archivo}", file=sys.stderr)
        return 2
    try:
        return instalar_desde_archivo(args.desde_archivo, forzar=args.forzar, simular=args.simular,
                                      binarios=directorios_uv()[1])
    except ErrorDePaquete as error:
        print(f"Error: {error}. No se instaló nada.", file=sys.stderr)
        return 1


def cmd_empaquetar(args: argparse.Namespace, manifiesto: Manifiesto) -> int:
    from mother.offline import ErrorDePaquete, empaquetar, tamanio, version_python

    perfiles = _perfiles(args) or ["estudiante"]
    repos = manifiesto.seleccionar(perfiles)
    salida = args.salida or Path(f"mother-offline-{'-'.join(perfiles)}.tar.gz")
    jplag_jar = args.jplag
    if jplag_jar is None and args.con_jplag:
        jplag_jar = Path.home() / ".local" / "share" / "p1-tools" / "jars" / "jplag.jar"
    try:
        datos = empaquetar(repos, salida, perfiles=perfiles, cuatrimestre=manifiesto.cuatrimestre_vigente or None,
                           python=args.python or version_python(), zipapps=not args.sin_zipapps, jplag_jar=jplag_jar)
    except ErrorDePaquete as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"\n✓ {salida} ({tamanio(salida)}): {len(datos['herramientas'])} herramientas, "
          f"{sum(1 for a in datos['archivos'] if a.startswith('ruedas/'))} ruedas para Python {datos['python']} "
          f"en {datos['plataforma']}" + (f", {', '.join(Path(z).name for z in datos['zipapps'])}" if datos["zipapps"] else "")
          + f".\nInstalalo sin red con: python3 mother.pyz instalar --desde-archivo {salida.name}")
    return 0


def cmd_actualizar(args: argparse.Namespace, manifiesto: Manifiesto) -> int:
    repos = _instaladas(manifiesto.seleccionar(_perfiles(args)))
    fallidas = []
    for repo in repos:
        comando = ["uv", "tool", "upgrade", repo.paquete]
        print("$ " + " ".join(comando), flush=True)
        if not args.simular and subprocess.run(comando).returncode != 0:
            fallidas.append(repo.nombre)
    if fallidas:
        print(f"\nNo se pudieron actualizar: {', '.join(fallidas)}", file=sys.stderr)
        return 1
    return 0


def _chequeos_base() -> list[dict]:
    chequeos = [{
        "nombre": "python", "requerido": True, "ok": sys.version_info >= (3, 11),
        "detalle": sys.version.split()[0], "proposito": "Ejecutar mother y las herramientas",
        "sugerencia": "" if sys.version_info >= (3, 11) else "Instalá Python 3.11 o posterior",
    }]
    for nombre, proposito, sugerencia in (
        ("uv", "Instalar y actualizar las herramientas desde git", f"Instalá uv: {URL_UV}"),
        ("git", "Descargar las herramientas de GitHub", "sudo apt install git (o Git for Windows)"),
    ):
        ruta = shutil.which(nombre)
        version = correr([nombre, "--version"], timeout=10).salida.strip().splitlines() if ruta else []
        chequeos.append({"nombre": nombre, "requerido": True, "ok": bool(ruta),
                         "detalle": (version[0] if version else "") if ruta else "No encontrado en el PATH",
                         "proposito": proposito, "sugerencia": "" if ruta else sugerencia})
    ruta_jplag = Path(os.environ.get("JPLAG_JAR", str(JPLAG_JAR_DEFAULT)))
    chequeos.append({
        "nombre": "jplag",
        "requerido": False,
        "ok": ruta_jplag.is_file(),
        "detalle": str(ruta_jplag) if ruta_jplag.is_file() else "no instalado (opcional: winnowing como fallback)",
        "proposito": "Detección de similitud estructural multi-lenguaje (perfil docente)",
        "sugerencia": "" if ruta_jplag.is_file() else "mother instalar --perfil docente --setup-jplag",
    })
    return chequeos


def _chequeo_comandos(manifiesto: Manifiesto, perfiles: list[str] | None) -> list[dict]:
    """Shims huérfanos, permisos y enlaces faltantes (lo que arregla `doctor --fix`)."""
    from mother.reparar import diagnosticar, directorios_uv

    entornos, binarios = directorios_uv()
    if entornos is None or binarios is None:
        return []
    pendientes = diagnosticar(manifiesto.seleccionar(perfiles), entornos, binarios)
    detalle = (f"{len(pendientes)} para reparar: " + ", ".join(sorted({Path(r.objetivo).name for r in pendientes}))
               if pendientes else f"apuntan a su entorno ({binarios})")
    return [{"nombre": "comandos", "requerido": False, "ok": not pendientes, "detalle": detalle,
             "proposito": "Comandos de las herramientas en el PATH",
             "sugerencia": "mother doctor --fix" if pendientes else ""}]


def informe_doctor(manifiesto: Manifiesto, perfiles: list[str] | None) -> dict:
    """Doctor agregado: el propio de mother más el `doctor --json` de cada herramienta instalada."""
    chequeos = _chequeos_base()
    chequeos += _chequeo_comandos(manifiesto, perfiles)
    herramientas = {}
    requeridas = {r.nombre for r in manifiesto.seleccionar(perfiles)} if perfiles else set()
    for repo in manifiesto.seleccionar(perfiles):
        if repo.nombre == "mother":
            # mother está en el manifiesto (se instala con todos los perfiles): consultar su propio
            # doctor lo volvía recursivo, cada nivel esperando al siguiente hasta agotar los tiempos.
            continue
        ejecutable = repo.ejecutables[0]
        if not shutil.which(ejecutable):
            chequeos.append({"nombre": repo.nombre, "requerido": repo.nombre in requeridas, "ok": False,
                             "detalle": "no instalada", "proposito": ", ".join(repo.perfiles),
                             "sugerencia": f"mother instalar --perfil {repo.perfiles[0]}" if repo.perfiles else ""})
            continue
        res = correr([ejecutable, "doctor", "--json"])
        try:
            datos = json.loads(res.salida)
            ok = bool(datos.get("ok", res.rc == 0))
            herramientas[repo.nombre] = datos
            fallas = [c.get("nombre", "?") for c in datos.get("chequeos", []) if c.get("requerido") and not c.get("ok")]
            detalle = "doctor ok" if ok else f"faltan: {', '.join(fallas) or 'ver su doctor'}"
        except (json.JSONDecodeError, AttributeError):
            ok, detalle = False, f"doctor --json no devolvió JSON (código {res.rc})"
        chequeos.append({"nombre": repo.nombre, "requerido": repo.nombre in requeridas, "ok": ok, "detalle": detalle,
                         "proposito": ", ".join(repo.perfiles),
                         "sugerencia": "" if ok else f"{ejecutable} doctor"})
    return {
        "schema_version": SCHEMA_VERSION,
        "herramienta": "mother",
        "version": __version__,
        "ok": all(c["ok"] for c in chequeos if c["requerido"]),
        "chequeos": chequeos,
        "herramientas": herramientas,
        "manifiesto": manifiesto.origen,
    }


def _reparar(args: argparse.Namespace, manifiesto: Manifiesto) -> list[dict] | None:
    """`doctor --fix`: shims huérfanos, permisos y enlaces (mother.reparar). None si no hay uv."""
    from mother.reparar import aplicar, diagnosticar, directorios_uv

    entornos, binarios = directorios_uv()
    if entornos is None or binarios is None:
        print(f"No se puede reparar: uv no está en el PATH ({URL_UV}).", file=sys.stderr)
        return None
    reparaciones = diagnosticar(manifiesto.seleccionar(_perfiles(args)), entornos, binarios)
    if not args.simular:
        aplicar(reparaciones)
    if not args.json:
        if not reparaciones:
            print("✓ Nada que reparar: los comandos de las herramientas apuntan a su entorno.\n")
        for r in reparaciones:
            marca = "·" if r.hecha is None else ("✓" if r.hecha else "✗")
            print(f"{marca} {r.accion}: {r.objetivo} ({r.detalle}){' — ' + r.error if r.error else ''}")
        if reparaciones:
            print("(simulación: no se cambió nada)\n" if args.simular else "")
    return [r.to_dict() for r in reparaciones]


def cmd_doctor(args: argparse.Namespace, manifiesto: Manifiesto) -> int:
    reparaciones = _reparar(args, manifiesto) if args.fix else None
    if args.fix and reparaciones is None:
        return 1
    datos = informe_doctor(manifiesto, _perfiles(args))
    if reparaciones is not None:
        datos["reparaciones"] = reparaciones
    if args.json:
        print(json.dumps(datos, ensure_ascii=False, indent=2))
    else:
        filas = [[c["nombre"], "✓" if c["ok"] else ("✗" if c["requerido"] else "–"), c["detalle"],
                  c["sugerencia"]] for c in datos["chequeos"]]
        print(_tabla(filas, ["componente", "estado", "detalle", "cómo resolverlo"]))
        print("\n✓ Está todo lo requerido." if datos["ok"] else "\n✗ Falta al menos un componente requerido.")
    return 0 if datos["ok"] else 1


def cmd_versiones(args: argparse.Namespace, manifiesto: Manifiesto) -> int:
    filas = []
    for repo in manifiesto.seleccionar(_perfiles(args)):
        ejecutable = repo.ejecutables[0]
        if shutil.which(ejecutable):
            lineas = correr([ejecutable, "--version"], timeout=30).salida.strip().splitlines()
            instalada = lineas[0] if lineas else "?"
        else:
            instalada = "no instalada"
        filas.append({"herramienta": repo.nombre, "instalada": instalada, "esperada": repo.ref or "rama principal"})
    cuatrimestre = getattr(args, "cuatrimestre", None) or manifiesto.cuatrimestre_vigente
    if cuatrimestre and not args.json:
        print(f"Versiones fijadas para el cuatrimestre {cuatrimestre}.")
    if args.json:
        print(json.dumps(filas, ensure_ascii=False, indent=2))
    else:
        print(_tabla([list(f.values()) for f in filas], ["herramienta", "instalada", "esperada (manifiesto)"]))
    return 0


RE_TAG_RELEASE = re.compile(r"^refs/tags/(\d{4})-([A-C])\.(\d+)(\^\{\})?$")
RE_TAG_SEMVER = re.compile(r"^refs/tags/v(\d+)\.(\d+)\.(\d+)(\^\{\})?$")
RE_COMMIT_COMPLETO = re.compile(r"^[0-9a-f]{40}$")


def _ultimo_tag(url: str) -> tuple[str, str] | None:
    """(tag <año-release.minor> o vX.Y.Z más alto publicado, commit al que apunta), o None si no hay ninguno."""
    res = correr(["git", "ls-remote", "--tags", url], timeout=30)
    if res.rc != 0:
        return None
    commits: dict[tuple[int, int, int, int], dict[bool, str]] = {}
    nombres: dict[tuple[int, int, int, int], str] = {}
    for linea in res.salida.splitlines():
        partes = linea.split()
        if len(partes) != 2:
            continue
        m_rel = RE_TAG_RELEASE.match(partes[1])
        if m_rel:
            clave = (1, int(m_rel[1]), ord(m_rel[2]), int(m_rel[3]))
            nombres[clave] = f"{m_rel[1]}-{m_rel[2]}.{m_rel[3]}"
            commits.setdefault(clave, {})[bool(m_rel[4])] = partes[0]
            continue
        m_sem = RE_TAG_SEMVER.match(partes[1])
        if m_sem:
            clave = (0, int(m_sem[1]), int(m_sem[2]), int(m_sem[3]))
            nombres[clave] = f"v{int(m_sem[1])}.{int(m_sem[2])}.{int(m_sem[3])}"
            commits.setdefault(clave, {})[bool(m_sem[4])] = partes[0]
    if not commits:
        return None
    mayor = max(commits)
    # Un tag anotado trae también la línea pelada (^{}) con el commit; uno liviano, solo la suya.
    commit = commits[mayor].get(True) or commits[mayor][False]
    return nombres[mayor], commit


def cmd_fijar(args: argparse.Namespace, manifiesto: Manifiesto) -> int:
    """Imprime [cuatrimestres."C"] con el commit actual de la rama principal de cada repo (git
    ls-remote), o con su último tag <año-release.minor> (--tags): se pega en ecosistema.toml y se
    publica junto con cuatrimestre_vigente."""
    matriz, sin_dato, avisos = {}, [], []
    for repo in manifiesto.seleccionar(_perfiles(args)):
        res = correr(["git", "ls-remote", repo.url, "HEAD"], timeout=30)
        commit = res.salida.split()[0] if res.rc == 0 and res.salida.strip() else ""
        if not commit:
            sin_dato.append(repo.nombre)
            continue
        if args.tags:
            tag = _ultimo_tag(repo.url)
            if tag is None:
                avisos.append(f"{repo.nombre}: sin tags de release, se fija el commit")
            else:
                if tag[1] != commit:
                    avisos.append(f"{repo.nombre}: hay commits publicados después de {tag[0]} (¿falta el release?)")
                matriz[repo.nombre] = tag[0]
                continue
        matriz[repo.nombre] = commit
    if args.json:
        print(json.dumps({"cuatrimestre": args.nombre, "matriz": matriz, "sin_dato": sin_dato, "avisos": avisos},
                         ensure_ascii=False, indent=2))
    else:
        print(f'[cuatrimestres."{args.nombre}"]')
        for nombre, commit in matriz.items():
            print(f'{nombre} = "{commit}"')
        for nombre in sin_dato:
            print(f"# {nombre}: no se pudo consultar el repositorio", file=sys.stderr)
        for aviso in avisos:
            print(f"# {aviso}", file=sys.stderr)
    return 1 if sin_dato else 0


# Lo único que no se mueve: un tag de versión (<año-release.minor> o SemVer heredado) o un commit
# completo. Una rama (main) o un commit abreviado pueden cambiar de destino, y entonces dos
# estudiantes del mismo cuatrimestre instalan cosas distintas.
RE_REF_INMUTABLE = re.compile(r"^(?:[0-9a-f]{40}|\d{4}-[A-C]\.\d+|v\d+\.\d+\.\d+)$")


def auditar_matriz(manifiesto: Manifiesto, cuatrimestre: str | None, perfiles: list[str] | None,
                   remoto: bool = False, solo_tags: bool = False) -> dict:
    """Problemas y avisos de la matriz de versiones de un cuatrimestre (por defecto, el vigente)."""
    nombre = cuatrimestre or manifiesto.cuatrimestre_vigente or None
    problemas: list[str] = []
    avisos: list[str] = []
    if nombre is None:
        avisos.append("el manifiesto no tiene cuatrimestre_vigente: mother instala la rama principal de "
                      "cada repo (mutable); fijala con `mother fijar <año-release.minor> --tags`")
        return {"cuatrimestre": None, "problemas": problemas, "avisos": avisos, "fijadas": {}}
    if nombre not in manifiesto.cuatrimestres:
        problemas.append(f"no hay [cuatrimestres.\"{nombre}\"] en el manifiesto")
        return {"cuatrimestre": nombre, "problemas": problemas, "avisos": avisos, "fijadas": {}}
    matriz = manifiesto.cuatrimestres[nombre]
    fijadas: dict[str, str] = {}
    for repo in manifiesto.seleccionar(perfiles):
        ref = matriz.get(repo.nombre) or repo.ref
        if not ref:
            problemas.append(f"{repo.nombre}: sin fijar en {nombre}: se instalaría la rama principal (mutable)")
            continue
        fijadas[repo.nombre] = ref
        if not RE_REF_INMUTABLE.match(ref):
            problemas.append(f"{repo.nombre}: «{ref}» no es un tag <año-release.minor> ni un commit completo de 40 caracteres "
                             f"(una rama o un commit abreviado pueden moverse)")
            continue
        es_commit = bool(RE_COMMIT_COMPLETO.match(ref))
        if solo_tags and es_commit:
            problemas.append(f"{repo.nombre}: fijada a un commit ({ref[:12]}…), no a un tag <año-release.minor>")
        if remoto:
            res = correr(["git", "ls-remote", repo.url, f"refs/tags/{ref}", f"refs/heads/{ref}"], timeout=30)
            if res.rc != 0:
                avisos.append(f"{repo.nombre}: no se pudo consultar {repo.url}")
            elif f"refs/heads/{ref}" in res.salida:
                problemas.append(f"{repo.nombre}: «{ref}» también es una rama de {repo.url}")
            elif not es_commit and f"refs/tags/{ref}" not in res.salida:
                problemas.append(f"{repo.nombre}: el tag {ref} no está publicado en {repo.url}")
    return {"cuatrimestre": nombre, "problemas": problemas, "avisos": avisos, "fijadas": fijadas}


def cmd_auditar(args: argparse.Namespace, manifiesto: Manifiesto) -> int:
    datos = auditar_matriz(manifiesto, args.cuatrimestre, _perfiles(args), remoto=args.remoto,
                           solo_tags=args.solo_tags)
    if args.exigir_vigente and datos["cuatrimestre"] is None:
        datos["problemas"].append("falta cuatrimestre_vigente (--exigir-vigente)")
    if args.json:
        print(json.dumps({"schema_version": SCHEMA_VERSION, **datos, "ok": not datos["problemas"]},
                         ensure_ascii=False, indent=2))
    else:
        for aviso in datos["avisos"]:
            print(f"· {aviso}")
        for problema in datos["problemas"]:
            print(f"✗ {problema}")
        if not datos["problemas"] and datos["cuatrimestre"]:
            print(f"✓ Cuatrimestre {datos['cuatrimestre']}: {len(datos['fijadas'])} herramientas fijadas a tags o "
                  f"commits completos.")
    return 1 if datos["problemas"] else 0


def contrato(ejecutable: str) -> dict:
    """-h/--help, --version/-v y doctor --json (LINEAMIENTOS §3.2)."""
    resultado: dict = {"ejecutable": ejecutable}
    for opcion in ("--help", "-h", "--version", "-v"):
        res = correr([ejecutable, opcion])
        resultado[opcion] = res.rc == 0 and "Traceback" not in res.salida + res.error
    res = correr([ejecutable, "doctor", "--json"])
    try:
        resultado["doctor --json"] = "schema_version" in json.loads(res.salida)
    except (json.JSONDecodeError, TypeError):
        resultado["doctor --json"] = False
    resultado["cumple"] = all(v for k, v in resultado.items() if k != "ejecutable")
    return resultado


def cmd_autoprueba(args: argparse.Namespace, manifiesto: Manifiesto) -> int:
    repos = manifiesto.seleccionar(_perfiles(args))
    instaladas = _instaladas(repos)
    faltan = [r.nombre for r in repos if r not in instaladas]
    resultados = [contrato(r.ejecutables[0]) for r in instaladas]
    if args.json:
        print(json.dumps({"schema_version": SCHEMA_VERSION, "resultados": resultados, "no_instaladas": faltan},
                         ensure_ascii=False, indent=2))
    else:
        columnas = ["--help", "-h", "--version", "-v", "doctor --json"]
        print(_tabla([[r["ejecutable"], *("✓" if r[c] else "✗" for c in columnas)] for r in resultados],
                     ["ejecutable", *columnas]))
        cumplen = sum(r["cumple"] for r in resultados)
        print(f"\nCumplen el contrato: {cumplen}/{len(resultados)}")
        if faltan:
            print(f"No instaladas: {', '.join(faltan)}")
    return 0 if all(r["cumple"] for r in resultados) and not (faltan and args.perfil) else 1


def cmd_sistema(args: argparse.Namespace, manifiesto: Manifiesto) -> int:
    requeridos = sorted({s for r in manifiesto.seleccionar(_perfiles(args)) for s in r.sistema})
    faltan = [s for s in requeridos if shutil.which(s) is None]
    for programa in requeridos:
        print(f"{'✓' if programa not in faltan else '✗'} {programa}")
    return 1 if faltan else 0


# ── entrada ──────────────────────────────────────────────────────────────────────────────

def _salida_en_utf8() -> None:
    """Escribe en UTF-8 aunque la salida esté redirigida.

    En Windows, con la salida redirigida (a un archivo, a otro programa o en un runner de CI),
    Python escribe con la página de códigos (cp1252) y los ✓, ✗ y ─ de las tablas hacían fallar a
    mother con UnicodeEncodeError. La consola de Windows ya escribe en UTF-8 (PEP 528).
    """
    for flujo in (sys.stdout, sys.stderr):
        codificacion = (getattr(flujo, "encoding", None) or "").lower().replace("-", "").replace("_", "")
        if codificacion != "utf8" and hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8")


# Textos de argparse en español (LINEAMIENTOS §4.2, N-ECO-14). mother no puede depender de yutani
# (solo biblioteca estándar), así que la tabla vive acá: argparse busca cada texto con
# `_()`/`ngettext()` al usarlo y traducir_argparse() reemplaza esas funciones. Un texto que no está
# (de otra versión de Python) queda en inglés en lugar de fallar. Misma redacción que yutani.
TEXTOS_ARGPARSE = {
    "usage: ": "uso: ",
    "positional arguments": "argumentos",
    "options": "opciones",
    "subcommands": "subcomandos",
    "show this help message and exit": "muestra esta ayuda y sale",
    "show program's version number and exit": "muestra la versión y sale",
    " (default: %(default)s)": " (por defecto: %(default)s)",
    "argument %(argument_name)s: %(message)s": "argumento %(argument_name)s: %(message)s",
    "the following arguments are required: %s": "faltan los argumentos obligatorios: %s",
    "one of the arguments %s is required": "falta uno de estos argumentos: %s",
    "unrecognized arguments: %s": "argumentos no reconocidos: %s",
    "not allowed with argument %s": "no se puede usar junto con %s",
    "ambiguous option: %(option)s could match %(matches)s": "opción ambigua: %(option)s puede ser %(matches)s",
    "expected one argument": "necesita un valor",
    "expected at most one argument": "admite como máximo un valor",
    "expected at least one argument": "necesita al menos un valor",
    "ignored explicit argument %r": "no lleva valor: %r",
    "invalid %(type)s value: %(value)r": "valor inválido (%(type)s): %(value)r",
    "invalid choice: %(value)r (choose from %(choices)s)": "%(value)r no es ninguna de estas opciones: %(choices)s",
    "can't open '%(filename)s': %(error)s": "no se puede abrir '%(filename)s': %(error)s",
    "argument '%(argument_name)s' is deprecated": "el argumento '%(argument_name)s' está obsoleto",
    "option '%(option)s' is deprecated": "la opción '%(option)s' está obsoleta",
    "command '%(parser_name)s' is deprecated": "el comando '%(parser_name)s' está obsoleto",
    "%(prog)s: warning: %(message)s\n": "%(prog)s: aviso: %(message)s\n",
}
PLURALES_ARGPARSE = {
    ("expected %s argument", "expected %s arguments"): ("necesita %s valor", "necesita %s valores"),
}


def _texto_argparse(mensaje: str) -> str:
    return TEXTOS_ARGPARSE.get(mensaje, mensaje)


def _plural_argparse(singular: str, plural: str, n: int) -> str:
    singular, plural = PLURALES_ARGPARSE.get((singular, plural), (singular, plural))
    return singular if n == 1 else plural


def traducir_argparse() -> None:
    """Pasa al español la ayuda y los errores de argparse (idempotente)."""
    modulo = vars(argparse)
    if "_" in modulo:
        modulo["_"] = _texto_argparse
    if "ngettext" in modulo:
        modulo["ngettext"] = _plural_argparse


def construir_parser() -> argparse.ArgumentParser:
    traducir_argparse()
    parser = argparse.ArgumentParser(
        prog="mother",
        description="Instala, actualiza y diagnostica las herramientas del ecosistema de Programación 1 "
                    "(siempre desde git, nunca por nombre en PyPI).",
    )
    parser.add_argument("-v", "--version", action="version", version=f"mother {__version__}")
    parser.add_argument("--manifiesto", help="ruta o URL de ecosistema.toml (por defecto, el publicado en toolbox)")
    parser.add_argument("--org", metavar="ORG",
                        help="seleccionar el toolbox de una organización: c/p1, python/py/comun o java/p2")
    parser.add_argument("--sin-red", action="store_true", help="no descargar el manifiesto: usar la caché o la copia incluida")
    parser.add_argument("--cuatrimestre", metavar="C",
                        help="usar las versiones fijadas para este cuatrimestre (por defecto, el vigente del manifiesto)")
    sub = parser.add_subparsers(dest="comando", metavar="COMANDO")

    def perfil(p: argparse.ArgumentParser) -> None:
        p.add_argument("--perfil", action="append", metavar="PERFIL",
                       help="estudiante, analisis, docente, contenido o aula (repetible)")

    p = sub.add_parser("listar", help="herramientas del manifiesto y si están instaladas")
    perfil(p)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("instalar", help="instala las herramientas de un perfil desde git")
    perfil(p)
    p.add_argument("--todo", action="store_true", help="todas las herramientas activas")
    p.add_argument("--local", type=Path, metavar="RAIZ",
                   help="instalar desde clones locales en RAIZ/<carpeta> (prueba sin el monorepo)")
    p.add_argument("--editable", action="store_true",
                   help="con --local: instalar en modo editable (los cambios del clon se ven sin reinstalar)")
    p.add_argument("--forzar", action="store_true", help="reinstalar aunque ya esté instalada (uv --force)")
    p.add_argument("--simular", action="store_true", help="mostrar los comandos sin ejecutarlos")
    p.add_argument("--excluir", action="append", metavar="HERRAMIENTA",
                   help="no instalar esta herramienta (repetible, ej. construct dentro de la VM)")
    p.add_argument("--setup-construct", action="store_true",
                   help="ejecutar `construct setup` tras instalar construct para descargar la imagen del Guest")
    p.add_argument("--setup-jplag", action="store_true",
                   help="descargar jplag.jar en ~/.local/share/p1-tools/jars/jplag.jar para el perfil docente")
    p.add_argument("--desde-archivo", type=Path, metavar="PAQUETE",
                   help="instalar sin red desde el .tar.gz de `mother empaquetar-offline` (verifica cada suma SHA-256)")

    p = sub.add_parser("actualizar", help="actualiza las herramientas instaladas")
    perfil(p)
    p.add_argument("--simular", action="store_true")

    p = sub.add_parser("doctor", help="diagnóstico agregado: mother más el doctor de cada herramienta")
    perfil(p)
    p.add_argument("--json", action="store_true", help="informe JSON con schema_version")
    p.add_argument("--fix", action="store_true",
                   help="reparar antes del diagnóstico: shims huérfanos, permisos de ejecución y enlaces faltantes")
    p.add_argument("--simular", action="store_true", help="con --fix: mostrar qué se repararía sin cambiar nada")

    p = sub.add_parser("versiones", help="versión instalada de cada herramienta")
    perfil(p)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("autoprueba", help="verifica el contrato de línea de comandos de lo instalado")
    perfil(p)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("sistema", help="programas del sistema que necesita un perfil (gcc, gdb…)")
    perfil(p)

    p = sub.add_parser("fijar", help="la matriz de versiones de un cuatrimestre con el último commit (o tag) de cada repo")
    perfil(p)
    p.add_argument("nombre", metavar="RELEASE", help="por ejemplo 2027-A.0")
    p.add_argument("--tags", action="store_true",
                   help="fijar el último tag <año-release.minor> de cada repo en lugar del último commit")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("empaquetar-offline",
                       help="un .tar.gz con las ruedas y los zipapps de un perfil, para instalar sin red")
    perfil(p)
    p.add_argument("-o", "--salida", type=Path, metavar="ARCHIVO",
                   help="por defecto, mother-offline-<perfil>.tar.gz en la carpeta actual")
    p.add_argument("--python", metavar="X.Y", help="versión de Python de las máquinas del laboratorio (por defecto, esta)")
    p.add_argument("--sin-zipapps", action="store_true", help="sin mother.pyz ni ripley.pyz")
    p.add_argument("--jplag", type=Path, metavar="ARCHIVO", help="incluir este jplag.jar en el paquete offline")
    p.add_argument("--con-jplag", action="store_true",
                   help="incluir ~/.local/share/p1-tools/jars/jplag.jar en el paquete offline")

    p = sub.add_parser("auditar", help="la matriz del cuatrimestre fijada a tags o commits completos, nunca a ramas (para el CI)")
    perfil(p)
    p.add_argument("--remoto", action="store_true",
                   help="consultar cada repo: que el tag esté publicado y que no haya una rama con ese nombre")
    p.add_argument("--solo-tags", action="store_true", help="un commit fijado también es un problema (pide releases)")
    p.add_argument("--exigir-vigente", action="store_true",
                   help="sin cuatrimestre_vigente es un problema (no un aviso)")
    p.add_argument("--json", action="store_true")
    return parser


COMANDOS = {"listar": cmd_listar, "instalar": cmd_instalar, "actualizar": cmd_actualizar, "doctor": cmd_doctor,
            "versiones": cmd_versiones, "autoprueba": cmd_autoprueba, "sistema": cmd_sistema, "fijar": cmd_fijar,
            "auditar": cmd_auditar, "empaquetar-offline": cmd_empaquetar}


def main(argv: list[str] | None = None) -> int:
    _salida_en_utf8()
    parser = construir_parser()
    args = parser.parse_args(argv)
    if args.comando is None:
        parser.print_help()
        return 0
    try:
        manifiesto = cargar(resolver_manifiesto(args.manifiesto, org=args.org), usar_red=not args.sin_red)
        if args.comando not in ("fijar", "auditar"):
            manifiesto.aplicar_cuatrimestre(args.cuatrimestre)
        return COMANDOS[args.comando](args, manifiesto)
    except ManifiestoInvalido as error:
        if os.environ.get("P1_DEPURAR"):
            raise
        print(f"Error: {error}", file=sys.stderr)
        return 1


def _principal() -> None:
    """Punto de entrada del zipapp (zipapp no usa el código de salida de main)."""
    sys.exit(main())


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
