"""Prueba de la API para flujos (motor/flujos_api.py) con listas en el formato EXACTO que devuelve el conector de SharePoint.
Recorre el ciclo de un formulario como lo harían los flujos: cargar → revisar → tarjeta → guardar → notificar → diligenciar, y las
operaciones de administración. Se ejecuta desde la carpeta motor:  python3 test_flujos_api.py"""
import base64, copy, json, sys
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flujos_api as F
import function_app as FA
import azure.functions as func

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = json.load(open(f"{PKG}/motor/semilla.json", encoding="utf-8"))
XLSX = base64.b64encode(open(f"{PKG}/formularios_prueba/FOR-PRV-001_en_blanco.xlsx", "rb").read()).decode()
PDF = base64.b64encode(open(f"{PKG}/formularios_prueba/FOR-PRV-002_en_blanco.pdf", "rb").read()).decode()
OK = 0


def chk(cond, msg):
    global OK
    if not cond:
        raise AssertionError(msg)
    OK += 1
    print("  ✓", msg)


ch = lambda v: {"@odata.type": "#Microsoft.Azure.Connectors.SharePoint.SPListExpandedReference", "Id": 0, "Value": v}
AREAS = [{"ID": i + 1, "Title": a["nombre"], "Clave": a["id"], "Responsable": f"Resp {a['nombre']}", "Correo": f"{a['id']}@contoso.com" if a["id"] != "hsq" else ""}
         for i, a in enumerate(S["areas"])]
BLOQUES = [{"ID": i + 1, "Title": b["nombre"], "Clave": b["id"], "AreaClave": b["area"], "Orden": b["orden"]} for i, b in enumerate(S["bloques"])]
CAMPOS = [{"ID": i + 1, "Title": c["nombre"], "Clave": c["id"], "BloqueClave": c["bloque"], "AreaClave": None, "Valor": c["valor"],
           "Opciones": ", ".join(c.get("opciones") or []), "NoAplica": False, "Opcional": False, "Ambito": ch(c["ambito"]), "Tipo": ch(c.get("tipo", "texto")),
           "VigenciaDias": c.get("vigenciaDias", 0), "Actualizado": "2026-11-01T15:00:00Z", "UltimoAviso": None, "@odata.etag": "\"1\""}
          for i, c in enumerate(S["campos"])]
CLIENTES = [{"ID": i + 1, "Title": c["nombre"], "Clave": c["id"], "NIT": c["nit"], "ValoresJson": "{}"} for i, c in enumerate(S["clientes"])]
PLANTILLAS = [{"ID": i + 1, "Title": p["nombre"], "Clave": p["id"], "Tipo": p["tipo"], "Hoja": p.get("hoja"), "ClienteClave": p["cliente"],
               "FirmaJson": json.dumps(p["firma"], ensure_ascii=False), "CamposJson": json.dumps(p["campos"], ensure_ascii=False), "Revisada": True}
              for i, p in enumerate(S["plantillas"])]
ADMIN = {"ID": 1, "Title": "Admin TI", "Correo": "ti@contoso.com", "Rol": ch("admin"), "AreaClave": None, "Activo": True}
TES = {"ID": 2, "Title": "Ana Tesorería", "Correo": "ana@contoso.com", "Rol": ch("responsable"), "AreaClave": "tes", "Activo": True}
USUARIOS = [ADMIN, TES]


def archivo(idf, nombre, **k):
    base = {"ID": idf, "ItemInternalId": str(idf), "{Name}": nombre.rsplit(".", 1)[0], "{FilenameWithExtension}": nombre, "{Path}": "DF_Formularios/", "{IsFolder}": False,
            "Created": "2026-11-10T14:00:00Z", "Modified": "2026-11-10T14:00:00Z", "Estado": ch("Incompleto"), "Faltantes": None, "FaltantesDetalle": None,
            "TotalInicial": None, "CompletosInicial": None, "ValoresJson": None, "ValidacionesJson": None, "PlantillaClave": None, "ClienteClave": None,
            "Cliente": None, "CargadoPor": None, "CompletoEn": None, "DiligenciadoEn": None, "DiligenciadoPor": None}
    base.update(k)
    return base


def aplicar(item, act):
    """Simula «Actualizar propiedades del archivo»: escribe en el elemento lo que devolvió el motor."""
    for k, v in act.items():
        if k == "ID":
            continue
        item[k] = ch(v) if k == "Estado" else v


def via_http(nombre, cuerpo):
    req = func.HttpRequest(method="POST", url=f"/api/f/{nombre}", route_params={"nombre": nombre}, body=json.dumps(cuerpo).encode(), headers={"Content-Type": "application/json"})
    r = FA.flujo.build().get_user_function()(req)
    return r.status_code, json.loads(r.get_body())


print("F01 · Cargar (formato conocido)")
st, r = via_http("cargar", {"nombre": "FOR-PRV-001_en_blanco.xlsx", "archivo_b64": XLSX, "id_archivo": 7, "plantillas": {"value": PLANTILLAS}, "campos": CAMPOS, "bloques": BLOQUES})
chk(st == 200 and r["reconocido"] and not r["leer_con_ia"] and r["respuesta"]["ok"], "reconoce el Excel de CALDERAS DEMO por HTTP (cuerpo crudo de Obtener elementos)")
r = F.cargar({"nombre": "contrato.docx", "archivo_b64": base64.b64encode(b"hola").decode(), "id_archivo": 1})
chk(not r["respuesta"]["ok"] and not r["leer_con_ia"], "rechaza un .docx sin pasar por la IA")

print("F01 · Cargar e interpretar (formato nuevo)")
r = F.cargar({"nombre": "nuevo.xlsx", "archivo_b64": XLSX, "id_archivo": 8, "plantillas": [], "campos": CAMPOS, "bloques": BLOQUES})
chk(r["leer_con_ia"] and len(r["prompt"]) > 1000, "formato nuevo: pide lectura con IA y entrega el prompt")
ia = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "lectura_ia_ejemplo.txt"), encoding="utf-8").read().replace("NOMBRE|", "CLIENTE|CALDERAS DEMO S.A.S.|800.218.959-7\nNOMBRE|", 1)
r = F.interpretar({"respuesta": ia, "tipo": "xlsx", "nombre": "nuevo.xlsx", "id_archivo": 8, "campos": CAMPOS, "bloques": BLOQUES, "clientes": CLIENTES, "usuario": ADMIN})
chk(not r["crear_cliente"] and r["crear_plantilla"][0]["ClienteClave"] == "calderas_demo", "reconoce al cliente existente por NIT (sin crear otro)")
chk(len(r["crear_campos"]) == 2 and r["crear_bloque"] and r["eventos"][0]["Evento"] == "lectura", "crea 2 campos nuevos, el bloque «otros» y el evento de lectura")
ex = json.loads(r["crear_plantilla"][0]["Extra"])
chk(ex["lecturaIA"] == json.loads(r["crear_plantilla"][0]["CamposJson"]) and ex["leidaIA"] and r["crear_plantilla"][0]["Revisada"] is False, "conserva la lectura original de la IA (Extra) para medir su exactitud al revisarla")
r2 = F.interpretar({"respuesta": ia.replace("CALDERAS DEMO S.A.S.|800.218.959-7", "Nuevo Cliente SAS|900111222"), "tipo": "xlsx", "nombre": "nuevo.xlsx", "id_archivo": 8,
                    "campos": CAMPOS, "bloques": BLOQUES, "clientes": CLIENTES, "usuario": ADMIN})
chk(r2["crear_cliente"] and r2["crear_cliente"][0]["Clave"] == "nuevo_cliente_sas", "crea el cliente nuevo cuando no existe")

print("F01b · Revisar")
FORM = archivo(7, "FOR-PRV-001_en_blanco.xlsx")
base = {"plantillas": PLANTILLAS, "campos": CAMPOS, "bloques": BLOQUES, "areas": AREAS, "clientes": CLIENTES, "usuario": ADMIN}
r = F.revisar({**base, "formulario": FORM, "archivo_b64": {"$content-type": "application/octet-stream", "$content": XLSX}})
d = r["respuesta"]["datos"]
chk(d["cliente"] == "CALDERAS DEMO S.A.S." and d["completos"] == 39 and d["total"] == 54 and len(d["faltantes"]) == 15, "CALDERAS DEMO: 39 de 54, faltan 15 (igual que la lista de verificación)")
chk(r["actualizar"][0]["Estado"] == "Incompleto" and r["actualizar"][0]["TotalInicial"] == 54 and [e["Evento"] for e in r["eventos"]] == ["carga"], "escribe estado y totales, y registra la carga")
aplicar(FORM, r["actualizar"][0])
r = F.revisar({**base, "formulario": FORM, "archivo_b64": XLSX})
chk(not r["eventos"], "revisar de nuevo no repite el evento de carga")
PDFF = archivo(9, "FOR-PRV-002_en_blanco.pdf")
r = F.revisar({**base, "formulario": PDFF, "archivo_b64": PDF})
chk(r["respuesta"]["datos"]["completos"] == 42 and r["respuesta"]["datos"]["total"] == 63, "PDF de Aceros Demo: 42 de 63")
aplicar(PDFF, r["actualizar"][0])
sin_cli = copy.deepcopy(PLANTILLAS)
sin_cli[0]["ClienteClave"] = ""
r = F.revisar({**base, "plantillas": sin_cli, "formulario": archivo(10, "otro.xlsx"), "archivo_b64": XLSX})
chk(r["requiere_cliente"] and not r["respuesta"]["ok"] and "CALDERAS DEMO S.A.S." in r["respuesta"]["datos"]["clientes"], "sin cliente: lo pide y no evalúa")

print("F02b · Tarjeta")
falt = FORM["FaltantesDetalle"].split(", ")
tes_keys = [c["Clave"] for c in CAMPOS if c["Clave"] in falt and next(b for b in BLOQUES if b["Clave"] == c["BloqueClave"])["AreaClave"] == "tes"]
r = F.tarjeta({"formulario": FORM, "campos": CAMPOS, "bloques": BLOQUES, "plantillas": PLANTILLAS, "areas": AREAS, "usuario": TES, "solo_faltantes": True})
ids = [e["id"] for e in r["respuesta"]["datos"]["body"] if e.get("id")]
chk(r["respuesta"]["ok"] and set(ids) == set(tes_keys) and ids, f"tarjeta de Tesorería con sus {len(ids)} faltante(s)")

print("F02 · Guardar")
gb = {"formulario": FORM, "campos": CAMPOS, "bloques": BLOQUES, "areas": AREAS, "plantillas": PLANTILLAS, "clientes": CLIENTES, "abiertos": [FORM, PDFF]}
tel = next(k for k in tes_keys if "telefono" in k or "tel" in k) if any("tel" in k for k in tes_keys) else tes_keys[0]
r = F.guardar({**gb, "usuario": TES, "respuestas": json.dumps({tel: "602 555-1234", "accion": "guardar_campos"})})
chk(not r["valido"] and not r["campos_actualizar"] and "números" in r["respuesta"]["mensaje"], f"rechaza «602 555-1234» en {tel} y no guarda nada")
nit = "nit"
r = F.guardar({**gb, "usuario": TES, "respuestas": {nit: "123"}})
chk(not r["valido"] and "pertenece a" in r["respuesta"]["mensaje"], "Tesorería no puede cambiar el NIT (es de otra área)")
r = F.guardar({**gb, "usuario": TES, "respuestas": {"campo_borrado": "x"}})
chk(not r["valido"] and "ya no existe" in r["respuesta"]["mensaje"], "campo eliminado del catálogo: lo informa")
valores = {}
for k in tes_keys:
    c = next(x for x in CAMPOS if x["Clave"] == k)
    t = c["Tipo"]["Value"]
    valores[k] = "6025551234" if t == "telefono" else ("pagos@contoso.com" if t == "email" else ("05/03/2026" if t == "fecha" else (c["Opciones"].split(", ")[0] if c["Opciones"] else "Dato de prueba")))
r = F.guardar({**gb, "usuario": TES, "respuestas": json.dumps(valores)})
chk(r["valido"] and len(r["campos_actualizar"]) + sum(1 for k in valores if next(x for x in CAMPOS if x["Clave"] == k)["Ambito"]["Value"] == "formulario") == len(valores), "guarda todos los datos válidos")
act = next(x for x in r["formularios_actualizar"] if x["ID"] == 7)
chk(act["Faltantes"] == 15 - len(tes_keys), f"el formulario baja de 15 a {act['Faltantes']} faltantes")
chk(any(e["Evento"] == "campos" and e["Area"] == "Tesorería" for e in r["eventos"]) and len(r["auditoria"]) == len(valores), "registra evento por área y auditoría por campo")
chk(all(a["Detalle"].startswith("valor: ") and not any(v and v in a["Detalle"] for v in valores.values()) for a in r["auditoria"]),
    "la auditoría dice qué pasó con cada valor sin copiar los datos (minimización, 2.9)")
otro = [x for x in r["formularios_actualizar"] if x["ID"] == 9]
print("     (también actualiza el PDF en proceso:", bool(otro), ")")
for ca in r["campos_actualizar"]:
    it = next(x for x in CAMPOS if x["ID"] == ca["ID"])
    it["Valor"], it["NoAplica"] = ca["Valor"], ca["NoAplica"]
for fa in r["formularios_actualizar"]:
    aplicar(FORM if fa["ID"] == 7 else PDFF, fa)

print("F03a / F03b · Consultar y validar")
r = F.datos({"formulario": FORM, "campos": CAMPOS, "bloques": BLOQUES, "plantillas": PLANTILLAS, "usuario": TES})
chk(r["respuesta"]["ok"] and r["respuesta"]["datos"]["filas"] and all(f["bloque"] for f in r["respuesta"]["datos"]["filas"]), f"Tesorería ve {len(r['respuesta']['datos']['filas'])} datos de su área")
r = F.validacion({"formulario": FORM, "campos": CAMPOS, "bloques": BLOQUES, "plantillas": PLANTILLAS, "areas": AREAS, "usuario": TES})
chk("tes" in json.loads(r["actualizar"][0]["ValidacionesJson"]) and r["eventos"][0]["Evento"] == "valida", "valida Tesorería y registra el evento")

print("F04 · Notificar")
r = F.notificar({"formulario": FORM, "campos": CAMPOS, "bloques": BLOQUES, "areas": AREAS, "usuarios": USUARIOS, "usuario": ADMIN, "portal_url": "https://portal.example"})
chk(r["correos"] and all(c["para"].endswith("@contoso.com") and "<li>" in c["cuerpo"] for c in r["correos"]), f"{len(r['correos'])} correo(s) a las áreas con faltantes")
chk(r["eventos"] and r["eventos"][0]["Evento"] == "notifica", "registra la notificación")

print("F05 · Diligenciar")
db = {"formulario": FORM, "archivo_b64": XLSX, "plantillas": PLANTILLAS, "campos": CAMPOS, "usuario": ADMIN}
r = F.diligenciar(db)
chk(not r["respuesta"]["ok"] and not r["archivo"], "incompleto: no diligencia")
r = F.diligenciar({**db, "borrador": True})
chk(r["archivo"] and r["archivo"][0]["carpeta"] == "Diligenciados/Borradores" and not r["actualizar"], "borrador: archivo en Borradores sin cambiar el estado")
def ejemplo(k):
    c = next(x for x in CAMPOS if x["Clave"] == k)
    t = c["Tipo"]["Value"]
    if c["Opciones"]:
        return c["Opciones"].split(", ")[0]
    return {"telefono": "6025551234", "email": "x@contoso.com", "fecha": "05/03/2026"}.get(t, "Prueba")
resto = {k: ejemplo(k) for k in FORM["FaltantesDetalle"].split(", ") if k}
r = F.guardar({**gb, "formulario": FORM, "usuario": ADMIN, "respuestas": resto})
chk(r["valido"] and r["respuesta"]["datos"]["puedeDiligenciar"], "el administrador completa lo que faltaba: queda Completo")
chk(any(e["Evento"] == "completo" for e in r["eventos"]), "registra el evento «completo»")
for ca in r["campos_actualizar"]:
    it = next(x for x in CAMPOS if x["ID"] == ca["ID"])
    it["Valor"], it["NoAplica"] = ca["Valor"], ca["NoAplica"]
for fa in r["formularios_actualizar"]:
    aplicar(FORM if fa["ID"] == 7 else PDFF, fa)
r = F.diligenciar({**db, "formulario": FORM})
chk(r["respuesta"]["ok"] and r["archivo"][0]["nombre"].endswith("(diligenciado).xlsx") and r["actualizar"][0]["Estado"] == "Diligenciado", "diligencia el Excel y lo marca Diligenciado")
out = base64.b64decode(r["archivo"][0]["contenido_b64"])
chk(out[:2] == b"PK" and len(out) > 20000, "el archivo devuelto es un Excel válido")
aplicar(FORM, r["actualizar"][0])
FORM["DiligenciadoEn"] = "2026-11-12T16:00:00Z"
COPIA = archivo(20, "FOR-PRV-001_en_blanco (diligenciado).xlsx", **{"{Path}": "DF_Formularios/Diligenciados/"})

print("F06a / F15 · Consultar e inicio")
TODOS = [FORM, PDFF, COPIA]
r = F.buscar({"formularios": {"value": TODOS}, "clientes": CLIENTES, "plantillas": PLANTILLAS, "texto": "acer"})
chk(r["respuesta"]["datos"]["coincidencias"] == 1, "buscar «acer» devuelve solo Aceros Demo (la copia diligenciada no cuenta)")
r = F.inicio({"formularios": TODOS, "clientes": CLIENTES, "plantillas": PLANTILLAS})
chk(r["respuesta"]["datos"]["type"] == "AdaptiveCard" and "2 formulario(s)" in r["respuesta"]["mensaje"], "tarjeta de inicio con 2 formularios")

print("F06b / F07 · Historial y métricas")
HIST = [{"ID": 1, "FormularioId": 7, "Title": "Cargó el formulario", "Fecha": "2026-11-10T14:00:00Z", "Usuario": "Admin TI", "Correo": "ti@contoso.com", "Evento": ch("carga"), "Area": "", "Campos": 0, "Detalle": "39 de 54"},
        {"ID": 2, "FormularioId": 7, "Title": "Diligenció campos", "Fecha": "2026-11-11T15:00:00Z", "Usuario": "Ana", "Correo": "ana@contoso.com", "Evento": ch("campos"), "Area": "Tesorería", "Campos": 3, "Detalle": "x"}]
r = F.historial({"formulario": FORM, "historial": HIST})
chk(len(r["respuesta"]["datos"]["eventos"]) == 2 and r["respuesta"]["datos"]["eventos"][0]["fecha"] == "10/11/2026 09:00", "historial con hora de Colombia")
r = F.metricas({"formularios": TODOS, "historial": HIST})
chk(r["respuesta"]["datos"]["recibidos"] == 2, "métricas: 2 recibidos (sin contar la copia)")

print("F11 · Exportar")
for t in ("formularios", "datos", "historial"):
    r = F.exportar({"tipo": t, "usuario": ADMIN, "formularios": TODOS, "clientes": CLIENTES, "plantillas": PLANTILLAS, "campos": CAMPOS, "bloques": BLOQUES, "areas": AREAS,
                    "historial": HIST, "id_archivo": 7})
    chk(r["archivo"] and r["archivo"][0]["contenido"].startswith("﻿") and r["auditoria"][0]["Accion"] == "exportar", f"CSV de {t}: {r['respuesta']['datos']['filas']} fila(s)")
r = F.exportar({"tipo": "datos", "usuario": TES})
chk(not r["archivo"], "un responsable no puede exportar los datos de la empresa")

print("F13 · Eliminar con protección")
el = {"usuario": ADMIN, "plantillas": PLANTILLAS, "campos": CAMPOS, "bloques": BLOQUES, "areas": AREAS, "clientes": CLIENTES, "usuarios": USUARIOS, "formularios": TODOS, "historial": HIST}
r = F.eliminar({**el, "tipo": "campo", "clave": "nit"})
chk(not r["permitido"] and "formato" in r["respuesta"]["mensaje"], "no deja eliminar el NIT (lo piden formatos)")
r = F.eliminar({**el, "tipo": "cliente", "clave": "CALDERAS DEMO S.A.S."})
chk(not r["permitido"] and "Fusionar" in r["respuesta"]["mensaje"], "no deja eliminar un cliente con formularios: propone fusionar")
r = F.eliminar({**el, "tipo": "formulario", "clave": "7"})
chk(r["permitido"] and not r["eliminar_items"] and r["respuesta"]["datos"]["requiereConfirmacion"], "formulario: pide confirmación primero")
r = F.eliminar({**el, "tipo": "formulario", "clave": "7", "confirmado": True})
chk({(i["lista"], i["ID"]) for i in r["eliminar_items"]} == {("DF_Formularios", 7), ("DF_Formularios", 20), ("DF_Historial", 1), ("DF_Historial", 2)}, "confirmado: borra el archivo, su copia y su historial")
r = F.eliminar({**el, "usuario": TES, "tipo": "campo", "clave": "nit"})
chk(not r["respuesta"]["ok"] and "administrador" in r["respuesta"]["mensaje"], "solo el administrador elimina")

print("F14 · Archivar y restaurar")
r = F.archivar({"usuario": ADMIN, "formularios": TODOS, "hasta": "2026-11-30"})
chk(r["cantidad"] == 1 and not r["crear_archivo"], "archivar: dice cuántos y pide confirmación")
r = F.archivar({"usuario": ADMIN, "formularios": TODOS, "hasta": "2026-11-30", "confirmado": "true"})
chk(len(r["crear_archivo"]) == 1 and {i["ID"] for i in r["eliminar_items"]} == {7, 20}, "archiva el formulario y quita el original y su copia")
ARCH = [{"ID": 5, **r["crear_archivo"][0]}]
r = F.restaurar({"usuario": ADMIN, "formulario_id": "7", "archivo": ARCH})
chk(r["crear_formulario"] and r["crear_formulario"][0]["Estado"] == "Diligenciado" and r["eliminar_items"][0]["ID"] == 5, "restaura como diligenciado sin archivo")

print("F09 / F10 · Cambiar cliente y fusionar")
r = F.cambiar_cliente({"usuario": ADMIN, "formulario": PDFF, "formularios": TODOS, "clientes": CLIENTES, "plantillas": PLANTILLAS, "destino": "Nuevo Cliente", "nit": "900"})
chk(r["crear_cliente"] and r["formularios_actualizar"][0]["ClienteClave"] == "nuevo_cliente" and r["eventos"][0]["Evento"] == "cliente", "pasa el PDF a un cliente nuevo")
r = F.cambiar_cliente({"usuario": ADMIN, "formulario": PDFF, "formularios": TODOS, "clientes": CLIENTES, "plantillas": PLANTILLAS, "destino": "calderas_demo", "todo_el_formato": True})
chk(not r["crear_cliente"] and r["plantilla_actualizar"] and r["plantilla_actualizar"][0]["ClienteClave"] == "calderas_demo", "todo el formato a un cliente existente, incluida la plantilla")
r = F.cambiar_cliente({"usuario": ADMIN, "formulario": PDFF, "clientes": CLIENTES, "destino": ""})
chk(not r["respuesta"]["ok"], "no deja un formulario sin cliente")
r = F.fusionar({"usuario": ADMIN, "origen": "Aceros Demo", "destino": "CALDERAS DEMO S.A.S.", "clientes": CLIENTES, "formularios": TODOS, "plantillas": PLANTILLAS})
chk(r["eliminar_items"] == [{"lista": "DF_Clientes", "ID": 2}] and r["formularios_actualizar"] and r["plantillas_actualizar"], "fusiona Aceros Demo en CALDERAS DEMO")

print("F08 · Alerta diaria")
viejo = copy.deepcopy(CAMPOS)
for c in viejo:
    if c["VigenciaDias"]:
        c["Actualizado"] = "2026-01-01T00:00:00Z"
r = F.alertas({"campos": viejo, "bloques": BLOQUES, "areas": AREAS, "usuarios": USUARIOS, "formularios": [archivo(30, "x.xlsx")]})
chk(r["campos_actualizar"] and any("sin cliente" in c["asunto"] for c in r["correos"]), f"{len(r['campos_actualizar'])} dato(s) vencidos avisados y aviso de formularios sin cliente")
r2 = F.alertas({"campos": [{**c, "UltimoAviso": F.ahora()} for c in viejo], "bloques": BLOQUES, "areas": AREAS, "usuarios": USUARIOS})
chk(not r2["campos_actualizar"], "no repite el aviso antes de 7 días")

print("F12 · Auditoría automática")
antes = {**CAMPOS[5], "VersionLabel": "1.0"}
despues = {**CAMPOS[5], "Valor": "otro valor", "Editor": {"Email": "jefe@contoso.com", "DisplayName": "Jefe"}, "Modified": "2026-11-17T10:00:00Z", "OrigenPortal": None}
r = F.auditar({"lista": "DF_Campos", "elemento": despues, "versiones": {"value": [antes, {**despues, "VersionLabel": "2.0"}]}, "cuenta_servicio": "svc@contoso.com"})
chk(r["auditar"] and "valor: actualizado" in r["auditoria"][0]["Detalle"] and "otro valor" not in r["auditoria"][0]["Detalle"]
    and (CAMPOS[5]["Valor"] or "§") not in r["auditoria"][0]["Detalle"], "audita el cambio hecho a mano sin copiar el valor anterior ni el nuevo (2.9)")
r = F.auditar({"lista": "DF_Campos", "elemento": {**despues, "Editor": {"Email": "svc@contoso.com"}}, "versiones": [antes], "cuenta_servicio": "svc@contoso.com"})
chk(not r["auditar"], "ignora los cambios de la cuenta de servicio (ya auditados)")
r = F.auditar({"lista": "DF_Campos", "elemento": {**despues, "OrigenPortal": "2026-11-17T09:59:30Z"}, "versiones": [antes]})
chk(not r["auditar"], "ignora los cambios del portal (ya auditados)")

st, r = via_http("noexiste", {})
chk(st == 404 and "rutas" in r, "ruta desconocida responde 404 con la lista de rutas")
print(f"\n{OK} comprobaciones correctas")
