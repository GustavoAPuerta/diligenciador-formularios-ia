"""Controles de seguridad y trazabilidad del motor (versión 2.8).

- Límites de entrada: tamaño del archivo, estructura del Excel (protección contra «bombas zip») y páginas del PDF.
- ErrorEntrada: errores causados por la entrada, cuyo mensaje se puede mostrar a la persona (no trae detalles internos).
- Huella SHA-256 de cada archivo generado, para verificar después que un archivo es el que entregó la herramienta.
- Declaraciones: datos que el formulario presenta en nombre de la empresa (origen de fondos, PEP, autorizaciones,
  declaraciones juramentadas). Nunca se diligencian en la versión final sin la confirmación expresa de una persona.
- Token de Entra ID para la ruta /api/ia del portal (la clave de función nunca viaja al navegador).
"""
from __future__ import annotations

import hashlib
import io
import os
import re
import time
import zipfile
from functools import lru_cache


class ErrorEntrada(ValueError):
    """La entrada no se puede procesar. El mensaje está escrito para la persona y no contiene detalles internos."""


class NoAutorizado(Exception):
    """El token de la persona falta, venció o no es para este motor."""


MB = 1024 * 1024
MAX_ARCHIVO = int(float(os.environ.get("DF_MAX_ARCHIVO_MB", "15")) * MB)      # archivo original (Excel o PDF)
MAX_CUERPO = int(float(os.environ.get("DF_MAX_CUERPO_MB", "40")) * MB)        # cuerpo JSON completo (archivo en base64 + listas)
MAX_XLSX_PARTES = 3000                    # partes internas del libro
MAX_XLSX_DESCOMPRIMIDO = 150 * MB         # tamaño total descomprimido
MAX_XLSX_RELACION = 200                   # relación de compresión de una parte grande (indicio de bomba zip)
MAX_PDF_PAGINAS = int(os.environ.get("DF_MAX_PDF_PAGINAS", "60"))
MAX_PROMPT = 600_000                      # caracteres que acepta la ruta /api/ia


def validar_archivo(data: bytes, tipo: str) -> None:
    """Rechaza archivos vacíos, muy grandes, dañados o con estructura sospechosa antes de abrirlos."""
    _validado(bytes(data or b""), tipo)


@lru_cache(maxsize=4)
def _validado(data: bytes, tipo: str) -> bool:
    if not data:
        raise ErrorEntrada("No llegó el archivo del formulario.")
    if len(data) > MAX_ARCHIVO:
        raise ErrorEntrada(f"El archivo pesa {len(data) / MB:.1f} MB y el máximo es {MAX_ARCHIVO / MB:.0f} MB.")
    if tipo == "pdf":
        if b"%PDF" not in data[:1024]:
            raise ErrorEntrada("El archivo no es un PDF válido.")
        try:
            from pypdf import PdfReader
            r = PdfReader(io.BytesIO(data))
            if r.is_encrypted and not r.decrypt(""):
                raise ErrorEntrada("El PDF está protegido con contraseña. Pide al cliente una copia sin protección.")
            paginas = len(r.pages)
        except ErrorEntrada:
            raise
        except Exception:  # noqa: BLE001 - cualquier falla de lectura es un PDF dañado
            raise ErrorEntrada("El PDF está dañado y no se puede leer.") from None
        if paginas > MAX_PDF_PAGINAS:
            raise ErrorEntrada(f"El PDF tiene {paginas} páginas y el máximo es {MAX_PDF_PAGINAS}.")
        return True
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        partes = z.infolist()
    except (zipfile.BadZipFile, ValueError):
        raise ErrorEntrada("El archivo no es un Excel válido (.xlsx). Un .xls antiguo debe guardarse antes como .xlsx.") from None
    if len(partes) > MAX_XLSX_PARTES:
        raise ErrorEntrada("El Excel tiene una estructura inusual (demasiadas partes internas) y no se procesa por seguridad.")
    if sum(p.file_size for p in partes) > MAX_XLSX_DESCOMPRIMIDO:
        raise ErrorEntrada("El Excel es demasiado grande al descomprimirlo y no se procesa por seguridad.")
    for p in partes:
        if p.file_size > 5 * MB and p.compress_size and p.file_size / p.compress_size > MAX_XLSX_RELACION:
            raise ErrorEntrada("El Excel tiene una compresión anómala y no se procesa por seguridad.")
        if p.filename.startswith("/") or ".." in p.filename.split("/"):
            raise ErrorEntrada("El Excel tiene rutas internas no válidas y no se procesa por seguridad.")
    if "xl/workbook.xml" not in {p.filename for p in partes}:
        raise ErrorEntrada("El archivo no es un libro de Excel válido (.xlsx).")
    return True


def huella(data: bytes) -> str:
    """SHA-256 en hexadecimal: identifica de forma única el archivo entregado."""
    return hashlib.sha256(data or b"").hexdigest()


# Datos que el formulario declara en nombre de la empresa. Se reconocen por el nombre del campo, salvo que el
# administrador lo marque de forma expresa (Confirmar = Sí / No en la columna Extra de DF_Campos).
DECLARACION = re.compile(
    r"declar|juramen|expuest[ao]s?\s+pol[ií]tic|\bpep\b|origen\s+de\s+(los\s+)?(fondos|recursos|bienes|ingresos)|\bl[ií]cit|lavado\s+de\s+activos|"
    r"financiaci[oó]n\s+del\s+terrorismo|sarlaft|sagrilaft|\blaft\b|\bla/ft\b|autoriz|consentimiento|\bconsiento\b|acepto|acepta\s+(los\s+)?t[eé]rminos|"
    r"tratamiento\s+de\s+(mis\s+|los\s+|sus\s+)?datos|habeas\s+data|certific[oa]\s+que|bajo\s+la\s+gravedad|"
    # habeas data financiero (Ley 1266 de 2008): consulta y reporte ante centrales de riesgo u operadores de información (2.9)
    r"centrales?\s+de\s+(riesgo|informaci[oó]n)|operador(es)?\s+de\s+(informaci[oó]n|bancos\s+de\s+datos)|datacr[eé]dito|transunion|\bcifin\b|"
    r"experian|procr[eé]dito|consult(a|ar)\s+y\s+report|ley\s+1266",
    re.I)


def es_declaracion(campo: dict) -> bool:
    """True si el dato es una declaración o autorización que una persona debe confirmar antes de la versión final."""
    marca = campo.get("confirmar")
    if marca is True or marca is False:
        return marca
    return bool(DECLARACION.search(str(campo.get("nombre") or "")))


# Datos sensibles (Ley 1581 de 2012, arts. 5 a 7; Decreto 1377 de 2013, art. 6) y datos de niños, niñas y adolescentes.
# La herramienta no los diligencia: si un formato los pide, la casilla se omite y la responde el titular fuera de la herramienta.
# La misma expresión está en la aplicación (RE_SENSIBLE en index.html); herramientas/test_privacidad.py comprueba que coincidan.
SENSIBLE = re.compile(
    r"estado\s+de\s+salud|condici[oó]n(es)?\s+(de\s+salud|m[eé]dicas?)|historia\s+cl[ií]nica|historial\s+m[eé]dico|diagn[oó]stico\s+(m[eé]dico|cl[ií]nico)|"
    r"discapacidad|alergias?\b|tipo\s+de\s+sangre|grupo\s+sangu[ií]neo|factor\s+rh|\brh\s*[+-]|\bgs\W{0,3}(y\s+)?rh\b|"
    r"huellas?(?!\s+(de\s+)?(carbono|h[ií]drica|ambiental|ecol[oó]gica))|biom[eé]tric|reconocimiento\s+facial|"
    r"origen\s+(racial|[eé]tnico)|\betnias?\b|\brazas?\b|grupo\s+[eé]tnico|pertenencia\s+[eé]tnica|autorreconocimiento|"
    r"orientaci[oó]n\s+(pol[ií]tica|sexual)|afiliaci[oó]n\s+(pol[ií]tica|sindical)|ideolog[ií]a|militancia|"
    r"religi[oó]n|religios[ao]s?|convicci[oó]n(es)?\s+(religiosas?|filos[oó]ficas?)|creencias?\s+(religiosas?|filos[oó]ficas?)|"
    r"sindica(l|to)|vida\s+sexual|identidad\s+de\s+g[eé]nero|"
    r"menor(es)?\s+de\s+edad|ni[nñ]os,?\s+ni[nñ]as\s+y\s+adolescentes|\bnna\b|hijos\s+menores",
    re.I)


def es_sensible(texto) -> bool:
    """True si la etiqueta o el nombre describe un dato sensible o de menores de edad."""
    return bool(SENSIBLE.search(str(texto or "")))


def es_campo_sensible(campo: dict | None) -> bool:
    """Campo del catálogo con nombre de dato sensible, salvo que un administrador haya revisado que no lo es (sensible = False)."""
    if not campo or campo.get("sensible") is False:
        return False
    return campo.get("sensible") is True or es_sensible(campo.get("nombre"))


# ---------------------------------------------------------------- token de Entra ID para /api/ia
_JWKS: dict = {}


def validar_token(autorizacion: str) -> dict:
    """Valida el token de acceso (Bearer) que el portal obtiene para el motor y devuelve sus datos.
    Variables de la aplicación: DF_IA_INQUILINO (Id. del directorio) y DF_IA_AUDIENCIA (Id. de aplicación del motor o api://…).
    Comprueba firma, emisor, audiencia, vigencia y el permiso (scope) user_impersonation."""
    inquilino, audiencia = os.environ.get("DF_IA_INQUILINO", "").strip(), os.environ.get("DF_IA_AUDIENCIA", "").strip()
    if not inquilino or not audiencia:
        raise NoAutorizado("La ruta de IA del portal no está configurada (DF_IA_INQUILINO y DF_IA_AUDIENCIA).")
    m = re.match(r"(?i)^bearer\s+(\S+)$", (autorizacion or "").strip())
    if not m:
        raise NoAutorizado("Falta el token de acceso.")
    import jwt  # PyJWT
    cliente = _JWKS.get(inquilino)
    if cliente is None:
        cliente = _JWKS[inquilino] = jwt.PyJWKClient(f"https://login.microsoftonline.com/{inquilino}/discovery/v2.0/keys", cache_keys=True, lifespan=3600)
    try:
        clave = cliente.get_signing_key_from_jwt(m.group(1)).key
        auds = {audiencia, audiencia.removeprefix("api://")}
        datos = jwt.decode(m.group(1), clave, algorithms=["RS256"], audience=list(auds), options={"require": ["exp", "iat", "aud", "iss"]}, leeway=60)
    except Exception:  # noqa: BLE001 - cualquier falla de validación es «no autorizado», sin detalle
        raise NoAutorizado("El token de acceso no es válido o venció.") from None
    if datos.get("iss") not in (f"https://login.microsoftonline.com/{inquilino}/v2.0", f"https://sts.windows.net/{inquilino}/"):
        raise NoAutorizado("El token no lo emitió el directorio de la empresa.")
    if "user_impersonation" not in str(datos.get("scp", "")).split():
        raise NoAutorizado("El token no trae el permiso user_impersonation del motor.")
    return datos


# Límite sencillo por persona e instancia: evita que una cuenta use la IA sin control (costos y abuso).
_USO: dict[str, list[float]] = {}


def dentro_del_limite(quien: str, por_minuto: int = 6, por_hora: int = 60) -> bool:
    t = time.time()
    marcas = [x for x in _USO.get(quien, []) if t - x < 3600]
    if len([x for x in marcas if t - x < 60]) >= por_minuto or len(marcas) >= por_hora:
        _USO[quien] = marcas
        return False
    _USO[quien] = marcas + [t]
    return True
