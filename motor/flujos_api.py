"""API para los flujos de Power Automate (versión 2.8): una ruta por flujo, /api/f/<nombre>.

Cada función recibe las listas de SharePoint TAL COMO LAS DEVUELVE el conector («Obtener elementos», «Obtener archivos»,
«Obtener propiedades del archivo», «Obtener contenido de archivo»), sin acciones «Seleccionar» ni transformaciones, y devuelve:

  respuesta   {ok, mensaje, datos}: lo que el flujo pasa tal cual a «Responder al agente».
  y, según el flujo, LISTAS con lo que hay que escribir, con los nombres de columna exactos de SharePoint:
  eventos (DF_Historial), auditoria (DF_Auditoria), campos_actualizar, formularios_actualizar, crear_*, eliminar_items, correos...

Una lista vacía significa «no hay nada que escribir». Así cada flujo solo lee, llama al motor y recorre esas listas:
no lleva condiciones de negocio ni expresiones complejas, y toda la lógica queda en este código, que se prueba sin Microsoft 365.
"""
import base64
import datetime as _dt
import json
import re

import motor as M
import seguridad as S

COL = _dt.timezone(_dt.timedelta(hours=-5))
META = {"accion", "action", "verb", "msteams", "pagina", "cliente", "id", "type"}   # claves que trae la tarjeta y no son campos


# ------------------------------------------------------------------ utilidades
def ahora() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _v(x):
    """Valor de una columna de opción o de búsqueda de SharePoint ({"Value": ...})."""
    return x.get("Value", x.get("value")) if isinstance(x, dict) else x


def _j(x, defecto):
    if isinstance(x, (dict, list)):
        return x
    try:
        return json.loads(x) if x not in (None, "") else defecto
    except (TypeError, ValueError):
        return defecto


def _lista(x) -> list:
    """Acepta la lista tal cual, el cuerpo completo de «Obtener elementos» ({"value": [...]}) o texto JSON."""
    x = _j(x, []) if isinstance(x, str) else x
    if isinstance(x, dict):
        x = x.get("value", [x])
    return [i for i in (x or []) if isinstance(i, dict)]


def _obj(x) -> dict:
    x = _j(x, {}) if isinstance(x, str) else (x or {})
    if isinstance(x, list):
        x = x[0] if x else {}
    if isinstance(x, dict) and isinstance(x.get("value"), list):
        x = x["value"][0] if x["value"] else {}
    return x if isinstance(x, dict) else {}


def _txt(x) -> str:
    return "" if x is None else str(x)


def _num(x, d=0) -> int:
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return d


def _si(x) -> bool:
    return x is True or _txt(x).strip().lower() in ("true", "1", "si", "sí", "yes")


def _b64(x) -> bytes:
    """contentBytes del adjunto de Copilot, o el cuerpo de «Obtener contenido de archivo» ({"$content": ...})."""
    if isinstance(x, dict):
        x = x.get("$content") or x.get("contentBytes") or ""
    return base64.b64decode(x) if x else b""


def _fecha_col(iso, con_hora=True) -> str:
    try:
        d = _dt.datetime.fromisoformat(_txt(iso).replace("Z", "+00:00"))
    except ValueError:
        return ""
    if d.tzinfo is None:
        d = d.replace(tzinfo=_dt.timezone.utc)
    return d.astimezone(COL).strftime("%d/%m/%Y %H:%M" if con_hora else "%d/%m/%Y")


def _fecha_d(v):
    """date de un texto AAAA-MM-DD… o dd/mm/aaaa; None si no es fecha."""
    t = M._fecha(_txt(v)[:10])
    try:
        return _dt.date(*t) if t else None
    except ValueError:
        return None


def _dia_col(iso) -> str:
    """AAAA-MM-DD en hora de Colombia."""
    t = _fecha_col(iso, False)
    return f"{t[6:]}-{t[3:5]}-{t[:2]}" if t else ""


def _horas(a, b):
    try:
        da = _dt.datetime.fromisoformat(_txt(a).replace("Z", "+00:00"))
        db = _dt.datetime.fromisoformat(_txt(b).replace("Z", "+00:00"))
        return round((db - da).total_seconds() / 3600, 1)
    except ValueError:
        return None


def _resp(ok: bool, mensaje: str, datos=None) -> dict:
    return {"ok": bool(ok), "mensaje": mensaje, "datos": datos if datos is not None else {}}


def _slug_unico(nombre: str, usados) -> str:
    base = M._slug(nombre) or "elemento"
    k, i = base, 2
    while k in usados:
        k, i = f"{base}_{i}", i + 1
    return k


# ------------------------------------------------------------------ listas de SharePoint → datos del motor
def _marca(i: dict, clave: str = "confirmar", columna: str = "Confirmar"):
    """Marca puesta a mano por el administrador (columna propia o clave de Extra); None = automático.
    confirmar: declaración que exige confirmación; sensible: False si un administrador revisó que el campo no es un dato sensible."""
    v = i.get(columna, (_j(i.get("Extra"), {}) or {}).get(clave))
    return None if v in (None, "") else _si(v)


def _reclamo(i: dict):
    """Leyenda «reclamo en trámite» (Ley 1581 de 2012, art. 15): {radicado, motivo, desde} en Extra mientras el reclamo no se resuelva."""
    r = (_j(i.get("Extra"), {}) or {}).get("reclamo")
    return r if isinstance(r, dict) and r else None


def campos_de(items) -> list[dict]:
    out = []
    for i in _lista(items):
        ops = _txt(i.get("Opciones"))
        out.append({"id": _txt(i.get("Clave")), "nombre": _txt(i.get("Title")), "bloque": _txt(i.get("BloqueClave")), "area": _txt(i.get("AreaClave")),
                    "tipo": _txt(_v(i.get("Tipo"))) or "texto", "opcional": _si(i.get("Opcional")), "ambito": _txt(_v(i.get("Ambito"))) or "maestro",
                    "opciones": [o.strip() for o in ops.split(",") if o.strip()], "valor": _txt(i.get("Valor")), "noaplica": _si(i.get("NoAplica")),
                    "vigencia": _num(i.get("VigenciaDias")), "actualizado": _txt(i.get("Actualizado")), "ultimo_aviso": _txt(i.get("UltimoAviso")),
                    "confirmar": _marca(i), "sensible": _marca(i, "sensible", "Sensible"), "reclamo": _reclamo(i), "sp": i.get("ID", i.get("Id"))})
    return [c for c in out if c["id"]]


def valores_de(campos: list[dict]) -> dict:
    return {c["id"]: (M.NA if c["noaplica"] else c["valor"]) for c in campos}


def bloques_de(items) -> list[dict]:
    return [{"id": _txt(i.get("Clave")), "nombre": _txt(i.get("Title")), "area": _txt(i.get("AreaClave")), "orden": _num(i.get("Orden")), "sp": i.get("ID")}
            for i in _lista(items) if i.get("Clave")]


def areas_de(items) -> list[dict]:
    return [{"id": _txt(i.get("Clave")), "nombre": _txt(i.get("Title")), "responsable": _txt(i.get("Responsable")), "correo": _txt(i.get("Correo")).strip(),
             "sp": i.get("ID")} for i in _lista(items) if i.get("Clave")]


def plantillas_de(items, campos: list[dict] | None = None) -> list[dict]:
    """Formatos de DF_Plantillas. Con el catálogo (campos), las casillas que piden un dato sensible se tratan como «omitir»:
    no se exigen ni se diligencian aunque el formato se haya leído antes de la versión 2.9 (ver omitir_sensibles)."""
    pls = [{"id": _txt(i.get("Clave")), "nombre": _txt(i.get("Title")), "tipo": _txt(i.get("Tipo")) or "xlsx", "hoja": _txt(i.get("Hoja")) or None,
            "cliente": _txt(i.get("ClienteClave")), "firma": _j(i.get("FirmaJson"), []), "campos": _j(i.get("CamposJson"), []),
            "revisada": _si(i.get("Revisada")), "sp": i.get("ID")} for i in _lista(items) if i.get("Clave")]
    if campos is not None:
        for p in pls:
            p["campos"] = omitir_sensibles(p["campos"], campos)
    return pls


def omitir_sensibles(mapeo: list[dict], campos: list[dict]) -> list[dict]:
    """Casillas del formato que usan un campo sensible del catálogo (seguridad.es_campo_sensible) → tipo omitir con la marca s.
    Misma regla que mapeoDe en index.html."""
    por_id = {c["id"]: c for c in campos}
    return [{**e, "t": "omitir", "s": 1} if any(S.es_campo_sensible(por_id.get(k)) for k in M.claves(e)) else e for e in mapeo or []]


def clientes_de(items) -> list[dict]:
    return [{"id": _txt(i.get("Clave")), "nombre": _txt(i.get("Title")), "nit": _txt(i.get("NIT")), "valores": _j(i.get("ValoresJson"), {}) or {},
             "sp": i.get("ID")} for i in _lista(items) if i.get("Clave")]


def usuarios_de(items) -> list[dict]:
    return [{"nombre": _txt(i.get("Title")), "correo": _txt(i.get("Correo")).strip().lower(), "rol": _txt(_v(i.get("Rol"))), "area": _txt(i.get("AreaClave")),
             "activo": _si(i.get("Activo")), "sp": i.get("ID")} for i in _lista(items)]


def usuario_de(x) -> dict:
    u = _obj(x)
    return {"nombre": _txt(u.get("Title")) or _txt(u.get("nombre")), "correo": (_txt(u.get("Correo")) or _txt(u.get("correo"))).strip().lower(),
            "rol": _txt(_v(u.get("Rol"))) or _txt(u.get("rol")), "area": _txt(u.get("AreaClave")) or _txt(u.get("area"))}


def formulario_de(i: dict) -> dict:
    nombre = _txt(i.get("{FilenameWithExtension}") or i.get("FileLeafRef") or i.get("Name") or i.get("{Name}") or i.get("Title"))
    return {"id": _num(i.get("ID", i.get("Id", i.get("ItemId")))), "nombre": nombre, "carpeta": _txt(i.get("{Path}") or i.get("FileDirRef")),
            "estado": _txt(_v(i.get("Estado"))) or "Incompleto", "cliente": _txt(i.get("Cliente")), "cliente_clave": _txt(i.get("ClienteClave")),
            "plantilla": _txt(i.get("PlantillaClave")), "faltantes": _num(i.get("Faltantes")),
            "faltantes_detalle": [k for k in _txt(i.get("FaltantesDetalle")).split(", ") if k],
            "total_inicial": i.get("TotalInicial"), "completos_inicial": i.get("CompletosInicial"),
            "valores": _j(i.get("ValoresJson"), {}) or {}, "validaciones": _j(i.get("ValidacionesJson"), {}) or {},
            "creado": _txt(i.get("Created")), "completo_en": _txt(i.get("CompletoEn")), "diligenciado_en": _txt(i.get("DiligenciadoEn")),
            "cargado_por": _txt(i.get("CargadoPor")), "doc_id": _txt(i.get("DocId")), "es_carpeta": _si(i.get("{IsFolder}"))}


def _es_copia(f: dict) -> bool:
    return "diligenciados" in [p.lower() for p in f["carpeta"].strip("/").split("/")]


def formularios_de(items, con_copias=False) -> list[dict]:
    fs = [formulario_de(i) for i in _lista(items)]
    return [f for f in fs if f["nombre"] and not f["es_carpeta"] and (con_copias or not _es_copia(f))]


def historial_de(items) -> list[dict]:
    return [{"formulario": _num(i.get("FormularioId")), "fecha": _txt(i.get("Fecha")), "usuario": _txt(i.get("Usuario")), "correo": _txt(i.get("Correo")),
             "evento": _txt(_v(i.get("Evento"))), "titulo": _txt(i.get("Title")), "area": _txt(i.get("Area")), "campos": _num(i.get("Campos")),
             "detalle": _txt(i.get("Detalle")), "sp": i.get("ID")} for i in _lista(items)]


# ------------------------------------------------------------------ piezas comunes
def _area_campo(c: dict, bloques: dict) -> str:
    return c.get("area") or (bloques.get(c.get("bloque")) or {}).get("area", "")


def _formato(c: dict, pl: dict | None) -> str:
    t = M.tipo_de(c)
    if c.get("opciones"):
        return "una de: " + ", ".join(c["opciones"])
    return {"telefono": "solo números", "email": "correo válido", "fecha": M.patron_de(pl, c["id"])}.get(t, "alfanumérico")


def _evento(f: dict, evento: str, titulo: str, u: dict, area: dict | None = None, campos: int = 0, detalle: str = "") -> dict:
    area = area or {}
    return {"Title": titulo, "FormularioId": f.get("id"), "Formulario": f.get("nombre", ""), "Cliente": f.get("cliente", ""), "Fecha": ahora(),
            "Usuario": u.get("nombre", ""), "Correo": u.get("correo", ""), "Evento": evento, "AreaClave": area.get("id", ""), "Area": area.get("nombre", ""),
            "Campos": campos, "Detalle": detalle[:2000]}


def _aud(accion: str, tipo: str, elemento: str, detalle: str, ref, u: dict) -> dict:
    return {"Title": _txt(elemento)[:255], "Fecha": ahora(), "Usuario": u.get("nombre", ""), "Correo": u.get("correo", ""), "Accion": accion, "Tipo": tipo,
            "Detalle": _txt(detalle)[:2000], "Referencia": _txt(ref)}


def _plantilla_de(f: dict, pls: list[dict]):
    return next((p for p in pls if p["id"] == f["plantilla"]), None)


def _usadas(pl: dict) -> list[str]:
    out = []
    for e in pl.get("campos") or []:
        for k in M.claves(e):
            if k not in out:
                out.append(k)
    return out


def _declaraciones(pl: dict, campos: list[dict], valores: dict) -> list[dict]:
    """Datos del formato que son declaraciones o autorizaciones en nombre de la empresa (ver seguridad.es_declaracion)."""
    por_id = {c["id"]: c for c in campos}
    out = []
    for k in _usadas(pl):
        c = por_id.get(k)
        if c and S.es_declaracion(c):
            v = valores.get(k, "")
            out.append({"clave": k, "campo": c["nombre"], "valor": "No aplica" if v == M.NA else _txt(v)})
    return out


def _reclamos(pl: dict, campos: list[dict], valores: dict) -> list[dict]:
    """Datos del formato con la leyenda «reclamo en trámite»: el titular reclamó y el reclamo aún no se resuelve (Ley 1581 de 2012, art. 15).
    Se muestran en la misma tarjeta de confirmación que las declaraciones: una persona decide si se pueden enviar."""
    por_id = {c["id"]: c for c in campos}
    out = []
    for k in _usadas(pl):
        c = por_id.get(k)
        if c and c.get("reclamo"):
            v = valores.get(k, "")
            out.append({"clave": k, "campo": c["nombre"], "valor": "No aplica" if v == M.NA else _txt(v), "radicado": _txt(c["reclamo"].get("radicado"))})
    return out


def _procedencia(pl: dict, campos: list[dict], f: dict) -> dict:
    """De dónde sale cada dato del formulario. Ninguno lo genera la IA: la IA solo ubicó las casillas del formato."""
    por_id, cuenta = {c["id"]: c for c in campos}, {"catalogo": 0, "formulario": 0, "automatico": 0, "noAplica": 0}
    for k in _usadas(pl):
        c = por_id.get(k) or {}
        if c.get("ambito") == "auto":
            cuenta["automatico"] += 1
        elif k in f["valores"] and f["valores"][k] not in ("", None):
            cuenta["noAplica" if f["valores"][k] == M.NA else "formulario"] += 1
        elif c.get("noaplica"):
            cuenta["noAplica"] += 1
        elif c:
            cuenta["catalogo"] += 1
    return cuenta


def _tarjeta_declaraciones(decl: list[dict], formulario: str, recl: list[dict] | None = None) -> dict:
    """Tarjeta adaptable del tema «Diligenciar formulario»: la persona confirma con un botón, no la IA.
    recl: datos con «reclamo en trámite» del titular, que la persona revisa antes de enviarlos (2.9)."""
    recl = recl or []
    filas = [{"type": "FactSet", "facts": [{"title": d["campo"], "value": d["valor"] or "(vacío)"} for d in decl]}] if decl else []
    if recl:
        filas += [{"type": "TextBlock", "wrap": True, "weight": "Bolder", "color": "Warning", "text": "Datos con un reclamo en trámite del titular"},
                  {"type": "TextBlock", "wrap": True, "isSubtle": True, "text": "La persona a la que pertenecen reclamó (corrección, actualización o supresión) y el reclamo aún no se resuelve. Verifica con el área de protección de datos que se puedan enviar."},
                  {"type": "FactSet", "facts": [{"title": r["campo"], "value": f"{r['valor'] or '(vacío)'} · radicado {r['radicado'] or 'sin número'}"} for r in recl]}]
    intro = (f"El formulario «{formulario}» presenta estas declaraciones en nombre de la empresa. Revisa cada respuesta antes de generar la versión final."
             if decl else f"Antes de generar la versión final de «{formulario}», revisa estos datos.")
    return {"type": "AdaptiveCard", "$schema": "http://adaptivecards.io/schemas/adaptive-card.json", "version": "1.5",
            "body": [{"type": "TextBlock", "text": "Confirmación de declaraciones" if decl else "Datos con reclamo en trámite", "weight": "Bolder", "size": "Medium", "wrap": True},
                     {"type": "TextBlock", "wrap": True, "text": intro},
                     *filas,
                     {"type": "Input.Toggle", "id": "confirmo", "title": ("Confirmo que revisé estas declaraciones, que la información es verdadera y que estoy autorizado(a) para presentarla en nombre de la empresa."
                                                                        if decl else "Confirmo que revisé estos datos y que se pueden enviar mientras se resuelve el reclamo.")
                      + (" También revisé los datos con reclamo en trámite." if decl and recl else ""),
                      "valueOn": "true", "valueOff": "false", "wrap": True, "isRequired": True, "errorMessage": "Debes confirmar para continuar."}],
            "actions": [{"type": "Action.Submit", "title": "Confirmar y diligenciar", "data": {"accion": "confirmar_declaraciones"}},
                        {"type": "Action.Submit", "title": "Cancelar", "data": {"accion": "cancelar"}, "associatedInputs": "none"}]}


def _es_admin(u: dict) -> bool:
    return u.get("rol") == "admin"


def _solo_admin(u):
    return {"respuesta": _resp(False, "Solo un administrador de la herramienta puede hacer esto.")}


# ------------------------------------------------------------------ F00 · Identificar usuario
def identificar(b: dict) -> dict:
    us = [x for x in usuarios_de(b.get("usuarios")) if x["activo"]]
    if not us:
        return {"respuesta": _resp(False, "Tu correo no está registrado en la herramienta. Pide al administrador que te agregue.", {"autorizado": False})}
    u, areas = us[0], {a["id"]: a for a in areas_de(b.get("areas"))}
    a = areas.get(u["area"], {})
    rol = "Administrador" if _es_admin(u) else "Responsable de área"
    return {"respuesta": _resp(True, f"Hola, {u['nombre']}. Rol: {rol}" + (f" · Área: {a['nombre']}" if a else "") + ".",
                               {"autorizado": True, "nombre": u["nombre"], "correo": u["correo"], "rol": u["rol"], "areaClave": u["area"], "areaNombre": a.get("nombre", "")})}


# ------------------------------------------------------------------ F01 · Cargar formulario
def cargar(b: dict) -> dict:
    nombre, data, idf = _txt(b.get("nombre")), _b64(b.get("archivo_b64") or b.get("archivo")), _num(b.get("id_archivo"))
    sin = {"reconocido": False, "leer_con_ia": False, "tipo": "", "plantilla_id": "", "prompt": ""}
    if not (nombre.lower().endswith((".xlsx", ".pdf")) or data[:4] in (b"%PDF", b"PK\x03\x04")):
        return {**sin, "respuesta": _resp(False, "Solo se admiten formularios en Excel (.xlsx) o PDF con texto.")}
    tipo = M.detectar_tipo(nombre, data)
    pls, campos, bloques = plantillas_de(b.get("plantillas")), campos_de(b.get("campos")), bloques_de(b.get("bloques"))
    pl = M.reconocer(pls, tipo, data)
    if pl:
        return {**sin, "reconocido": True, "tipo": tipo, "plantilla_id": pl["id"],
                "respuesta": _resp(True, f"Formato reconocido: {pl['nombre']}. Ahora ejecuta «Revisar formulario» con idArchivo {idf}.",
                                   {"idArchivo": idf, "reconocido": True, "formato": pl["nombre"]})}
    return {**sin, "leer_con_ia": True, "tipo": tipo, "prompt": M.prompt_lectura(tipo, data, nombre, bloques, campos),
            "respuesta": _resp(True, f"Formato nuevo: lo estoy leyendo con IA, tarda uno o dos minutos. Después ejecuta «Revisar formulario» con idArchivo {idf}.",
                               {"idArchivo": idf, "reconocido": False})}


def interpretar(b: dict) -> dict:
    """F01, formato nuevo: convierte la lectura de la IA en lo que se crea en SharePoint (cliente, bloque «otros», campos y formato)."""
    campos, bloques, clientes, u = campos_de(b.get("campos")), bloques_de(b.get("bloques")), clientes_de(b.get("clientes")), usuario_de(b.get("usuario"))
    tipo, nombre, idf = _txt(b.get("tipo")) or "xlsx", _txt(b.get("nombre")), _num(b.get("id_archivo"))
    r = M.interpretar_lectura(_txt(b.get("respuesta")), tipo, campos, bloques)
    vacio = {"crear_cliente": [], "crear_bloque": [], "crear_campos": [], "crear_plantilla": [], "eventos": []}
    if not r["campos"]:
        return {**vacio, "respuesta": _resp(False, "La lectura con IA no devolvió casillas reconocibles. Revisa que el PDF tenga texto (no escaneado) o carga el formato otra vez.")}
    cli, crear_cliente, clave_cli = r.get("cliente") or {}, [], ""
    nit = re.sub(r"\D", "", _txt(cli.get("nit")))
    existente = next((c for c in clientes if (nit and re.sub(r"\D", "", c["nit"]) == nit) or (cli.get("nombre") and M.norm(c["nombre"]) == M.norm(cli["nombre"]))), None)
    if existente:
        clave_cli, nom_cli = existente["id"], existente["nombre"]
    elif cli.get("nombre"):
        clave_cli, nom_cli = _slug_unico(cli["nombre"], {c["id"] for c in clientes}), cli["nombre"]
        crear_cliente = [{"Title": nom_cli, "Clave": clave_cli, "NIT": _txt(cli.get("nit")), "ValoresJson": "{}"}]
    else:
        nom_cli = ""
    crear_bloque = []
    if any(n["bloque"] == "otros" for n in r["nuevos"]) and "otros" not in {x["id"] for x in bloques}:
        crear_bloque = [{"Title": "Otros datos", "Clave": "otros", "AreaClave": "", "Orden": 99}]
    crear_campos = [{"Title": n["nombre"], "Clave": n["id"], "BloqueClave": n["bloque"], "Ambito": "maestro", "Tipo": "texto", "VigenciaDias": 0}
                    for n in r["nuevos"]]
    nombre_pl = r["nombre"] or nombre.rsplit(".", 1)[0]
    clave_pl = _slug_unico(nombre_pl, set())[:60] + "_" + ahora()[:19].replace("-", "").replace(":", "").replace("T", "")
    crear_pl = [{"Title": nombre_pl[:255], "Clave": clave_pl, "Tipo": tipo, "Hoja": "", "ClienteClave": clave_cli,
                 "FirmaJson": json.dumps(r["firma"], ensure_ascii=False), "CamposJson": json.dumps(r["campos"], ensure_ascii=False), "Revisada": False,
                 # La lectura original de la IA se conserva para medir, al revisarla, cuánto quedó igual (exactitud de la lectura).
                 "Extra": json.dumps({"leidaIA": ahora(), "lecturaIA": r["campos"]}, ensure_ascii=False)}]
    f = {"id": idf, "nombre": nombre, "cliente": nom_cli}
    sens = sum(1 for e in r["campos"] if e.get("s"))
    det = (f"Formato nuevo leído con IA: {len(r['campos'])} casillas y {len(crear_campos)} campo(s) nuevo(s). Un administrador debe revisar la lectura."
           + (f" {sens} casilla(s) piden datos sensibles: no se diligencian." if sens else ""))
    return {"crear_cliente": crear_cliente, "crear_bloque": crear_bloque, "crear_campos": crear_campos, "crear_plantilla": crear_pl,
            "eventos": [_evento(f, "lectura", "Leyó un formato nuevo", u, detalle=det)],
            "respuesta": _resp(True, det + (f" Cliente: {nom_cli}." if nom_cli else " No identifiqué el cliente: hay que asignarlo."),
                               {"formato": nombre_pl, "cliente": nom_cli, "camposNuevos": [c["Title"] for c in crear_campos]})}


# ------------------------------------------------------------------ F01b · Revisar formulario
def revisar(b: dict) -> dict:
    u, f = usuario_de(b.get("usuario")), formulario_de(_obj(b.get("formulario")))
    data = _b64(b.get("archivo_b64") or b.get("archivo"))
    campos, bloques = campos_de(b.get("campos")), bloques_de(b.get("bloques"))
    pls = plantillas_de(b.get("plantillas"), campos)
    areas, clientes = {a["id"]: a for a in areas_de(b.get("areas"))}, clientes_de(b.get("clientes"))
    vacio = {"requiere_cliente": False, "actualizar": [], "eventos": []}
    pl = _plantilla_de(f, pls) or (M.reconocer(pls, M.detectar_tipo(f["nombre"], data), data) if data else None)
    if not pl:
        return {**vacio, "reconocido": False, "respuesta": _resp(False, "Aún no reconozco el formato de este formulario. Si es nuevo, la lectura con IA puede tardar uno o dos minutos más: vuelve a intentarlo en un momento.", {"idArchivo": f["id"]})}
    clave_cli = f["cliente_clave"] or pl.get("cliente") or ""
    cli = next((c for c in clientes if c["id"] == clave_cli), None)
    if not cli:
        act = {"ID": f["id"], "PlantillaClave": pl["id"], "ClienteClave": "", "Cliente": "", "ValoresJson": json.dumps(f["valores"], ensure_ascii=False),
               "TotalInicial": f["total_inicial"], "CompletosInicial": f["completos_inicial"], "Faltantes": f["faltantes"],
               "FaltantesDetalle": ", ".join(f["faltantes_detalle"]), "Estado": "Incompleto", "CompletoEn": f["completo_en"] or None,
               "CargadoPor": f["cargado_por"] or u["nombre"]}
        nombres = sorted(c["nombre"] for c in clientes)
        return {**vacio, "reconocido": True, "requiere_cliente": True, "actualizar": [act],
                "respuesta": _resp(False, "Este formulario no tiene cliente. Pregunta de qué cliente es y ejecuta «Cambiar cliente»; luego vuelve a revisarlo.",
                                   {"idArchivo": f["id"], "requiereCliente": True, "formato": pl["nombre"], "clientes": nombres[:50]})}
    bl = {x["id"]: x for x in bloques}
    por_id = {c["id"]: c for c in campos}
    previos = M.previos_de_cliente(pl, cli["valores"])
    vf = {**previos, **f["valores"]}
    ev = M.evaluar(pl["campos"], {**M.con_automaticos(valores_de(campos), campos), **vf}, {c["id"] for c in campos if c["opcional"]})
    primera = f["total_inicial"] in (None, "")
    diligenciado = f["estado"] == "Diligenciado"
    estado = "Diligenciado" if diligenciado else ("Completo" if ev["puede_diligenciar"] else "Incompleto")
    nuevo_completo = ev["puede_diligenciar"] and not f["completo_en"] and not diligenciado
    f["cliente"] = cli["nombre"]
    act = {"ID": f["id"], "PlantillaClave": pl["id"], "ClienteClave": cli["id"], "Cliente": cli["nombre"], "ValoresJson": json.dumps(vf, ensure_ascii=False),
           "TotalInicial": ev["total"] if primera else _num(f["total_inicial"]), "CompletosInicial": ev["completos"] if primera else _num(f["completos_inicial"]),
           "Faltantes": len(ev["faltantes"]), "FaltantesDetalle": ", ".join(ev["faltantes"]), "Estado": estado,
           "CompletoEn": ahora() if nuevo_completo else (f["completo_en"] or None), "CargadoPor": f["cargado_por"] or u["nombre"]}
    eventos = []
    if primera:
        eventos.append(_evento(f, "carga", "Cargó el formulario", u, detalle=f"{ev['completos']} de {ev['total']} campos con información; {len(previos)} traídos del cliente"))
    if nuevo_completo:
        eventos.append(_evento(f, "completo", "Formulario completo", u))
    tabla, por_area = [], {}
    for k in ev["faltantes"]:
        c = por_id.get(k, {"id": k, "nombre": k, "bloque": ""})
        a = areas.get(_area_campo(c, bl), {})
        tabla.append({"clave": k, "campo": c["nombre"], "bloque": (bl.get(c.get("bloque")) or {}).get("nombre", ""), "area": a.get("nombre", "Sin área"),
                      "responsable": a.get("responsable", ""), "formato": _formato(c, pl)})
        por_area[a.get("nombre", "Sin área")] = por_area.get(a.get("nombre", "Sin área"), 0) + 1
    inex = M.inexistentes(pl["campos"], campos)
    if ev["puede_diligenciar"]:
        msg = f"{cli['nombre']} · {pl['nombre']}: tiene los {ev['total']} campos con información. Está completo: se puede validar y diligenciar."
    else:
        msg = (f"{cli['nombre']} · {pl['nombre']}: {ev['completos']} de {ev['total']} campos con información ({len(previos)} traídos del cliente). "
               f"Faltan {len(ev['faltantes'])}: " + ", ".join(f"{n} de {a}" for a, n in por_area.items()) + ".")
    if inex:
        msg += f" Ojo: el formato pide {len(inex)} dato(s) cuyo campo fue eliminado del catálogo; debe restaurarlos el administrador."
    if not pl.get("revisada"):
        msg += " La lectura de este formato la hizo la IA y aún no la revisa un administrador: hasta entonces solo se pueden generar borradores."
    decl = _declaraciones(pl, campos, {**valores_de(campos), **vf})
    if decl:
        msg += f" Incluye {len(decl)} declaración(es) en nombre de la empresa que una persona debe confirmar al diligenciar."
    sens = [e.get("e", "") for e in pl["campos"] if e.get("s")]
    if sens:
        msg += (f" El formato pide {len(sens)} dato(s) sensible(s) ({', '.join(sens[:5])}{'…' if len(sens) > 5 else ''}): la herramienta no los diligencia; "
                "los responde el titular directamente, si decide hacerlo (Ley 1581 de 2012, art. 6).")
    recl = _reclamos(pl, campos, {**valores_de(campos), **vf})
    if recl:
        msg += f" {len(recl)} dato(s) tienen un reclamo en trámite del titular: se revisan antes de la versión final."
    return {"reconocido": True, "requiere_cliente": False, "actualizar": [act], "eventos": eventos,
            "respuesta": _resp(True, msg, {"idArchivo": f["id"], "cliente": cli["nombre"], "formato": pl["nombre"], "total": ev["total"], "completos": ev["completos"],
                                          "traidosDelCliente": len(previos), "estado": estado, "puedeDiligenciar": ev["puede_diligenciar"], "faltantes": tabla,
                                          "inexistentes": inex, "lecturaRevisada": pl.get("revisada", False), "declaraciones": [d["campo"] for d in decl],
                                          "datosSensiblesOmitidos": sens, "reclamosEnTramite": [r["campo"] for r in recl]})}


# ------------------------------------------------------------------ F02 · Guardar campos (uno o varios)
def guardar(b: dict) -> dict:
    u, f = usuario_de(b.get("usuario")), formulario_de(_obj(b.get("formulario")))
    campos, bloques = campos_de(b.get("campos")), {x["id"]: x for x in bloques_de(b.get("bloques"))}
    pls = plantillas_de(b.get("plantillas"), campos)
    areas, clientes = {a["id"]: a for a in areas_de(b.get("areas"))}, clientes_de(b.get("clientes"))
    abiertos = [x for x in formularios_de(b.get("abiertos")) if x["id"] != f["id"]]
    entrada = _j(b.get("respuestas"), {})
    nada = {"valido": False, "campos_actualizar": [], "formularios_actualizar": [], "cliente_actualizar": [], "eventos": [], "auditoria": []}
    if not isinstance(entrada, dict):
        return {**nada, "respuesta": _resp(False, "Los datos llegaron en un formato que no entiendo: deben ser pares campo → valor.")}
    entrada = {k: v for k, v in entrada.items() if k not in META and not str(k).startswith(("__", "@"))}
    pl, por_id = _plantilla_de(f, pls), {c["id"]: c for c in campos}
    errores, pedidos = [], []
    for k in entrada:
        c = por_id.get(k)
        if not c:
            errores.append({"clave": k, "mensaje": f"El campo «{k}» ya no existe en el catálogo. Pide al administrador que lo restaure."})
        elif c["ambito"] != "auto":
            ar = _area_campo(c, bloques)
            if not _es_admin(u) and ar != u["area"]:
                errores.append({"clave": k, "mensaje": f"«{c['nombre']}» pertenece a {areas.get(ar, {}).get('nombre', 'otra área')}; no puedes cambiarlo."})
            else:
                pedidos.append(c)
    lote = M.validar_lote(pedidos, {c["id"]: entrada[c["id"]] for c in pedidos}, pl)
    errores += lote["errores"]
    if errores:
        return {**nada, "respuesta": _resp(False, "No guardé ningún dato. Corrige esto y vuelve a enviar: " + " ".join(e["mensaje"] for e in errores), {"errores": errores})}
    nuevos = lote["valores"]
    if not nuevos:
        return {**nada, "respuesta": _resp(False, "No llegó ningún dato para guardar.")}
    hoy, vf = ahora(), dict(f["valores"])
    cli = next((c for c in clientes if c["id"] == f["cliente_clave"]), None)
    vc = dict(cli["valores"]) if cli else None
    campos_act, aud = [], []
    for k, v in nuevos.items():
        c = por_id[k]
        if c["ambito"] == "formulario":
            antes = vf.get(k, "")
            vf[k] = v
            if vc is not None:
                vc[k] = v
        else:
            antes = M.NA if c["noaplica"] else c["valor"]
            c["valor"], c["noaplica"] = (c["valor"], True) if v == M.NA else (v, False)
            campos_act.append({"ID": c["sp"], "Title": c["nombre"], "Valor": c["valor"], "NoAplica": c["noaplica"], "Actualizado": hoy, "ActualizadoPor": u["nombre"]})
        if dv := M.detalle_valor(antes, v):   # qué pasó con el valor, sin copiarlo en la auditoría (2.9)
            aud.append(_aud("editar", "Campo", c["nombre"], dv, k, u))
    valores = M.con_automaticos(valores_de(campos), campos)
    opc = {c["id"] for c in campos if c["opcional"]}
    pl_id = {p["id"]: p for p in pls}
    area_ev = areas.get(_area_campo(por_id[next(iter(nuevos))], bloques)) or areas.get(u["area"]) or {}
    forms_act, eventos, falta_actual = [], [], None
    for x in [f] + abiertos:
        p = pl_id.get(x["plantilla"])
        if not p:
            continue
        actual = x["id"] == f["id"]
        tocadas = set(nuevos) & set(_usadas(p))
        if not actual and not tocadas:
            continue
        vx = vf if actual else x["valores"]
        ev = M.evaluar(p["campos"], {**valores, **vx}, opc)
        dil = x["estado"] == "Diligenciado"
        nuevo_completo = ev["puede_diligenciar"] and not x["completo_en"] and not dil
        forms_act.append({"ID": x["id"], "ValoresJson": json.dumps(vx, ensure_ascii=False), "Faltantes": len(ev["faltantes"]), "FaltantesDetalle": ", ".join(ev["faltantes"]),
                          "Estado": "Diligenciado" if dil else ("Completo" if ev["puede_diligenciar"] else "Incompleto"),
                          "CompletoEn": hoy if nuevo_completo else (x["completo_en"] or None)})
        llenadas = tocadas & set(x["faltantes_detalle"])
        if actual or llenadas:
            nombres = [por_id[k]["nombre"] for k in nuevos if k in tocadas or actual]
            eventos.append(_evento(x, "campos", "Diligenció campos" if (llenadas or (actual and set(nuevos) & set(x["faltantes_detalle"]))) else "Actualizó campos",
                                   u, area_ev, len(nombres), ", ".join(nombres)))
        if nuevo_completo:
            eventos.append(_evento(x, "completo", "Formulario completo", u))
        if actual:
            falta_actual = ev
    cli_act = [{"ID": cli["sp"], "Title": cli["nombre"], "ValoresJson": json.dumps(vc, ensure_ascii=False)}] if cli and vc != cli["valores"] else []
    n = len(nuevos)
    msg = f"Guardé {n} dato(s): " + ", ".join(por_id[k]["nombre"] for k in nuevos) + "."
    if falta_actual is not None:
        msg += " El formulario está completo: ya se puede diligenciar." if falta_actual["puede_diligenciar"] else f" Al formulario le faltan {len(falta_actual['faltantes'])} campo(s)."
    otros = len([x for x in forms_act if x["ID"] != f["id"]])
    if otros:
        msg += f" También se actualizaron {otros} formulario(s) en proceso que usan esos datos."
    return {"valido": True, "campos_actualizar": campos_act, "formularios_actualizar": forms_act, "cliente_actualizar": cli_act, "eventos": eventos, "auditoria": aud,
            "respuesta": _resp(True, msg, {"guardados": [por_id[k]["nombre"] for k in nuevos],
                                          "faltan": len(falta_actual["faltantes"]) if falta_actual else None,
                                          "puedeDiligenciar": bool(falta_actual and falta_actual["puede_diligenciar"])})}


# ------------------------------------------------------------------ F02b · Tarjeta de campos pendientes
def tarjeta(b: dict) -> dict:
    u, f = usuario_de(b.get("usuario")), formulario_de(_obj(b.get("formulario")))
    campos, bloques = campos_de(b.get("campos")), {x["id"]: x for x in bloques_de(b.get("bloques"))}
    pls = plantillas_de(b.get("plantillas"), campos)
    areas = {a["id"]: a for a in areas_de(b.get("areas"))}
    pl = _plantilla_de(f, pls)
    if not pl:
        return {"respuesta": _resp(False, "Este formulario todavía no tiene formato asignado: primero ejecuta «Revisar formulario».")}
    solo = _si(b.get("solo_faltantes", True))
    por_id, falt = {c["id"]: c for c in campos}, set(f["faltantes_detalle"])
    sel = [por_id[k] for k in _usadas(pl) if k in por_id and por_id[k]["ambito"] != "auto" and (not solo or k in falt)
           and (_es_admin(u) or _area_campo(por_id[k], bloques) == u["area"])]
    if not sel:
        return {"respuesta": _resp(False, "No tienes campos pendientes en este formulario." if solo else "Este formulario no usa campos de tu área.")}
    area = "todas las áreas" if _es_admin(u) else areas.get(u["area"], {}).get("nombre", "tu área")
    card = M.tarjeta_campos(sel, pl, {**valores_de(campos), **f["valores"]}, f"{f['nombre']} · {area}")
    return {"respuesta": _resp(True, f"Tarjeta con {len(sel)} campo(s) de {area}.", card)}


# ------------------------------------------------------------------ F03a · Consultar datos del formulario / F03b · Validar
def datos(b: dict) -> dict:
    u, f = usuario_de(b.get("usuario")), formulario_de(_obj(b.get("formulario")))
    campos, bloques = campos_de(b.get("campos")), {x["id"]: x for x in bloques_de(b.get("bloques"))}
    pls = plantillas_de(b.get("plantillas"), campos)
    pl = _plantilla_de(f, pls)
    if not pl:
        return {"respuesta": _resp(False, "Este formulario todavía no tiene formato asignado: primero ejecuta «Revisar formulario».")}
    por_id, filas = {c["id"]: c for c in campos}, []
    hoy = _dt.date.today()
    for k in _usadas(pl):
        c = por_id.get(k)
        if not c or c["ambito"] == "auto" or (not _es_admin(u) and _area_campo(c, bloques) != u["area"]):
            continue
        v = f["valores"].get(k, c["valor"]) if c["ambito"] == "formulario" else (M.NA if c["noaplica"] else c["valor"])
        if M.tipo_de(c) == "fecha" and v and v != M.NA:
            d = M._fecha(v)
            v = M.formato_fecha(d) if d else v
        vence = ""
        if c["vigencia"] and c["actualizado"]:
            d = _fecha_d(c["actualizado"])
            if d:
                fv = d + _dt.timedelta(days=c["vigencia"])
                vence = fv.strftime("%d/%m/%Y") + (" (vencido)" if fv < hoy else "")
        filas.append({"campo": c["nombre"], "bloque": (bloques.get(c["bloque"]) or {}).get("nombre", ""), "valor": "No aplica" if v == M.NA else (v or "Sin información"),
                      "formato": _formato(c, pl), "actualizado": _fecha_col(c["actualizado"], False), "vence": vence})
    return {"respuesta": _resp(True, f"{len(filas)} dato(s) de {'todas las áreas' if _es_admin(u) else 'tu área'} en este formulario.", {"filas": filas})}


def validacion(b: dict) -> dict:
    u, f = usuario_de(b.get("usuario")), formulario_de(_obj(b.get("formulario")))
    campos, bloques = campos_de(b.get("campos")), {x["id"]: x for x in bloques_de(b.get("bloques"))}
    pls = plantillas_de(b.get("plantillas"), campos)
    areas = {a["id"]: a for a in areas_de(b.get("areas"))}
    pl = _plantilla_de(f, pls)
    if not pl:
        return {"actualizar": [], "eventos": [], "respuesta": _resp(False, "Primero ejecuta «Revisar formulario».")}
    por_id = {c["id"]: c for c in campos}
    involucradas = sorted({_area_campo(por_id[k], bloques) for k in _usadas(pl) if k in por_id and por_id[k]["ambito"] != "auto"} - {""})
    validar = involucradas if _es_admin(u) else [u["area"]]
    val = dict(f["validaciones"])
    for a in validar:
        val[a] = {"u": u["nombre"], "t": ahora()}
    pend = [areas.get(a, {}).get("nombre", a) for a in involucradas if a not in val]
    eventos = [_evento(f, "valida", "Validó datos", u, areas.get(a, {"id": a, "nombre": a}), detalle="Datos revisados") for a in validar]
    hechas = ", ".join(areas.get(a, {}).get("nombre", a) for a in validar)
    return {"actualizar": [{"ID": f["id"], "ValidacionesJson": json.dumps(val, ensure_ascii=False)}], "eventos": eventos,
            "respuesta": _resp(True, f"Validado: {hechas}." + (f" Faltan por validar: {', '.join(pend)}." if pend else " Todas las áreas validaron."), {"pendientes": pend})}


# ------------------------------------------------------------------ F04 · Notificar faltantes
def notificar(b: dict) -> dict:
    u, f = usuario_de(b.get("usuario")), formulario_de(_obj(b.get("formulario")))
    campos, bloques, areas = campos_de(b.get("campos")), {x["id"]: x for x in bloques_de(b.get("bloques"))}, areas_de(b.get("areas"))
    admins = [x["correo"] for x in usuarios_de(b.get("usuarios")) if x["rol"] == "admin" and x["activo"] and x["correo"]]
    portal = _txt(b.get("portal_url"))
    por_id = {c["id"]: c for c in campos}
    grupos, inex = {}, []
    for k in f["faltantes_detalle"]:
        c = por_id.get(k)
        if not c:
            inex.append(k)
        else:
            grupos.setdefault(_area_campo(c, bloques), []).append(c)
    ir = f'<p>Entra al portal (<a href="{portal}">{portal}</a>) o al asistente «Diligenciador de formularios» en Teams y usa «Completar campos».</p>' if portal else \
         "<p>Entra al asistente «Diligenciador de formularios» en Teams y escribe «completar campos».</p>"
    correos, avisadas, sin_correo = [], [], []
    for a in areas:
        cs = grupos.get(a["id"])
        if not cs:
            continue
        if not a["correo"]:
            sin_correo.append(a["nombre"])
            continue
        lis = "".join(f"<li>{c['nombre']} ({(bloques.get(c['bloque']) or {}).get('nombre', '')})</li>" for c in cs)
        correos.append({"para": a["correo"], "asunto": f"Campos pendientes para diligenciar: {f['nombre']} ({f['cliente'] or 'sin cliente'})",
                        "cuerpo": f"<p>Hola{(' ' + a['responsable']) if a['responsable'] else ''}:</p><p>El formulario <b>{f['nombre']}</b> del cliente <b>{f['cliente']}</b> "
                                  f"necesita {len(cs)} dato(s) de {a['nombre']}:</p><ul>{lis}</ul>{ir}<p>Mensaje automático del Diligenciador de formularios.</p>"})
        avisadas.append(a["nombre"])
    if "" in grupos:
        sin_correo.append("campos sin área asignada")
    if inex and admins:
        correos.append({"para": "; ".join(admins), "asunto": f"Datos sin campo en el catálogo: {f['nombre']}",
                        "cuerpo": f"<p>El formulario <b>{f['nombre']}</b> pide datos cuyo campo fue eliminado del catálogo: {', '.join(inex)}.</p>"
                                  "<p>Restáuralos con <code>crear_listas.ps1 -SoloFaltantes</code> o créalos de nuevo en Configuración.</p>"})
    eventos = [_evento(f, "notifica", "Notificó faltantes", u, detalle="Áreas: " + ", ".join(avisadas))] if avisadas else []
    if not f["faltantes_detalle"]:
        msg = "Este formulario no tiene campos pendientes: no hay a quién avisar."
    else:
        msg = (f"Avisé por correo a: {', '.join(avisadas)}." if avisadas else "No envié ningún aviso.") + \
              (f" Sin correo configurado: {', '.join(sin_correo)} (configúralo en Áreas responsables)." if sin_correo else "") + \
              (f" Además avisé a los administradores de {len(inex)} dato(s) sin campo en el catálogo." if inex and admins else "")
    return {"correos": correos, "eventos": eventos, "respuesta": _resp(bool(avisadas), msg, {"avisadas": avisadas, "sinCorreo": sin_correo, "inexistentes": inex})}


# ------------------------------------------------------------------ F05 · Diligenciar formulario
def diligenciar(b: dict) -> dict:
    """F05. Controles de la versión final (no aplican al borrador):
    - la lectura del formato hecha por la IA debe estar revisada por un administrador (Revisada = Sí en DF_Plantillas);
    - las declaraciones en nombre de la empresa exigen confirmado = Sí, que solo pone el tema «Diligenciar formulario»
      cuando la persona pulsa «Confirmar» en la tarjeta (nunca la IA);
    - el historial guarda la huella SHA-256 del archivo, la procedencia de los datos y quién confirmó las declaraciones."""
    u, f = usuario_de(b.get("usuario")), formulario_de(_obj(b.get("formulario")))
    data, campos = _b64(b.get("archivo_b64") or b.get("archivo")), campos_de(b.get("campos"))
    pls = plantillas_de(b.get("plantillas"), campos)
    borrador, confirmado = _si(b.get("borrador")), _si(b.get("confirmado"))
    nada = {"archivo": [], "actualizar": [], "eventos": []}
    pl = _plantilla_de(f, pls)
    if not pl or not data:
        return {**nada, "respuesta": _resp(False, "Primero ejecuta «Revisar formulario»: este formulario aún no tiene formato asignado o no encontré su archivo.")}
    valores = {**M.con_automaticos(valores_de(campos), campos), **f["valores"]}
    ev = M.evaluar(pl["campos"], valores, {c["id"] for c in campos if c["opcional"]})
    if not ev["puede_diligenciar"] and not borrador:
        nombres = {c["id"]: c["nombre"] for c in campos}
        return {**nada, "respuesta": _resp(False, f"No se puede diligenciar: faltan {len(ev['faltantes'])} campo(s): " + ", ".join(nombres.get(k, k) for k in ev["faltantes"][:15]) +
                                           ("…" if len(ev["faltantes"]) > 15 else "") + ". Usa «Notificar faltantes» o pide un borrador.", {"faltantes": ev["faltantes"]})}
    if not borrador and not pl.get("revisada"):
        return {**nada, "respuesta": _resp(False, f"La lectura del formato «{pl['nombre']}» la hizo la IA y un administrador aún no la revisa. "
                                                  "Mientras tanto puedes pedir un borrador. El administrador la revisa en el portal (Configuración → Formatos reconocidos → "
                                                  "Revisar lectura → Guardar y marcar como revisada) o marcando Revisada = Sí en DF_Plantillas.", {"lecturaRevisada": False})}
    decl, recl = _declaraciones(pl, campos, valores), _reclamos(pl, campos, valores)
    tarjeta = _tarjeta_declaraciones(decl, f["nombre"], recl) if decl or recl else None
    if (decl or recl) and not borrador and not confirmado:
        partes = []
        if decl:
            partes.append(f"confirma {len(decl)} declaración(es) que el formulario presenta en nombre de la empresa: " + "; ".join(f"{d['campo']}: {d['valor'] or '(vacío)'}" for d in decl))
        if recl:
            partes.append(f"revisa {len(recl)} dato(s) con un reclamo en trámite del titular: " + "; ".join(r["campo"] for r in recl))
        return {**nada, "respuesta": _resp(False, "Antes de la versión final, " + "; y ".join(partes) + ".",
                                           {"requiereConfirmacion": True, "declaraciones": decl, "reclamos": recl, "tarjeta": tarjeta, "tarjetaJson": json.dumps(tarjeta, ensure_ascii=False)})}
    tipo = M.detectar_tipo(f["nombre"], data)
    out = M.diligenciar(tipo, data, pl, valores)
    base = f["nombre"].rsplit(".", 1)[0]
    archivo = [{"carpeta": "Diligenciados/Borradores" if borrador else "Diligenciados", "nombre": f"{base} ({'borrador' if borrador else 'diligenciado'}).{tipo}",
                "contenido_b64": base64.b64encode(out).decode()}]
    huella, proc = S.huella(out), _procedencia(pl, campos, f)
    if borrador:
        return {**nada, "archivo": archivo, "respuesta": _resp(True, "Borrador listo (no es la versión final y no cambia el estado del formulario).", {"borrador": True, "sha256": huella})}
    hoy, ya = ahora(), f["estado"] == "Diligenciado"
    det = (f"Huella SHA-256: {huella}. Datos: {proc['catalogo']} del catálogo de la empresa, {proc['formulario']} propios del formulario, "
           f"{proc['automatico']} automáticos, {proc['noAplica']} no aplica; ninguno generado por IA.")
    if decl:
        det += f" Declaraciones confirmadas por {u['nombre']} ({u['correo']}): " + "; ".join(d["campo"] for d in decl) + "."
    if recl:
        det += f" Datos con reclamo en trámite revisados por {u['nombre']}: " + "; ".join(f"{r['campo']} ({r['radicado'] or 'sin radicado'})" for r in recl) + "."
    return {"archivo": archivo, "actualizar": [{"ID": f["id"], "Estado": "Diligenciado", "DiligenciadoEn": f["diligenciado_en"] if ya and f["diligenciado_en"] else hoy,
                                               "DiligenciadoPor": u["nombre"], "CompletoEn": f["completo_en"] or hoy}],
            "eventos": [_evento(f, "descarga" if ya else "diligenciado", "Descargó de nuevo" if ya else "Diligenció el formulario", u, detalle=det)],
            "respuesta": _resp(True, "Listo: el formulario quedó diligenciado en su formato original. Revísalo antes de enviarlo al cliente.",
                               {"borrador": False, "sha256": huella, "procedencia": proc, "declaracionesConfirmadas": [d["campo"] for d in decl],
                                "reclamosRevisados": [r["campo"] for r in recl]})}


# ------------------------------------------------------------------ F06a · Consultar formularios / F15 · Inicio
def _para_buscar(b: dict) -> list[dict]:
    clientes = {c["id"]: c for c in clientes_de(b.get("clientes"))}
    pls = {p["id"]: p for p in plantillas_de(b.get("plantillas"))}
    out = []
    for f in formularios_de(b.get("formularios")):
        c = clientes.get(f["cliente_clave"], {})
        out.append({"id": f["id"], "nombre": f["nombre"], "cliente": f["cliente"] or c.get("nombre") or "Sin cliente", "nit": c.get("nit", ""),
                    "formato": pls.get(f["plantilla"], {}).get("nombre", ""), "estado": f["estado"], "creado": f["creado"], "faltantes": f["faltantes"]})
    return out


def buscar(b: dict) -> dict:
    fs = _para_buscar(b)
    r = M.buscar_formularios(fs, _txt(b.get("texto")), _txt(b.get("estado")) or "todos", _txt(b.get("desde"))[:10], _txt(b.get("hasta"))[:10],
                             _txt(b.get("cliente")), _num(b.get("pagina"), 1) or 1)
    if b.get("cliente"):
        msg = f"{r['coincidencias']} formulario(s) de {b.get('cliente')}." + (" Hay más: pide la página siguiente." if r.get("hay_mas") else "")
    else:
        msg = f"{r.get('coincidencias', len(fs))} formulario(s) coinciden." + (" Hay más clientes: pide la página siguiente." if r.get("hay_mas") else "")
    return {"respuesta": _resp(True, msg, r)}


def inicio(b: dict) -> dict:
    fs = _para_buscar(b)
    cuenta = lambda e: sum(1 for f in fs if M.norm(f["estado"]) == e)
    r = M.buscar_formularios(fs, _txt(b.get("texto")), _txt(b.get("estado")) or "todos", "", "", "", _num(b.get("pagina"), 1) or 1)
    card = M.tarjeta_inicio({"total": len(fs), "incompletos": cuenta("incompleto"), "completos": cuenta("completo"), "diligenciados": cuenta("diligenciado")}, r)
    return {"respuesta": _resp(True, f"{len(fs)} formulario(s): {cuenta('incompleto')} incompletos, {cuenta('completo')} completos, {cuenta('diligenciado')} diligenciados.", card)}


# ------------------------------------------------------------------ F06b · Historial / F07 · Métricas
def historial(b: dict) -> dict:
    f = formulario_de(_obj(b.get("formulario")))
    hs = sorted(historial_de(b.get("historial")), key=lambda h: h["fecha"])
    filas = [{"fecha": _fecha_col(h["fecha"]), "usuario": h["usuario"], "evento": h["titulo"] or h["evento"], "area": h["area"], "detalle": h["detalle"]} for h in hs]
    t = {"horasACompleto": _horas(f["creado"], f["completo_en"]) if f["completo_en"] else None,
         "horasADiligenciar": _horas(f["completo_en"], f["diligenciado_en"]) if f["completo_en"] and f["diligenciado_en"] else None,
         "horasTotal": _horas(f["creado"], f["diligenciado_en"]) if f["diligenciado_en"] else None}
    return {"respuesta": _resp(True, f"{f['nombre']}: {len(filas)} evento(s) en el historial.", {"formulario": f["nombre"], "eventos": filas, **t})}


def metricas(b: dict) -> dict:
    desde, hasta = _txt(b.get("desde"))[:10], _txt(b.get("hasta"))[:10]
    fs = formularios_de(b.get("formularios"))
    if _si(b.get("incluir_archivados")):
        for i in _lista(b.get("archivo")):
            fs.append({"id": _num(i.get("FormularioId")), "nombre": _txt(i.get("Title")), "cliente": _txt(i.get("Cliente")), "creado": _txt(i.get("Cargado")),
                       "completo_en": _txt(i.get("CompletoEn")), "diligenciado_en": _txt(i.get("DiligenciadoEn")), "total_inicial": i.get("TotalInicial"),
                       "completos_inicial": i.get("CompletosInicial"), "faltantes": 0})
    fs = [f for f in fs if (not desde or f["creado"][:10] >= desde) and (not hasta or f["creado"][:10] <= hasta)]
    entrada = [{"id": f["id"], "nombre": f["nombre"], "tipo": "pdf" if f["nombre"].lower().endswith(".pdf") else "xlsx", "cliente": f["cliente"] or "Sin cliente",
                "creado": f["creado"], "completo_en": f["completo_en"], "diligenciado_en": f["diligenciado_en"], "total_inicial": f["total_inicial"],
                "completos_inicial": f["completos_inicial"], "faltantes": f["faltantes"]} for f in fs]
    r = M.metricas(entrada, historial_de(b.get("historial")))
    return {"respuesta": _resp(True, f"Métricas de {len(entrada)} formulario(s).", r)}


# ------------------------------------------------------------------ F09 · Cambiar cliente / F10 · Fusionar clientes
def _destino(clientes, texto, nit=""):
    t, n = M.norm(texto), re.sub(r"\D", "", _txt(nit))
    return next((c for c in clientes if c["id"] == texto or M.norm(c["nombre"]) == t or (n and re.sub(r"\D", "", c["nit"]) == n)), None)


def cambiar_cliente(b: dict) -> dict:
    u = usuario_de(b.get("usuario"))
    nada = {"crear_cliente": [], "formularios_actualizar": [], "plantilla_actualizar": [], "cliente_actualizar": [], "eventos": [], "auditoria": []}
    if not _es_admin(u):
        return {**nada, **_solo_admin(u)}
    f = formulario_de(_obj(b.get("formulario")))
    clientes, pls = clientes_de(b.get("clientes")), plantillas_de(b.get("plantillas"))
    destino = _txt(b.get("destino")).strip()
    if not destino:
        return {**nada, "respuesta": _resp(False, "Indica el cliente de destino: ningún formulario puede quedar sin cliente.")}
    dest, crear = _destino(clientes, destino, b.get("nit")), []
    mover = [f]
    if _si(b.get("todo_el_formato")) and f["plantilla"]:
        mover = [f] + [x for x in formularios_de(b.get("formularios")) if x["plantilla"] == f["plantilla"] and x["id"] != f["id"]]
    datos_forms = {}
    for x in mover:
        for k, v in x["valores"].items():
            datos_forms.setdefault(k, v)
    if not dest:
        dest = {"id": _slug_unico(destino, {c["id"] for c in clientes}), "nombre": destino, "nit": _txt(b.get("nit")), "valores": {}, "sp": None}
        crear = [{"Title": dest["nombre"], "Clave": dest["id"], "NIT": dest["nit"], "ValoresJson": json.dumps(datos_forms, ensure_ascii=False)}]
    forms_act, eventos, aud = [], [], []
    for x in mover:
        antes = x["cliente"] or "sin cliente"
        forms_act.append({"ID": x["id"], "ClienteClave": dest["id"], "Cliente": dest["nombre"]})
        eventos.append(_evento({**x, "cliente": dest["nombre"]}, "cliente", "Cambió el cliente", u, detalle=f"{antes} → {dest['nombre']}"))
        aud.append(_aud("editar", "Formulario", x["nombre"], f"cliente: {antes} → {dest['nombre']}", x["id"], u))
    pl = _plantilla_de(f, pls)
    pl_act = [{"ID": pl["sp"], "Title": pl["nombre"], "ClienteClave": dest["id"]}] if pl and _si(b.get("todo_el_formato")) else []
    cli_act = []
    if not crear:
        nv = {**datos_forms, **dest["valores"]}
        if nv != dest["valores"]:
            cli_act = [{"ID": dest["sp"], "Title": dest["nombre"], "ValoresJson": json.dumps(nv, ensure_ascii=False)}]
    return {"crear_cliente": crear, "formularios_actualizar": forms_act, "plantilla_actualizar": pl_act, "cliente_actualizar": cli_act, "eventos": eventos, "auditoria": aud,
            "respuesta": _resp(True, f"Pasé {len(forms_act)} formulario(s) a {dest['nombre']}" + (" (cliente nuevo)" if crear else "") +
                               ". Ahora ejecuta «Revisar formulario» para traer los datos guardados del cliente.", {"cliente": dest["nombre"], "formularios": len(forms_act)})}


def fusionar(b: dict) -> dict:
    u = usuario_de(b.get("usuario"))
    nada = {"formularios_actualizar": [], "plantillas_actualizar": [], "cliente_actualizar": [], "eliminar_items": [], "eventos": [], "auditoria": []}
    if not _es_admin(u):
        return {**nada, **_solo_admin(u)}
    clientes = clientes_de(b.get("clientes"))
    o, d = _destino(clientes, _txt(b.get("origen"))), _destino(clientes, _txt(b.get("destino")))
    if not o or not d or o["id"] == d["id"]:
        return {**nada, "respuesta": _resp(False, "Indica dos clientes distintos que existan: el que desaparece (origen) y el que queda (destino).")}
    forms = [x for x in formularios_de(b.get("formularios"), con_copias=True) if x["cliente_clave"] == o["id"]]
    pls = [p for p in plantillas_de(b.get("plantillas")) if p["cliente"] == o["id"]]
    nv = {**o["valores"], **d["valores"]}
    eventos = [_evento({**x, "cliente": d["nombre"]}, "cliente", "Fusionó clientes", u, detalle=f"{o['nombre']} → {d['nombre']}") for x in forms if not _es_copia(x)]
    return {"formularios_actualizar": [{"ID": x["id"], "ClienteClave": d["id"], "Cliente": d["nombre"]} for x in forms],
            "plantillas_actualizar": [{"ID": p["sp"], "Title": p["nombre"], "ClienteClave": d["id"]} for p in pls],
            "cliente_actualizar": [{"ID": d["sp"], "Title": d["nombre"], "ValoresJson": json.dumps(nv, ensure_ascii=False)}],
            "eliminar_items": [{"lista": "DF_Clientes", "ID": o["sp"]}], "eventos": eventos,
            "auditoria": [_aud("eliminar", "Cliente", o["nombre"], f"fusionado con {d['nombre']}: {len(eventos)} formulario(s) y {len(pls)} formato(s)", o["id"], u)],
            "respuesta": _resp(True, f"Fusioné {o['nombre']} en {d['nombre']}: {len(eventos)} formulario(s) y {len(pls)} formato(s) pasaron a {d['nombre']}.", {})}


# ------------------------------------------------------------------ F11 · Exportar a CSV
def _filtrar(fs, b):
    palabras = [p for p in M.norm(_txt(b.get("texto"))).split() if p]
    est, desde, hasta, cli = M.norm(_txt(b.get("estado")) or "todos"), _txt(b.get("desde"))[:10], _txt(b.get("hasta"))[:10], M.norm(_txt(b.get("cliente")))
    out = []
    for f in fs:
        if est not in ("", "todos") and M.norm(f["estado"]) != est:
            continue
        if (desde and f["creado"][:10] < desde) or (hasta and f["creado"][:10] > hasta) or (cli and M.norm(f["cliente"]) != cli):
            continue
        if all(p in M.norm(" ".join([f["nombre"], f["cliente"], f.get("nit", ""), f.get("formato", "")])) for p in palabras):
            out.append(f)
    return out


def exportar(b: dict) -> dict:
    u, tipo = usuario_de(b.get("usuario")), _txt(b.get("tipo")) or "formularios"
    nada = {"archivo": [], "auditoria": []}
    if tipo in ("datos", "auditoria") and not _es_admin(u):
        return {**nada, **_solo_admin(u)}
    filas = []
    if tipo == "formularios":
        clientes = {c["id"]: c for c in clientes_de(b.get("clientes"))}
        pls = {p["id"]: p for p in plantillas_de(b.get("plantillas"))}
        fs = []
        for f in formularios_de(b.get("formularios")):
            c = clientes.get(f["cliente_clave"], {})
            fs.append({**f, "cliente": f["cliente"] or c.get("nombre", ""), "nit": c.get("nit", ""), "formato": pls.get(f["plantilla"], {}).get("nombre", "")})
        for f in sorted(_filtrar(fs, b), key=lambda x: x["creado"], reverse=True):
            ti = _num(f["total_inicial"], None) if f["total_inicial"] not in (None, "") else None
            ci = _num(f["completos_inicial"], None) if f["completos_inicial"] not in (None, "") else None
            filas.append({"Formulario": f["nombre"].rsplit(".", 1)[0], "Archivo": f["nombre"], "Cliente": f["cliente"], "NIT": f["nit"], "Formato": f["formato"],
                          "Tipo": f["nombre"].rsplit(".", 1)[-1].upper(), "Estado": f["estado"], "Campos faltantes hoy": f["faltantes"],
                          "Campos del formulario": "" if ti is None else ti, "Faltantes al cargar": "" if ti is None or ci is None else ti - ci,
                          "Cargado por": f["cargado_por"], "Cargado": _fecha_col(f["creado"]), "Completo": _fecha_col(f["completo_en"]),
                          "Diligenciado": _fecha_col(f["diligenciado_en"]), "Horas hasta completo": _horas(f["creado"], f["completo_en"]) if f["completo_en"] else "",
                          "Horas totales": _horas(f["creado"], f["diligenciado_en"]) if f["diligenciado_en"] else ""})
    elif tipo == "datos":
        bl, ar = {x["id"]: x for x in bloques_de(b.get("bloques"))}, {a["id"]: a for a in areas_de(b.get("areas"))}
        hoy = _dt.date.today()
        for c in campos_de(b.get("campos")):
            if c["ambito"] != "maestro":
                continue
            vence, estado = "", ("No aplica" if c["noaplica"] else ("Sin información" if not c["valor"] else "Vigente"))
            d = _fecha_d(c["actualizado"])
            if c["vigencia"] and d:
                fv = d + _dt.timedelta(days=c["vigencia"])
                vence = fv.strftime("%d/%m/%Y")
                if c["valor"] and not c["noaplica"]:
                    estado = "Vencido" if fv < hoy else ("Por vencer" if (fv - hoy).days <= 15 else "Vigente")
            filas.append({"Bloque": (bl.get(c["bloque"]) or {}).get("nombre", c["bloque"]), "Campo": c["nombre"], "Valor": "" if c["noaplica"] else c["valor"],
                          "Área responsable": (ar.get(_area_campo(c, bl)) or {}).get("nombre", ""), "Formato": M.TIPOS.get(M.tipo_de(c), "Alfanumérico"),
                          "Opcional": "Sí" if c["opcional"] else "No", "Actualizado": _fecha_col(c["actualizado"], False), "Vigencia (días)": c["vigencia"] or "",
                          "Vence": vence, "Estado": estado})
    elif tipo == "historial":
        idf = _num(b.get("id_archivo"))
        for h in sorted(historial_de(b.get("historial")), key=lambda h: h["fecha"]):
            if not idf or h["formulario"] == idf:
                filas.append({"Fecha y hora": _fecha_col(h["fecha"]), "Usuario": h["usuario"], "Correo": h["correo"], "Evento": h["titulo"] or h["evento"], "Detalle": h["detalle"]})
    elif tipo == "auditoria":
        desde, hasta = _txt(b.get("desde"))[:10], _txt(b.get("hasta"))[:10]
        for i in sorted(_lista(b.get("auditoria_items")), key=lambda i: _txt(i.get("Fecha")), reverse=True):
            dia = _txt(i.get("Fecha"))[:10]
            if (desde and dia < desde) or (hasta and dia > hasta):
                continue
            filas.append({"Fecha y hora": _fecha_col(i.get("Fecha")), "Usuario": _txt(i.get("Usuario")), "Correo": _txt(i.get("Correo")), "Acción": _txt(_v(i.get("Accion"))),
                          "Tipo": _txt(i.get("Tipo")), "Elemento": _txt(i.get("Title")), "Detalle": _txt(i.get("Detalle"))})
    else:
        return {**nada, "respuesta": _resp(False, "Tipo de exportación desconocido: usa formularios, datos, historial o auditoria.")}
    r = M.exportar_csv(tipo, filas)
    nombre = f"{u['correo'].split('@')[0] or 'usuario'}_{r['nombre']}"
    return {"archivo": [{"nombre": nombre, "contenido": r["csv"]}], "auditoria": [_aud("exportar", "CSV", nombre, f"{r['filas']} fila(s)", tipo, u)],
            "respuesta": _resp(True, f"Exporté {r['filas']} fila(s) a {nombre}. Se abre con Excel.", {"filas": r["filas"], "archivo": nombre})}


# ------------------------------------------------------------------ F13 · Eliminar con protección
def eliminar(b: dict) -> dict:
    u = usuario_de(b.get("usuario"))
    nada = {"permitido": False, "eliminar_items": [], "auditoria": []}
    if not _es_admin(u):
        return {**nada, **_solo_admin(u)}
    tipo, clave, ok = _txt(b.get("tipo")).lower(), _txt(b.get("clave")).strip(), _si(b.get("confirmado"))
    pls, campos, bloques = plantillas_de(b.get("plantillas")), campos_de(b.get("campos")), bloques_de(b.get("bloques"))
    areas, clientes, usuarios = areas_de(b.get("areas")), clientes_de(b.get("clientes")), usuarios_de(b.get("usuarios"))
    forms = formularios_de(b.get("formularios"), con_copias=True)
    t = M.norm(clave)
    busca = {"campo": (campos, "DF_Campos"), "area": (areas, "DF_Areas"), "bloque": (bloques, "DF_Bloques"), "cliente": (clientes, "DF_Clientes"),
             "formato": (pls, "DF_Plantillas")}
    if tipo in busca:
        lista, nombre_lista = busca[tipo]
        el = next((x for x in lista if x["id"] == clave or M.norm(x["nombre"]) == t), None)
    elif tipo == "usuario":
        el, nombre_lista = next((x for x in usuarios if x["correo"] == clave.lower() or M.norm(x["nombre"]) == t), None), "DF_Usuarios"
        el = el and {**el, "id": el["correo"]}
    elif tipo == "formulario":
        el, nombre_lista = next((x for x in forms if not _es_copia(x) and (str(x["id"]) == clave or M.norm(x["nombre"]) == t)), None), "DF_Formularios"
    else:
        return {**nada, "respuesta": _resp(False, "Tipo desconocido: campo, area, bloque, cliente, formato, usuario o formulario.")}
    if not el:
        return {**nada, "respuesta": _resp(False, f"No encontré ese {tipo}.")}
    datos_r = {"plantillas": [{"id": p["id"], "nombre": p["nombre"], "cliente": p["cliente"], "campos": p["campos"]} for p in pls],
               "formularios": [{"cliente": x["cliente_clave"], "plantilla": x["plantilla"]} for x in forms if not _es_copia(x)],
               "bloques": [{"id": x["id"], "area": x["area"]} for x in bloques], "campos": [{"id": c["id"], "bloque": c["bloque"], "area": c["area"]} for c in campos],
               "usuarios": [{"area": x["area"]} for x in usuarios], "quien": u["correo"]}
    r = M.puede_eliminar(tipo, el["id"] if tipo != "formulario" else str(el["id"]), datos_r)
    nom = el.get("nombre", clave)
    if not r["permitido"]:
        return {**nada, "respuesta": _resp(False, f"No se puede eliminar «{nom}». {r['motivo']} Alternativa: {r['alternativa']}", r)}
    if not ok:
        return {**nada, "permitido": True, "respuesta": _resp(True, f"¿Confirmas que quieres eliminar «{nom}»? " + (r.get("advertencia") or "No se puede deshacer desde la herramienta (queda en la papelera de SharePoint)."),
                                                              {"requiereConfirmacion": True})}
    items = [{"lista": nombre_lista, "ID": el["sp"] if tipo != "formulario" else el["id"]}]
    if tipo == "formulario":
        base = el["nombre"].rsplit(".", 1)[0]
        items += [{"lista": "DF_Formularios", "ID": x["id"]} for x in forms if _es_copia(x) and x["nombre"].startswith(base + " (")]
        items += [{"lista": "DF_Historial", "ID": h["sp"]} for h in historial_de(b.get("historial")) if h["formulario"] == el["id"]]
    tipos = {"campo": "Campo", "area": "Área", "bloque": "Bloque", "cliente": "Cliente", "formato": "Formato", "usuario": "Usuario", "formulario": "Formulario"}
    return {"permitido": True, "eliminar_items": items, "auditoria": [_aud("eliminar", tipos[tipo], nom, "eliminado desde el asistente", el["id"], u)],
            "respuesta": _resp(True, f"Eliminé «{nom}».", {})}


# ------------------------------------------------------------------ F14 · Archivar y restaurar
def archivar(b: dict) -> dict:
    u = usuario_de(b.get("usuario"))
    nada = {"cantidad": 0, "crear_archivo": [], "eliminar_items": [], "auditoria": []}
    if not _es_admin(u):
        return {**nada, **_solo_admin(u)}
    hasta = _txt(b.get("hasta"))[:10]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", hasta):
        return {**nada, "respuesta": _resp(False, "Indica la fecha límite como AAAA-MM-DD (se archivan los diligenciados hasta ese día).")}
    todos = formularios_de(b.get("formularios"), con_copias=True)
    sel = [f for f in todos if not _es_copia(f) and f["estado"] == "Diligenciado" and f["diligenciado_en"] and _dia_col(f["diligenciado_en"]) <= hasta]
    if not sel:
        return {**nada, "respuesta": _resp(False, f"No hay formularios diligenciados hasta el {hasta}.")}
    if not _si(b.get("confirmado")):
        return {**nada, "cantidad": len(sel), "respuesta": _resp(True, f"Hay {len(sel)} formulario(s) diligenciados hasta el {hasta}. Si los archivas salen de la lista de trabajo, conservan su historial y "
                                                                     "sus tiempos, pero su archivo ya no se podrá descargar. ¿Quieres exportarlos antes a CSV? Confirma para archivar.",
                                                               {"cantidad": len(sel), "requiereConfirmacion": True})}
    hoy, crear, quitar = ahora(), [], []
    for f in sel:
        crear.append({"Title": f["nombre"], "Anio": f["creado"][:4], "DocId": f["doc_id"] or f"sp{f['id']}", "FormularioId": f["id"], "ClienteClave": f["cliente_clave"],
                      "Cliente": f["cliente"], "PlantillaClave": f["plantilla"], "Estado": "Diligenciado", "Cargado": f["creado"] or None, "CompletoEn": f["completo_en"] or None,
                      "DiligenciadoEn": f["diligenciado_en"] or None, "ArchivadoEn": hoy, "TotalInicial": _num(f["total_inicial"]),
                      "CompletosInicial": _num(f["completos_inicial"]), "CargadoPor": f["cargado_por"]})
        base = f["nombre"].rsplit(".", 1)[0]
        quitar += [{"lista": "DF_Formularios", "ID": f["id"]}] + [{"lista": "DF_Formularios", "ID": x["id"]} for x in todos if _es_copia(x) and x["nombre"].startswith(base + " (")]
    return {"cantidad": len(sel), "crear_archivo": crear, "eliminar_items": quitar,
            "auditoria": [_aud("archivar", "Archivo", f"{len(sel)} formulario(s)", f"diligenciados hasta {hasta}", hasta, u)],
            "respuesta": _resp(True, f"Archivé {len(sel)} formulario(s). Siguen contando en las métricas si pides «incluir archivados».", {"cantidad": len(sel)})}


def restaurar(b: dict) -> dict:
    u = usuario_de(b.get("usuario"))
    nada = {"crear_formulario": [], "eliminar_items": [], "auditoria": []}
    if not _es_admin(u):
        return {**nada, **_solo_admin(u)}
    idf, items = _txt(b.get("formulario_id")), _lista(b.get("archivo"))
    i = next((x for x in items if _txt(x.get("FormularioId")).split(".")[0] == idf or _txt(x.get("DocId")) == idf or M.norm(x.get("Title")) == M.norm(idf)), None)
    if not i:
        return {**nada, "respuesta": _resp(False, "No encontré ese formulario en el archivo.")}
    nombre = f"{_txt(i.get('Title')).rsplit('.', 1)[0]} (restaurado sin archivo).txt"
    nota = f"Formulario «{_txt(i.get('Title'))}» archivado el {_fecha_col(i.get('ArchivadoEn'), False)} y restaurado el {_fecha_col(ahora(), False)}. El archivo original ya no está disponible."
    props = {"Estado": "Diligenciado", "ClienteClave": _txt(i.get("ClienteClave")), "Cliente": _txt(i.get("Cliente")), "PlantillaClave": _txt(i.get("PlantillaClave")),
             "TotalInicial": _num(i.get("TotalInicial")), "CompletosInicial": _num(i.get("CompletosInicial")), "CargadoPor": _txt(i.get("CargadoPor")),
             "CompletoEn": _txt(i.get("CompletoEn")) or None, "DiligenciadoEn": _txt(i.get("DiligenciadoEn")) or None, "DocId": _txt(i.get("DocId"))}
    return {"crear_formulario": [{"nombre": nombre, "contenido_b64": base64.b64encode(nota.encode("utf-8")).decode(), **props}],
            "eliminar_items": [{"lista": "DF_Archivo", "ID": i.get("ID")}], "auditoria": [_aud("restaurar", "Archivo", _txt(i.get("Title")), "restaurado a la lista de trabajo", idf, u)],
            "respuesta": _resp(True, f"Restauré «{_txt(i.get('Title'))}» como diligenciado (sin archivo).", {})}


# ------------------------------------------------------------------ F08 · Alerta diaria de vigencia
def alertas(b: dict) -> dict:
    campos, bloques, areas = campos_de(b.get("campos")), {x["id"]: x for x in bloques_de(b.get("bloques"))}, areas_de(b.get("areas"))
    admins = [x["correo"] for x in usuarios_de(b.get("usuarios")) if x["rol"] == "admin" and x["activo"] and x["correo"]]
    hoy = _dt.datetime.now(COL).date()
    avisar = {}
    for c in campos:
        if not c["vigencia"] or not c["valor"] or c["noaplica"] or not c["actualizado"]:
            continue
        d = _fecha_d(c["actualizado"])
        if not d:
            continue
        vence = d + _dt.timedelta(days=c["vigencia"])
        ua = _fecha_d(c["ultimo_aviso"])
        if (vence - hoy).days <= 15 and (not ua or (hoy - ua).days >= 7):
            avisar.setdefault(_area_campo(c, bloques), []).append((c, vence))
    correos, act = [], []
    for a in areas:
        cs = avisar.get(a["id"])
        if not cs or not a["correo"]:
            continue
        filas = "".join(f"<tr><td>{c['nombre']}</td><td>{v.strftime('%d/%m/%Y')}</td><td>{'Vencido' if v < hoy else 'Por vencer'}</td></tr>" for c, v in cs)
        correos.append({"para": a["correo"], "asunto": f"Datos por vencer o vencidos: {a['nombre']}",
                        "cuerpo": f"<p>Estos datos de {a['nombre']} vencen pronto o ya vencieron. Actualízalos en el portal o en el asistente:</p>"
                                  f"<table border='1' cellpadding='4' cellspacing='0'><tr><th>Dato</th><th>Vence</th><th>Estado</th></tr>{filas}</table>"})
        act += [{"ID": c["sp"], "Title": c["nombre"], "UltimoAviso": ahora()} for c, _ in cs]
    # Retención: los borradores y los CSV exportados contienen datos de la empresa; se eliminan pasados N días (papelera de SharePoint: 93 días).
    dias = _num(b.get("retencion_dias"), 30)
    limite = _dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=max(dias, 1))
    def viejo(iso) -> bool:
        try:
            d = _dt.datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", str(iso)).replace("Z", "+00:00"))
            return (d if d.tzinfo else d.replace(tzinfo=_dt.timezone.utc)) < limite
        except ValueError:
            return False
    depurar = [{"lista": "DF_Formularios", "ID": x["id"]} for x in formularios_de(b.get("formularios"), con_copias=True)
               if dias > 0 and "borradores" in [p.lower() for p in x["carpeta"].strip("/").split("/")] and viejo(x["creado"])]
    depurar += [{"lista": "DF_Exportaciones", "ID": _num(i.get("ID", i.get("Id")))} for i in _lista(b.get("exportaciones"))
                if dias > 0 and not _si(i.get("{IsFolder}")) and viejo(_txt(i.get("Created")))]
    sin = [f["nombre"] for f in formularios_de(b.get("formularios")) if not f["cliente_clave"]]
    if sin and admins:
        correos.append({"para": "; ".join(admins), "asunto": f"{len(sin)} formulario(s) sin cliente",
                        "cuerpo": "<p>Estos formularios no tienen cliente y no aparecen en las métricas por cliente. Asígnales cliente:</p><ul>" + "".join(f"<li>{n}</li>" for n in sin) + "</ul>"})
    return {"correos": correos, "campos_actualizar": act, "eliminar_items": depurar,
            "respuesta": _resp(True, f"{len(correos)} correo(s) de alerta; {len(act)} dato(s) avisados; {len(depurar)} borrador(es) o exportación(es) de más de {dias} días eliminados.", {})}


# ------------------------------------------------------------------ F12 · Auditoría automática de cambios hechos a mano
TIPO_LISTA = {"DF_Campos": "Campo", "DF_Areas": "Área", "DF_Bloques": "Bloque", "DF_Usuarios": "Usuario", "DF_Clientes": "Cliente", "DF_Plantillas": "Formato", "DF_Ajustes": "Ajustes"}


def auditar(b: dict) -> dict:
    lista, el = _txt(b.get("lista")), _obj(b.get("elemento"))
    servicio = _txt(b.get("cuenta_servicio")).strip().lower()
    ed = el.get("Editor") or {}
    correo = _txt(ed.get("Email") if isinstance(ed, dict) else "").lower()
    nombre = _txt(ed.get("DisplayName") if isinstance(ed, dict) else "")
    if servicio and correo == servicio:
        return {"auditar": False, "auditoria": [], "respuesta": _resp(True, "Cambio hecho por los flujos: ya quedó auditado.")}
    op = _txt(el.get("OrigenPortal"))
    if op:
        h = _horas(op, el.get("Modified")) if el.get("Modified") else None
        if h is not None and abs(h) * 3600 < 120:
            return {"auditar": False, "auditoria": [], "respuesta": _resp(True, "Cambio hecho desde el portal: ya quedó auditado.")}
    vers = _lista(b.get("versiones"))
    vers = sorted(vers, key=lambda v: _num(_txt(v.get("VersionLabel", "0")).split(".")[0]), reverse=True)
    antes = vers[1] if len(vers) > 1 else None
    limpio = {k: v for k, v in el.items() if not k.startswith(("{", "@")) and k not in ("Editor", "Author")}
    if antes:
        antes = {k: antes.get(k) for k in limpio}
    r = M.cambios(antes, limpio, ocultar=("Valor",) if lista == "DF_Campos" else ())
    if not r["hay_cambios"]:
        return {"auditar": False, "auditoria": [], "respuesta": _resp(True, "Sin cambios que auditar.")}
    item = {"Title": _txt(el.get("Title"))[:255], "Fecha": ahora(), "Usuario": nombre, "Correo": correo, "Accion": r["accion"], "Tipo": TIPO_LISTA.get(lista, lista),
            "Detalle": ("modificado directamente en SharePoint: " + r["detalle"]) if r["detalle"] else "creado directamente en SharePoint", "Referencia": _txt(el.get("Clave") or el.get("ID"))}
    return {"auditar": True, "auditoria": [item], "respuesta": _resp(True, "Cambio auditado.")}


RUTAS = {"identificar": identificar, "cargar": cargar, "interpretar": interpretar, "revisar": revisar, "guardar": guardar, "tarjeta": tarjeta, "datos": datos, "validacion": validacion,
         "notificar": notificar, "diligenciar": diligenciar, "buscar": buscar, "inicio": inicio, "historial": historial, "metricas": metricas,
         "cambiar_cliente": cambiar_cliente, "fusionar": fusionar, "exportar": exportar, "eliminar": eliminar, "archivar": archivar, "restaurar": restaurar,
         "alertas": alertas, "auditar": auditar}
