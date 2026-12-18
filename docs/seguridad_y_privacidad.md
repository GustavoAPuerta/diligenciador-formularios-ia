# Seguridad, privacidad e IA responsable

Resumen del análisis de cumplimiento de las versiones 2.8, 2.8.1 y 2.9 del Diligenciador de formularios. El análisis completo, las plantillas legales y la guía de controles de producción forman parte del producto privado.

## Marco de referencia

- **Colombia:** Ley 1581 de 2012 y Decreto 1377 de 2013 (protección de datos personales), Ley 1266 de 2008 (habeas data financiero), Decreto 886 de 2014 (Registro Nacional de Bases de Datos), Circulares Externas de la SIC 002 de 2024 (datos personales en sistemas de IA), 002 de 2025 (adquisición de tecnología que trata datos personales) y 003 de 2025 (cláusulas modelo para transferencias internacionales), Ley 527 de 1999 (mensajes de datos), Ley 1273 de 2009 (delitos informáticos).
- **Internacional:** artículos 4 y 50 del Reglamento (UE) 2024/1689 de IA, RGPD, LGPD de Brasil, ley mexicana de 2025, reglamento peruano de 2025, Ley 21.719 de Chile (vigente desde el 15 de octubre de 2027), LOPDP de Ecuador, ISO/IEC 27001:2022, ISO/IEC 42001:2023, NIST AI RMF 1.0, OWASP Top 10 para aplicaciones con LLM (2025).

## Clasificación del sistema de IA

La IA lee la estructura de los formatos nuevos y orquesta la conversación del agente. No decide sobre personas, no las perfila y no genera los valores de los formularios. Es un sistema de **riesgo limitado** con obligación de transparencia y con supervisión humana en los dos puntos donde un error podría tener efectos.

## Controles

| Frente | Controles |
|---|---|
| Ética y transparencia | Aviso de uso de IA registrado; la IA nunca recibe los valores del catálogo (minimización); revisión humana obligatoria de cada lectura nueva, que solo pueden crear y aprobar los administradores; exactitud de cada lectura medida al revisarla; confirmación expresa de las declaraciones en nombre de la empresa; procedencia de cada dato al descargar |
| Trazabilidad | Huella SHA-256 de cada archivo entregado y verificador; historial con quién revisó, quién confirmó y con qué modelo se leyó; auditoría de solo agregar (SharePoint) o con cadena de huellas y sellos mensuales en la que nadie puede alterar los eventos de otra persona y los borrados o cambios en los propios se detectan hasta el último sello (Claude) |
| Privacidad (habeas data) | Aviso de privacidad con el contenido mínimo legal (responsable, finalidad, encargados, datos sensibles, derechos); registro de solicitudes de los titulares con plazos legales en días hábiles de Colombia (consultas 10 + 5, reclamos 15 + 8, leyenda «reclamo en trámite» en 2 días) y alertas; los datos con reclamo en trámite se revisan antes de la versión final; informe para el titular y supresión (la auditoría guarda una huella de la consulta, nunca el dato); datos sensibles y de menores excluidos por diseño; auditoría que registra qué pasó con cada valor sin copiarlo; autorizaciones de consulta en centrales de riesgo con confirmación expresa; plazos de conservación y depuración automática |
| Seguridad | Límites de tamaño y estructura de archivos (bombas zip, PDF enormes o protegidos); errores con referencia y sin detalles internos; dependencias fijas sin vulnerabilidades conocidas (pip-audit, npm audit); CSP estricta y sin servidores de terceros en el portal; ruta de IA con tokens de Entra ID validados (firma, emisor, audiencia, permiso) y límite de uso; defensa contra inyección de instrucciones; agencia de la IA acotada (las acciones sensibles se confirman con un clic de la persona) |

## Verificación

- `motor/test_flujos_api.py`: 56 comprobaciones del ciclo de los flujos.
- `motor/test_seguridad.py`: 69 comprobaciones de los controles de seguridad, IA responsable, trazabilidad y habeas data.
- En el producto privado, además: 48 comprobaciones de navegador de la aplicación con la política de seguridad del portal, 44 del script de SharePoint con un SharePoint simulado, 12 de la medida de exactitud de las lecturas y 12 de las reglas de privacidad compartidas (misma detección de datos sensibles en la aplicación y en el motor, y plazos con los festivos de Colombia).

## Evaluación de la IA (sin A/B testing)

La calidad de la lectura se mide sin experimentos con usuarios. Cada revisión de un administrador deja la exactitud de esa lectura (cuánto quedó igual). Antes de cambiar de modelo o de prompt se hace una evaluación fuera de línea con formatos de referencia y un umbral de aceptación. El impacto en el negocio se mide con una línea base en el piloto, antes y después. No se usa A/B testing por tres razones: los controles de cumplimiento deben ser iguales para todos, el volumen de un cliente no alcanza para un experimento confiable y los formularios llegan a terceros.
