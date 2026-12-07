"""Prueba local del motor con los dos formularios de ejemplo.
Uso: python pruebas.py ../formularios_prueba/FOR-PRV-001_en_blanco.xlsx ../formularios_prueba/FOR-PRV-002_en_blanco.pdf
Deja los archivos diligenciados junto a este script."""
import json, sys, pathlib
import motor

S = json.load(open(pathlib.Path(__file__).with_name("semilla.json"), encoding="utf-8"))
valores = motor.con_automaticos({c["id"]: c["valor"] for c in S["campos"]}, S["campos"])
for ruta in sys.argv[1:]:
    data = pathlib.Path(ruta).read_bytes()
    tipo = motor.detectar_tipo(ruta, data)
    pl = motor.reconocer(S["plantillas"], tipo, data)
    assert pl, f"Formato no reconocido: {ruta}"
    ev = motor.evaluar(pl["campos"], valores)
    print(f"{pathlib.Path(ruta).name}: {pl['nombre']} · {ev['completos']} de {ev['total']} campos · faltan: {', '.join(ev['faltantes']) or 'ninguno'}")
    completos = dict(valores)
    opciones = {c["id"]: c.get("opciones") for c in S["campos"]}
    for k in ev["faltantes"]:  # relleno de prueba para ver el resultado completo
        completos[k] = (opciones.get(k) or ["PRUEBA"])[0]
    salida = pathlib.Path(__file__).with_name(pathlib.Path(ruta).stem + "_diligenciado." + tipo)
    salida.write_bytes(motor.diligenciar(tipo, data, pl, completos))
    print("  →", salida.name)
