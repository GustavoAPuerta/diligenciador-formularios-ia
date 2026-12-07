"""Genera semilla.json: areas, bloques, campos y plantillas (mapeos) de los dos formularios de ejemplo."""
import json, sys

AREAS = [
 ("adm", "Administración"), ("con", "Contabilidad e Impuestos"), ("tes", "Tesorería"),
 ("jur", "Jurídica"), ("car", "Cartera y Facturación"), ("hsq", "HSEQ"),
]
BLOQUES = [  # id, nombre, area
 ("solicitud", "Datos de la solicitud", "adm"), ("general", "Información general", "adm"),
 ("contactos", "Contactos", "adm"), ("rep_legal", "Representante legal", "jur"),
 ("rep_suplente", "Representante legal suplente", "jur"), ("tributaria", "Información tributaria", "con"),
 ("actividad", "Actividad económica", "con"), ("referencias", "Referencias comerciales", "car"),
 ("bancaria", "Información bancaria", "tes"), ("gestion", "Sistemas de gestión", "hsq"),
 ("propiedad", "Propiedad y operación", "adm"), ("facturacion", "Facturación y pagos", "car"),
 ("declaraciones", "Declaraciones y autorizaciones", "jur"),
]
VIG = {"bancaria": 180, "tributaria": 365, "rep_legal": 365, "rep_suplente": 365, "gestion": 365, "referencias": 365}
SN = ["SI", "NO"]
C = []  # key, nombre, bloque, valor, opciones, ambito
def c(b, key, nombre, valor="", op=None, amb="maestro"): C.append((key, nombre, b, valor, op, amb))

c("solicitud", "tipo_solicitud", "Tipo de solicitud", "", ["Creación", "Modificación", "Eliminación"], "formulario")
c("solicitud", "fecha_diligenciamiento", "Fecha de diligenciamiento", "", None, "auto")
g = "general"
c(g, "razon_social", "Nombre o razón social", "INDUSTRIAS EJEMPLO S.A.S."); c(g, "sigla", "Sigla", "IEJ")
c(g, "nit", "NIT", "900123456-7"); c(g, "direccion", "Dirección", "Calle 10 # 20-30 Oficina 401")
c(g, "barrio", "Barrio"); c(g, "ciudad", "Ciudad", "CALI"); c(g, "departamento", "Departamento", "VALLE")
c(g, "telefono_fijo", "Teléfono fijo"); c(g, "celular", "Celular de la empresa")
c(g, "pagina_web", "Página web", "https://www.example.com")
k = "contactos"
c(k, "email_fe", "E-mail de facturación electrónica", "facturacion@example.com")
c(k, "contacto_fe", "Contacto facturación electrónica", "LAURA MARTÍNEZ"); c(k, "cel_fe", "Celular contacto facturación electrónica")
c(k, "email_cartera", "E-mail cartera", "cartera@example.com"); c(k, "contacto_cartera", "Contacto cartera", "ANDRÉS GÓMEZ"); c(k, "cel_cartera", "Celular contacto cartera")
c(k, "email_compras", "E-mail compras", "compras@example.com"); c(k, "contacto_compras", "Contacto compras", "CAMILA RÍOS"); c(k, "cel_compras", "Celular contacto compras")
c(k, "email_almacen", "E-mail almacén", "almacen@example.com"); c(k, "contacto_almacen", "Contacto almacén", "LAURA MARTÍNEZ"); c(k, "cel_almacen", "Celular contacto almacén")
CT = [("CARTERA", "DIANA LÓPEZ", "", "", "cartera@example.com"), ("FACTURACION", "LAURA MARTÍNEZ", "", "", "almacen@example.com"), ("INGENIERO DE VENTAS", "Julián Herrera", "", "3001234567", "ventas@example.com")]
for i, t in enumerate(CT, 1):
    for suf, nom, v in zip(["cargo", "nombre", "tel", "cel", "email"], ["cargo", "nombre", "teléfono/extensión", "celular", "e-mail"], t):
        c(k, f"c{i}_{suf}", f"Contacto {i}: {nom}", v)
r = "rep_legal"
c(r, "rl_nombre", "Nombres y apellidos", "CARLOS ANDRÉS RAMÍREZ PÉREZ"); c(r, "rl_cedula", "Cédula", "1000000001")
c(r, "rl_ciudad_exp", "Ciudad de expedición de la cédula", "BOGOTA"); c(r, "rl_email", "E-mail", "gerencia@example.com")
c(r, "rl_telefono", "Teléfono"); c(r, "rl_celular", "Celular", "3007654321")
r = "rep_suplente"
for suf, nom in [("nombre", "Nombres y apellidos"), ("cedula", "Cédula"), ("email", "E-mail"), ("telefono", "Teléfono"), ("celular", "Celular")]: c(r, "rls_" + suf, nom)
t = "tributaria"
c(t, "regimen", "Régimen", "Común", ["Común", "Simplificado"]); c(t, "tipo_persona", "Tipo de persona", "Jurídica", ["Jurídica", "Natural"])
c(t, "ret_renta", "Retenedor de renta", "SI", SN); c(t, "ret_iva", "Retenedor de IVA", "SI", SN); c(t, "ret_ica", "Retenedor de ICA", "NO", SN)
c(t, "contrib_ica", "Contribuyente de industria y comercio", "SI", SN); c(t, "ica_municipio", "ICA: municipio", "CALI")
c(t, "ica_codigo", "ICA: código de actividad", "4659"); c(t, "ica_tarifa", "ICA: tarifa", "7.7")
c(t, "autoret_resolucion", "Autorretenedor de renta: resolución N°", "00001")
c(t, "fe_recibo_celular", "Recibo de factura electrónica: celular"); c(t, "fe_recibo_nombre", "Recibo de factura electrónica: nombre"); c(t, "fe_recibo_direccion", "Recibo de factura electrónica: dirección")
c("actividad", "actividad_desc", "Descripción de la actividad económica", "COMERCIO AL POR MAYOR DE OTROS TIPOS DE MAQUINARIA Y EQUIPO N.C.P"); c("actividad", "ciiu", "Código CIIU", "4659")
RF = [("TRANSPORTES MODELO S.A.S.", "MARÍA TORRES", "602 000 0001", "contacto@example.org"), ("SUMINISTROS EJEMPLO LTDA", "COMPRAS", "3001112233 / 3004445566", ""), ("LOGÍSTICA DEMO S.A.", "PEDRO SALAZAR", "601 000 0002", "pedro.salazar@example.net")]
for i, t4 in enumerate(RF, 1):
    for suf, nom, v in zip(["empresa", "contacto", "tel", "email"], ["empresa", "contacto", "teléfono", "e-mail"], t4): c("referencias", f"ref{i}_{suf}", f"Referencia {i}: {nom}", v)
b = "bancaria"
c(b, "banco", "Banco", "BANCO EJEMPLO"); c(b, "banco_sucursal", "Sucursal"); c(b, "banco_tipo_cuenta", "Tipo de cuenta", "", ["Ahorros", "Corriente"])
c(b, "banco_cuenta", "Número de cuenta", "000123456789"); c(b, "banco_telefono", "Teléfono del banco"); c(b, "banco_ciudad", "Ciudad del banco", "CALI")
s = "gestion"
c(s, "sg_calidad", "Sistema de gestión de calidad", "", SN); c(s, "sg_sst", "Sistema de seguridad y salud en el trabajo", "SI", SN)
c(s, "sg_sst_pct", "SST: porcentaje de cumplimiento", "100"); c(s, "sg_ambiental", "Sistema de gestión ambiental", "", SN)
c(s, "sg_pesv", "Plan estratégico de seguridad vial", "SI", SN); c(s, "sg_otros", "Otros sistemas de gestión")
p = "propiedad"
c(p, "num_empleados", "Número de empleados", "45"); c(p, "local_tenencia", "Local", "", ["Propio", "Alquilado"])
c(p, "arrendador_nombre", "Nombre del arrendatario"); c(p, "arrendador_tel", "Teléfono del arrendatario"); c(p, "vende_a", "Se le vende a", "", ["Mayoristas", "Minoristas", "Usuario Final"])
f = "facturacion"
c(f, "fact_contacto", "Contacto para la recepción de la facturación"); c(f, "fact_correo", "Correo para recepción de facturación", "facturacion@example.com")
c(f, "fact_dia_max", "Día máximo de facturación"); c(f, "cond_pago", "Condiciones de pago", "Contado", ["Contado", "Crédito"])
d = "declaraciones"
c(d, "autoriza_datos", "Autoriza tratamiento de datos", "SI", SN); c(d, "origen_fondos", "Origen de los fondos", "Comercialización de equipos industriales y servicios de ingeniería")

# ---------- Mapeos ----------
def X(et, bl, celda, campo=None, **kw):
    e = {"e": et, "b": bl, "d": {"c": celda}}
    if campo: e["k"] = campo
    e.update(kw); return e
BX = "Información general"
MX = [
 X("Creación", "Encabezado", "D8", "tipo_solicitud", t="marca", m="Creación"), X("Modificación", "Encabezado", "M8", "tipo_solicitud", t="marca", m="Modificación"),
 X("Eliminación", "Encabezado", "AA8", "tipo_solicitud", t="marca", m="Eliminación"), X("Fecha", "Encabezado", "AH8", "fecha_diligenciamiento", f="fecha"),
 X("Razón social", BX, "F13", "razon_social"), X("NIT / Cédula", BX, "AG13", "nit"), X("Dirección empresa", BX, "C15", "direccion"),
 X("Barrio", BX, "Y15", "barrio"), X("Teléfonos", BX, "AH15", "telefono_fijo"), X("Página web", BX, "C16", "pagina_web"),
 X("Ciudad", BX, "X16", "ciudad"), X("Departamento", BX, "AH16", "departamento"),
]
for fila, suf, et in [(17, "fe", "factura electrónica"), (19, "cartera", "cartera"), (20, "compras", "compras"), (21, "almacen", "almacén")]:
    MX += [X(f"E-mail {et}", BX, f"C{fila}", f"email_{suf}"), X(f"Contacto {et}", BX, f"X{fila}", f"contacto_{suf}"), X(f"Celular o WhatsApp {et}", BX, f"AH{fila}", f"cel_{suf}")]
T = "Información tributaria"
MX += [
 X("Contribuyente ICA: SI", T, "Z24", "contrib_ica", t="marca", m="SI"), X("Contribuyente ICA: NO", T, "AC24", "contrib_ica", t="marca", m="NO"),
 X("Régimen común", T, "B26", "regimen", t="marca", m="Común"), X("Régimen simplificado", T, "B28", "regimen", t="marca", m="Simplificado"),
 X("Empresa jurídica", T, "F26", "tipo_persona", t="marca", m="Jurídica"), X("Empresa natural", T, "F28", "tipo_persona", t="marca", m="Natural"),
 X("Retenedor de renta", T, "J26", "ret_renta", t="marca", m="SI"), X("Retenedor de IVA", T, "J28", "ret_iva", t="marca", m="SI"), X("Retenedor de ICA", T, "J30", "ret_ica", t="marca", m="SI"),
 X("ICA", T, "P26", "contrib_ica", t="marca", m="SI"), X("Municipio", T, "V26", "ica_municipio"), X("Código", T, "P28", "ica_codigo"), X("Tarifa", T, "P30", "ica_tarifa"),
 X("Autorretenedores renta: resolución N°", T, "U31", "autoret_resolucion"),
 X("Recibo factura electrónica: celular", T, "AF26", "fe_recibo_celular"), X("Recibo factura electrónica: nombre", T, "AF28", "fe_recibo_nombre"), X("Recibo factura electrónica: dirección", T, "AF29", "fe_recibo_direccion"),
]
for i, fila in [(1, 36), (2, 38)]:
    R = "Referencias comerciales"
    MX += [X(f"Referencia {i}: empresa", R, f"A{fila}", f"ref{i}_empresa"), X(f"Referencia {i}: teléfono", R, f"P{fila}", f"ref{i}_tel"), X(f"Referencia {i}: e-mail", R, f"AA{fila}", f"ref{i}_email")]
B = "Referencia bancaria"; S = "Sistemas de gestión"; AU = "Autorización de datos personales"
MX += [
 X("Entidad", B, "A44", "banco"), X("Número de cuenta", B, "S44", "banco_cuenta"), X("Teléfono", B, "AF44", "banco_telefono"), X("Ciudad", B, "AK44", "banco_ciudad"),
 X("Gestión de calidad: SI", S, "G47", "sg_calidad", t="marca", m="SI"), X("Gestión de calidad: NO", S, "K47", "sg_calidad", t="marca", m="NO"),
 X("SST: SI", S, "AC47", "sg_sst", t="marca", m="SI"), X("SST: NO", S, "AE47", "sg_sst", t="marca", m="NO"), X("Porcentaje de cumplimiento", S, "AL47", "sg_sst_pct"),
 X("Gestión ambiental: SI", S, "G48", "sg_ambiental", t="marca", m="SI"), X("Gestión ambiental: NO", S, "K48", "sg_ambiental", t="marca", m="NO"),
 X("Seguridad vial: SI", S, "Z48", "sg_pesv", t="marca", m="SI"), X("Seguridad vial: NO", S, "AB48", "sg_pesv", t="marca", m="NO"), X("Otros", S, "A50", "sg_otros"),
 X("Firma del representante legal", "Firma", "A54", t="omitir"),
 X("Fecha recibido: año", "Firma", "AF55", "fecha_diligenciamiento", f="anio"), X("Fecha recibido: mes", "Firma", "AI55", "fecha_diligenciamiento", f="mes"), X("Fecha recibido: día", "Firma", "AL55", "fecha_diligenciamiento", f="dia"),
 X("Espacio exclusivo para CALDERAS DEMO S.A.S.", "Uso del cliente", "E67", t="omitir"),
 X("Nombre", AU, "B91", "rl_nombre"), X("Firma", AU, "B92", t="omitir"), X("Identificación No.", AU, "C93", "rl_cedula"), X("Fecha", AU, "B94", "fecha_diligenciamiento", f="fecha"),
 X("Empresa y correo electrónico", AU, "A95", t="plantilla", p="Empresa  {razon_social}    Correo electrónico {rl_email}"),
]

def P(et, bl, x, y, campo=None, pag=1, s=6, w=None, **kw):
    d = {"p": pag, "x": x, "y": y, "s": s}
    if w: d["w"] = w
    e = {"e": et, "b": bl, "d": d}
    if campo: e["k"] = campo
    e.update(kw); return e
G = "I. Información general"; FK = "fecha_diligenciamiento"
MP = [
 P("Fecha de solicitud: día", "Encabezado", 113, 701.8, FK, s=7, f="dia"), P("Fecha de solicitud: mes", "Encabezado", 153, 701.8, FK, s=7, f="mes"), P("Fecha de solicitud: año", "Encabezado", 196, 701.8, FK, s=7, f="anio"),
 P("Nombre o razón social", G, 30, 671.2, "razon_social", s=7, w=195), P("Sigla", G, 233, 672.5, "sigla", s=7, w=110), P("Cédula / NIT", G, 351, 671.2, "nit", s=7, w=62),
 P("Ciudad", G, 418, 671.2, "ciudad", s=7, w=72), P("Departamento", G, 496, 672.5, "departamento", s=7, w=82),
 P("Dirección", G, 28, 652, "direccion", w=120), P("Teléfono fijo", G, 153, 652, "telefono_fijo", w=62), P("Celular", G, 220, 652, "celular", w=95),
 P("E-mail para envío de facturación electrónica", G, 320, 651, "email_fe", w=150), P("Página web", G, 474, 651, "pagina_web", w=110),
]
for bl, pre, y in [("II. Representante legal", "rl", 620.6), ("III. Representante legal suplente", "rls", 588.5)]:
    MP += [P("Nombres y apellidos", bl, 28, y, pre + "_nombre", w=122), P("Cédula", bl, 156, y, pre + "_cedula", w=78), P("E-mail", bl, 239, y, pre + "_email", w=136),
           P("Teléfono", bl, 381, y, pre + "_telefono", w=56), P("Celular", bl, 441, y, pre + "_celular", w=68)]
for i, y in [(1, 554.6), (2, 543.3), (3, 532.4)]:
    bl = "IV. Información de contactos"
    MP += [P(f"Contacto {i}: cargo", bl, 29, y, f"c{i}_cargo", w=98), P(f"Contacto {i}: nombre", bl, 134, y, f"c{i}_nombre", w=150), P(f"Contacto {i}: teléfono/extensión", bl, 290, y, f"c{i}_tel", w=86),
           P(f"Contacto {i}: celular", bl, 382, y, f"c{i}_cel", w=72), P(f"Contacto {i}: e-mail", bl, 458, y, f"c{i}_email", w=120)]
MP += [P("Descripción de la actividad económica", "V. Actividad económica", 137, 436.6, "actividad_desc", w=390), P("Código CIIU", "V. Actividad económica", 538.3, 436.6, "ciiu", f="espaciado", paso=9.3)]
for i, y in [(1, 405.8), (2, 394.2), (3, 383)]:
    bl = "VI. Referencias comerciales"
    MP += [P(f"Referencia {i}: empresa", bl, 33, y, f"ref{i}_empresa", w=235), P(f"Referencia {i}: contacto", bl, 276, y, f"ref{i}_contacto", w=175), P(f"Referencia {i}: teléfono", bl, 459, y, f"ref{i}_tel", w=118)]
B7 = "VII. Información bancaria"; B8 = "VIII. Propiedad"; BF = "X. Información para facturación"; BD = "XII. Declaración de origen de fondos"
MP += [
 P("Nombre del banco", B7, 32, 358.2, "banco", w=195), P("Sucursal", B7, 238, 358.2, "banco_sucursal", w=95),
 P("Cuenta de ahorros", B7, 394, 366, "banco_tipo_cuenta", t="marca", m="Ahorros"), P("Cuenta corriente", B7, 394, 358.4, "banco_tipo_cuenta", t="marca", m="Corriente"),
 P("Número de cuenta", B7, 415, 358.2, "banco_cuenta", w=160),
 P("Local propio", B8, 226, 340.5, "local_tenencia", t="marca", m="Propio"), P("Local alquilado", B8, 322, 340.5, "local_tenencia", t="marca", m="Alquilado"),
 P("Nombre del arrendatario", B8, 415, 340.5, "arrendador_nombre", w=160), P("Teléfono del arrendatario", B8, 415, 331, "arrendador_tel", w=160),
 P("Número de empleados", B8, 110, 321, "num_empleados", w=38),
 P("Se le vende a: mayoristas", B8, 295, 321, "vende_a", t="marca", m="Mayoristas"), P("Se le vende a: minoristas", B8, 295, 311.4, "vende_a", t="marca", m="Minoristas"), P("Se le vende a: usuario final", B8, 295, 301.8, "vende_a", t="marca", m="Usuario Final"),
 P("Contacto para la recepción de la facturación", BF, 132, 268, "fact_contacto", w=170), P("Correo para recepción de facturación", BF, 132, 248.2, "fact_correo", w=170),
 P("Día máximo de facturación", BF, 447, 272.5, "fact_dia_max", w=24),
 P("Condiciones de pago: contado", BF, 447.5, 252.8, "cond_pago", t="marca", m="Contado"), P("Condiciones de pago: crédito", BF, 447.5, 235.2, "cond_pago", t="marca", m="Crédito"),
 P("Cupo asignado", BF, 132, 232, t="omitir"),
 P("Autoriza tratamiento de datos: SI", "XI. Autorización tratamiento de datos", 207, 137, "autoriza_datos", t="marca", m="SI"), P("Autoriza tratamiento de datos: NO", "XI. Autorización tratamiento de datos", 286, 137, "autoriza_datos", t="marca", m="NO"),
 P("Yo (representante legal)", BD, 36, 108.2, "rl_nombre", w=88), P("con CC", BD, 152, 108.2, "rl_cedula", w=40), P("de (ciudad de expedición)", BD, 207, 108.2, "rl_ciudad_exp", w=38),
 P("Representante legal de", BD, 380, 108.2, "razon_social", w=128), P("NIT", BD, 27, 100.6, "nit", w=66), P("Fuentes de los recursos", BD, 240, 86.2, "origen_fondos", w=330),
 P("Firma y huella del representante legal", "XIII. Firma y huella", 266, 730, pag=2, t="omitir"),
]

CLIENTES = [
 {"id": "calderas_demo", "nombre": "CALDERAS DEMO S.A.S.", "nit": "901111111-1"},
 {"id": "aceros_demo", "nombre": "Aceros Demo", "nit": ""},
]
PLANTILLAS = [
 {"id": "calderas_demo_for_prv_001", "cliente": "calderas_demo", "nombre": "CALDERAS DEMO · Inscripción y actualización de proveedores (FOR-PRV-001)", "tipo": "xlsx", "firma": ["FOR-PRV-001", "INSCRIPCIÓN Y ACTUALIZACIÓN DE PROVEEDORES"], "hoja": "FORMATO  INSCRIPCION PROVEEDOR", "campos": MX},
 {"id": "aceros_demo_for_prv_002", "cliente": "aceros_demo", "nombre": "Aceros Demo · Creación de clientes y proveedores (FOR PRV 002)", "tipo": "pdf", "firma": ["FOR PRV 002", "Creación de Clientes y Proveedores"], "campos": MP},
]
semilla = {
 "areas": [{"id": i, "nombre": n, "responsable": "", "email": ""} for i, n in AREAS],
 "bloques": [{"id": i, "nombre": n, "area": a, "orden": o} for o, (i, n, a) in enumerate(BLOQUES, 1)],
 "campos": [dict({"id": k, "nombre": n, "bloque": b, "valor": v, "ambito": amb, "vigenciaDias": VIG.get(b, 0)}, **({"opciones": op} if op else {})) for k, n, b, v, op, amb in C],
 "clientes": CLIENTES,
 "plantillas": PLANTILLAS,
}
import motor as _m
for _c in semilla["campos"]:
    _c["tipo"] = _m.tipo_de(_c)
if __name__ == "__main__":
    json.dump(semilla, open(sys.argv[1] if len(sys.argv) > 1 else "semilla.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(C), "campos;", len(MX), "xlsx;", len(MP), "pdf")
