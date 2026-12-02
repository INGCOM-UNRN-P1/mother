# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/);
versiones según [SemVer](https://semver.org/lang/es/).

## [2027-A.0] - 2026-12-02

### Agregado

- **cli**: generalizar mother por organización (--org) y mover a INGCOM-UNRN (`62ddfae`)
- **manifiesto**: soportar binarios instalables (dibu) y sincronizar ecosistema (`2e1ed63`)
- **offline**: incluir jplag.jar verificado por SHA-256 en paquetes offline (`826c5ab`)
- **perfiles**: activar ripley-py/java y perfiles python/java-estudiante (`30d31d1`)
- **instalar**: soportar --setup-jplag y chequeo opcional en doctor (`8f17bb6`)
- **instalar**: soportar --excluir y --setup-construct para distribución del Guest (`2e6b360`)
- **cli**: soportar formato de releases <año-release.minor> en fijar y auditar (`48e5670`)
- **offline**: empaquetar-offline e instalar --desde-archivo para laboratorios sin red (Ola 11) (`2a6766e`)
- **auditar**: la matriz del cuatrimestre, sólo con tags o commits completos (Ola 11) (`5499215`)
- **doctor**: --fix repara shims huérfanos, permisos y enlaces de las herramientas (Ola 11, QoL #182) (`992c9fd`)
- **instalar**: --editable con --local para el modo docente de install_tools.sh (`71881b4`)
- **fijar**: --tags fija el último vX.Y.Z publicado de cada repo y avisa si falta un release (`94d7b49`)
- **versiones**: matriz de versiones por cuatrimestre en el manifiesto y mother fijar (`71b3fe8`)

### Documentación

- **readme**: actualizar información de contacto (`bc31794`)
- **readme**: regenerar la referencia de comandos (empaquetar-offline y auditar) (`ae0248b`)
- **readme**: actualizar referencia generada con mother fijar (N-ECO-09) (`f53f696`)

### Mantenimiento

- **manifiesto**: sincronizar copia de p1-tools sin repos exclusivos de Python/Java (`d85a93a`)
- **manifiesto**: sincronizar ecosistema.toml (`fd2a316`)
- **manifiesto**: sincronizar ecosistema.toml con p1-tools (`8ae8bba`)
- **manifiesto**: activar ripley-py y ripley-java en copia incluida (`4990cee`)
- **manifiesto**: sincronizar copia de ecosistema.toml con p1-tools (`cfb1531`)
- **ecosistema**: actualizar ripley-py a INGCOM-UNRN/ripley-py (`dc6e1bc`)
- **cli**: agregar pruebas del contrato CLI de mother (`bc4b77f`)
- **ecosistema**: sincronizar manifiesto con p1-tools (`a2ae2bc`)
- **workflows**: actualizar actions a versiones con Node.js 24 (`a818536`)
- **manifiesto**: especificar ruta carpeta en ecosistema.toml (`462cb06`)
- **manifiesto**: quitar actividad-estudiante-ejemplo, que es un caso de corpus (`ff47927`)
- **manifiesto**: marcar grid como retirado, reemplazado por uatu (`c615ea5`)
- **workflows**: actualizar setup-uv a v7 para soporte nativo de Node 24 (`340f5b8`)
- **manifiesto**: copia incluida al día con p1-tools (N-ECO-25) (`30c7eaa`)
- **offline**: alternar plataforma ajena según el sistema operativo (`aad3e43`)
- **release**: publicar SHA256SUMS junto a mother.pyz (Ola 11) (`039f08f`)
- **manifiesto**: copia incluida al día con p1-tools (N-ECO-25) (`506072a`)
- **manifiesto**: voight sin los ejecutables questions y moodle-toolbox (`a39a858`)
- **manifiesto**: moodle-toolbox es ahora el repositorio voight (`940e64a`)
- **manifiesto**: keymaker retirado (`b6e1992`)
- **manifiesto**: moodle-toolbox se llama voight (paquete y ejecutable) (`183742e`)

## [0.2.0] - 2026-10-02

### Agregado

- **cli**: ayuda y errores de argparse en español (N-ECO-14) (`aec09ad`)

### Corregido

- **doctor**: no consultar el doctor de mother desde el de mother (`8835c0f`)
- **manifiesto**: descargarlo del repo en que se publica p1-tools (INGCOM-UNRN-P1/toolbox) (`690f9c3`)
- **windows**: ejecutar la ruta que encontró shutil.which y hacer portables los tests (`51ccc6a`)
- **herramientas**: pedirles la salida en UTF-8 y leerla así (`f46fff6`)
- **salida**: escribir en UTF-8 para no fallar con la salida redirigida en Windows (`7c8b99d`)

### Documentación

- **readme**: limitaciones, códigos de salida y salida JSON (N-ECO-09) (`54f144b`)
- **readme**: referencia generada de requisitos, opciones y comandos (N-ECO-09) (`47c9854`)

### Mantenimiento

- **ecosistema**: sincronizar manifiesto con cambios de toolbox (`530bdbf`)
- **zipapp**: usar la copia incluida de ecosistema.toml si toolbox no está disponible (`1568042`)
- **cli**: aceptar las opciones de argparse con o sin comillas (`581889c`)
- **manifiesto**: actualizar la copia incluida de ecosistema.toml (`6dde63a`)

## [0.1.1] - 2026-09-28

### Corregido

- **manifiesto**: no rechazar tipos ni estados que esta versión no conoce (`8c23c48`)

## [0.1.0] - 2026-09-28

### Agregado

- Comandos `listar`, `instalar`, `actualizar`, `doctor`, `versiones`, `autoprueba`
  y `sistema` sobre el manifiesto `ecosistema.toml` de p1-tools.
- Instalación siempre desde git (`uv tool install git+https://…`), con extras y
  con el campo `ref` del manifiesto para fijar tag o commit.
- Manifiesto desde ruta, URL, caché o copia incluida (funciona sin red).
- Zipapp `mother.pyz` sin dependencias (`scripts/construir_zipapp.py`).
