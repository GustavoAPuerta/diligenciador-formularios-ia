# Seguridad, privacidad e IA responsable

Resumen del análisis de cumplimiento de la versión 2.8 del Diligenciador de formularios. El análisis completo, las plantillas legales y la guía de controles de producción forman parte del producto privado.

## Marco de referencia

- **Colombia:** Ley 1581 de 2012 y Decreto 1377 de 2013 (protección de datos personales), Circular Externa 002 de 2024 de la SIC (tratamiento de datos personales en sistemas de IA), Ley 527 de 1999 (mensajes de datos), Ley 1273 de 2009 (delitos informáticos).
- **Internacional:** artículo 50 del Reglamento (UE) 2024/1689 de IA (informar que se interactúa con IA), ISO/IEC 27001:2022, ISO/IEC 42001:2023, NIST AI RMF 1.0, OWASP Top 10 para aplicaciones con LLM (2025).

## Clasificación del sistema de IA

La IA lee la estructura de los formatos nuevos y orquesta la conversación del agente. No decide sobre personas, no las perfila y no genera los valores de los formularios. Es un sistema de **riesgo limitado** con obligación de transparencia y con supervisión humana en los dos puntos donde un error podría tener efectos.

## Controles

| Frente | Controles |
|---|---|
| Ética y transparencia | Aviso de uso de IA registrado; la IA nunca recibe los valores del catálogo (minimización); revisión humana obligatoria de cada lectura nueva; confirmación expresa de las declaraciones en nombre de la empresa; procedencia de cada dato al descargar |
| Trazabilidad | Huella SHA-256 de cada archivo entregado y verificador; historial con quién revisó, quién confirmó y con qué modelo se leyó; auditoría de solo agregar (SharePoint) o con cadena de huellas y sellos mensuales en la que nadie puede alterar los eventos de otra persona y los borrados o cambios en los propios se detectan hasta el último sello (Claude) |
| Privacidad | Consulta, informe y supresión de los datos de un titular (la auditoría guarda una huella de la consulta, nunca el dato); plazos de conservación y depuración automática de borradores y exportaciones |
| Seguridad | Límites de tamaño y estructura de archivos (bombas zip, PDF enormes o protegidos); errores con referencia y sin detalles internos; dependencias fijas sin vulnerabilidades conocidas (pip-audit, npm audit); CSP estricta y sin servidores de terceros en el portal; ruta de IA con tokens de Entra ID validados (firma, emisor, audiencia, permiso) y límite de uso; defensa contra inyección de instrucciones; agencia de la IA acotada (las acciones sensibles se confirman con un clic de la persona) |

## Verificación

- `motor/test_flujos_api.py`: 54 comprobaciones del ciclo de los flujos.
- `motor/test_seguridad.py`: 45 comprobaciones de los controles de seguridad, IA responsable y trazabilidad.
- En el producto privado, además: 26 comprobaciones de navegador de la aplicación con la política de seguridad del portal.
