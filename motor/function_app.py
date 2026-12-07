"""API del motor para Copilot Studio (Azure Functions, modelo Python v2).

Es una API sin estado: el flujo o el agente le pasa el archivo y los datos que leyó de
SharePoint, y la API devuelve la evaluación o el archivo diligenciado. No guarda nada.
Autenticación: clave de función (cabecera x-functions-key).
"""
import base64
import json

import azure.functions as func

import motor
import flujos_api

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


def _json(obj, status=200):
    return func.HttpResponse(json.dumps(obj, ensure_ascii=False), status_code=status, mimetype="application/json")


def _entrada(req: func.HttpRequest):
    b = req.get_json()
    for k in ("plantillas", "plantilla", "valores", "campos", "bloques", "valores_cliente"):  # Power Automate suele mandar JSON como texto
        if isinstance(b.get(k), str):
            b[k] = json.loads(b[k] or "null")
    b["_opc"] = {c.get("id") for c in (b.get("campos") or []) if isinstance(c, dict) and c.get("opcional")}
    if isinstance(b.get("valores"), list):  # filas de DF_Campos: [{Clave, Valor, NoAplica, Opcional}]
        b["_opc"] |= {f["Clave"] for f in b["valores"] if f.get("Clave") and f.get("Opcional")}
        b["valores"] = {f["Clave"]: (motor.NA if f.get("NoAplica") else (f.get("Valor") or "")) for f in b["valores"] if f.get("Clave")}
    extra = b.get("valores_formulario")  # datos propios de este formulario (ámbito "formulario")
    if isinstance(extra, str):
        extra = json.loads(extra or "{}")
    b["valores"] = {**(b.get("valores") or {}), **(extra or {})}
    data = base64.b64decode(b["archivo_b64"]) if b.get("archivo_b64") else b""
    return b, data, motor.detectar_tipo(b.get("nombre", ""), data)


@app.route(route="salud", methods=["GET"])
def salud(req: func.HttpRequest) -> func.HttpResponse:
    return _json({"ok": True})


@app.route(route="analizar", methods=["POST"])
def analizar(req: func.HttpRequest) -> func.HttpResponse:
    """Reconoce el formato y dice qué campos tienen información y cuáles faltan.
    Si el formato es nuevo devuelve el prompt para que el modelo lo lea."""
    try:
        b, data, tipo = _entrada(req)
        campos, valores = b.get("campos") or [], dict(b.get("valores") or {})
        valores = motor.con_automaticos(valores, campos)
        pl = motor.reconocer(b.get("plantillas") or [], tipo, data)
        if not pl:
            return _json({"tipo": tipo, "reconocido": False,
                          "prompt": motor.prompt_lectura(tipo, data, b.get("nombre", ""), b.get("bloques") or [], campos)})
        previos = motor.previos_de_cliente(pl, b.get("valores_cliente") or {})  # memoria del cliente
        ev = motor.evaluar(pl["campos"], {**valores, **previos}, b["_opc"])
        ev["inexistentes"] = motor.inexistentes(pl["campos"], campos) if campos else []
        return _json({"tipo": tipo, "reconocido": True, "plantilla_id": pl.get("id"), "plantilla_nombre": pl.get("nombre"),
                      "cliente_id": pl.get("cliente"), "previos": previos, **ev})
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


@app.route(route="interpretar", methods=["POST"])
def interpretar(req: func.HttpRequest) -> func.HttpResponse:
    """Convierte la respuesta del modelo en una plantilla lista para guardar."""
    try:
        b, _, _ = _entrada(req)
        return _json(motor.interpretar_lectura(b["respuesta"], b["tipo"], b.get("campos") or [], b.get("bloques") or []))
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


@app.route(route="diligenciar", methods=["POST"])
def diligenciar(req: func.HttpRequest) -> func.HttpResponse:
    """Devuelve el archivo original diligenciado. Se niega si falta algún campo."""
    try:
        b, data, tipo = _entrada(req)
        pl = b["plantilla"]
        valores = motor.con_automaticos(dict(b.get("valores") or {}), b.get("campos") or [])
        ev = motor.evaluar(pl["campos"], valores, b["_opc"])
        if not ev["puede_diligenciar"] and not b.get("borrador"):
            return _json({"error": "Formulario incompleto", **ev}, 409)
        out = motor.diligenciar(tipo, data, pl, valores)
        base = b.get("nombre", "formulario").rsplit(".", 1)[0]
        return _json({"nombre": f"{base} diligenciado.{tipo}", "archivo_b64": base64.b64encode(out).decode(), **ev})
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


@app.route(route="reevaluar", methods=["POST"])
def reevaluar(req: func.HttpRequest) -> func.HttpResponse:
    """Evalúa de nuevo varios formularios abiertos (sin archivo) después de cambiar un dato."""
    try:
        b, _, _ = _entrada(req)
        formularios = b.get("formularios") or []
        if isinstance(formularios, str):
            formularios = json.loads(formularios)
        for f in formularios:
            if isinstance(f.get("valores_formulario"), str):
                f["valores_formulario"] = json.loads(f["valores_formulario"] or "{}")
        valores = motor.con_automaticos(b.get("valores") or {}, b.get("campos") or [])
        res = motor.reevaluar(formularios, b.get("plantillas") or [], valores, b["_opc"])
        if b.get("campos"):
            por_id = {p.get("id"): p for p in b.get("plantillas") or []}
            for f, r in zip(formularios, res):
                pl = por_id.get(f.get("plantilla_id"))
                r["inexistentes"] = motor.inexistentes(pl["campos"], b["campos"]) if pl else []
        return _json({"formularios": res})
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


@app.route(route="metricas", methods=["POST"])
def metricas(req: func.HttpRequest) -> func.HttpResponse:
    """Indicadores del proceso a partir de las listas DF_Formularios y DF_Historial."""
    try:
        b = req.get_json()
        fs, hs = b.get("formularios") or [], b.get("historial") or []
        fs = json.loads(fs) if isinstance(fs, str) else fs
        hs = json.loads(hs) if isinstance(hs, str) else hs
        return _json(motor.metricas(fs, hs))
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


@app.route(route="validar", methods=["POST"])
def validar(req: func.HttpRequest) -> func.HttpResponse:
    """Comprueba que un valor cumple el formato de su campo (teléfono, correo, fecha o alfanumérico).
    Entrada: campo {id, nombre, tipo, opciones, ambito}, valor, y plantilla (opcional) para saber el formato de fecha del formulario."""
    try:
        b = req.get_json()
        campo, pl = b.get("campo") or {}, b.get("plantilla")
        campo = json.loads(campo) if isinstance(campo, str) else campo
        pl = json.loads(pl) if isinstance(pl, str) and pl else pl
        if isinstance(campo.get("opciones"), str):
            campo["opciones"] = [o.strip() for o in campo["opciones"].split(",") if o.strip()]
        patron = b.get("patron") or motor.patron_de(pl, campo.get("id") or b.get("clave") or "")
        return _json(motor.validar_valor(campo, b.get("valor"), patron))
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


def _lista(v):
    return json.loads(v) if isinstance(v, str) and v else (v or [])


@app.route(route="tarjeta", methods=["POST"])
def tarjeta(req: func.HttpRequest) -> func.HttpResponse:
    """Tarjeta adaptable para diligenciar varios campos con validación en la propia tarjeta.
    Entrada: campos (los que se van a pedir), plantilla (opcional), valores (opcional), titulo."""
    try:
        b = req.get_json()
        pl = b.get("plantilla")
        pl = json.loads(pl) if isinstance(pl, str) and pl else pl
        vals = b.get("valores")
        vals = json.loads(vals) if isinstance(vals, str) and vals else (vals or {})
        return _json({"tarjeta": motor.tarjeta_campos(_lista(b.get("campos")), pl, vals, b.get("titulo") or "Completar campos")})
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


@app.route(route="validar_lote", methods=["POST"])
def validar_lote(req: func.HttpRequest) -> func.HttpResponse:
    """Valida todas las respuestas de la tarjeta antes de guardar. Si hay un error no se guarda ninguna."""
    try:
        b = req.get_json()
        pl = b.get("plantilla")
        pl = json.loads(pl) if isinstance(pl, str) and pl else pl
        resp = b.get("respuestas")
        resp = json.loads(resp) if isinstance(resp, str) and resp else (resp or {})
        return _json(motor.validar_lote(_lista(b.get("campos")), resp, pl))
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


@app.route(route="buscar", methods=["POST"])
def buscar(req: func.HttpRequest) -> func.HttpResponse:
    """Busca y agrupa formularios: 4 clientes por página con sus 4 más recientes, o todos los de un cliente."""
    try:
        b = req.get_json()
        return _json(motor.buscar_formularios(_lista(b.get("formularios")), b.get("texto") or "", b.get("estado") or "todos", b.get("desde") or "",
                                              b.get("hasta") or "", b.get("cliente") or "", b.get("pagina") or 1))
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


def _obj(v):
    return json.loads(v) if isinstance(v, str) and v else (v or {})


@app.route(route="exportar", methods=["POST"])
def exportar(req: func.HttpRequest) -> func.HttpResponse:
    """CSV listo para Excel. Entrada: tipo (formularios | datos | historial | auditoria) y filas. Salida: nombre, filas, csv (texto)."""
    try:
        b = req.get_json()
        return _json(motor.exportar_csv(b.get("tipo") or "formularios", _lista(b.get("filas"))))
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


@app.route(route="cambios", methods=["POST"])
def cambios(req: func.HttpRequest) -> func.HttpResponse:
    """Detalle de auditoría: qué cambió entre dos versiones de un elemento."""
    try:
        b = req.get_json()
        return _json(motor.cambios(_obj(b.get("antes")), _obj(b.get("despues"))))
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


@app.route(route="puede_eliminar", methods=["POST"])
def puede_eliminar(req: func.HttpRequest) -> func.HttpResponse:
    """Aplica las mismas protecciones de eliminación que la versión de Claude."""
    try:
        b = req.get_json()
        return _json(motor.puede_eliminar(b.get("tipo") or "", b.get("clave") or "", _obj(b.get("datos"))))
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


@app.route(route="tarjeta_inicio", methods=["POST"])
def tarjeta_inicio(req: func.HttpRequest) -> func.HttpResponse:
    """Tarjeta de inicio: cifras y clientes con sus formularios recientes. Entrada: formularios y los mismos filtros de /buscar."""
    try:
        b = req.get_json()
        forms = _lista(b.get("formularios"))
        cuenta = lambda e: sum(1 for f in forms if motor.norm(f.get("estado")) == e)
        res = motor.buscar_formularios(forms, b.get("texto") or "", b.get("estado") or "todos", b.get("desde") or "", b.get("hasta") or "", "", b.get("pagina") or 1)
        return _json({"tarjeta": motor.tarjeta_inicio({"total": len(forms), "incompletos": cuenta("incompleto"), "completos": cuenta("completo"), "diligenciados": cuenta("diligenciado")}, res), "resultado": res})
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e)}, 400)


@app.route(route="ia", methods=["POST", "OPTIONS"])
def ia(req: func.HttpRequest) -> func.HttpResponse:
    """Lectura de formatos nuevos para el portal web. Reenvía el prompt a un modelo de Azure OpenAI / Azure AI Foundry.
    Variables de la aplicación de funciones: IA_ENDPOINT (https://<recurso>.openai.azure.com), IA_DEPLOYMENT, IA_KEY, IA_API_VERSION (opcional) y PORTAL_ORIGEN.
    Protege esta ruta con la autenticación de App Service (Entra ID): el portal envía el token de la persona."""
    import os, urllib.request
    cors = {"Access-Control-Allow-Origin": os.environ.get("PORTAL_ORIGEN", "*"), "Access-Control-Allow-Headers": "authorization,content-type,x-functions-key", "Access-Control-Allow-Methods": "POST,OPTIONS"}
    if req.method == "OPTIONS":
        return func.HttpResponse(status_code=204, headers=cors)
    try:
        if not os.environ.get("IA_ENDPOINT"):
            return func.HttpResponse(json.dumps({"error": "La lectura con IA no está configurada en el motor (IA_ENDPOINT)."}), status_code=501, mimetype="application/json", headers=cors)
        prompt = (req.get_json() or {}).get("prompt") or ""
        url = f"{os.environ['IA_ENDPOINT'].rstrip('/')}/openai/deployments/{os.environ['IA_DEPLOYMENT']}/chat/completions?api-version={os.environ.get('IA_API_VERSION', '2024-10-21')}"
        cuerpo = json.dumps({"messages": [{"role": "user", "content": prompt}], "max_tokens": 8000, "temperature": 0}).encode()
        r = urllib.request.Request(url, data=cuerpo, headers={"Content-Type": "application/json", "api-key": os.environ["IA_KEY"]})
        with urllib.request.urlopen(r, timeout=180) as resp:
            j = json.loads(resp.read())
        op = j["choices"][0]
        return func.HttpResponse(json.dumps({"text": op["message"]["content"], "truncated": op.get("finish_reason") == "length"}, ensure_ascii=False), mimetype="application/json", headers=cors)
    except Exception as e:  # noqa: BLE001
        return func.HttpResponse(json.dumps({"error": str(e)}), status_code=502, mimetype="application/json", headers=cors)


@app.route(route="f/{nombre}", methods=["POST"])
def flujo(req: func.HttpRequest) -> func.HttpResponse:
    """API para los flujos de Power Automate (v2.7): una ruta por flujo. Recibe las listas de SharePoint tal como las devuelve
    el conector y responde {respuesta: {ok, mensaje, datos}} más las listas de lo que el flujo debe escribir. Ver flujos_api.py."""
    nombre = (req.route_params.get("nombre") or "").strip().lower()
    fn = flujos_api.RUTAS.get(nombre)
    if not fn:
        return _json({"error": f"Ruta desconocida: f/{nombre}", "rutas": sorted(flujos_api.RUTAS)}, 404)
    try:
        cuerpo = req.get_json()
    except ValueError:
        return _json({"error": "El cuerpo debe ser JSON.", "respuesta": {"ok": False, "mensaje": "El flujo envió un cuerpo que no es JSON.", "datos": {}}}, 400)
    try:
        return _json(fn(cuerpo or {}))
    except Exception as e:  # noqa: BLE001
        return _json({"error": str(e), "respuesta": {"ok": False, "mensaje": f"El motor no pudo procesar la solicitud ({e}). Reintenta; si se repite, avisa a TI.", "datos": {}}}, 400)
