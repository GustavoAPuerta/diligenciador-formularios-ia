# Diligenciador de formularios con IA

**Automatiza el diligenciamiento de los formularios de inscripción de proveedores que envían los clientes en Excel o PDF.** Funciona dentro de Microsoft 365 (Copilot Studio, Power Automate, SharePoint y Azure Functions) y también como aplicación en Claude.

> **Vitrina de portafolio.** El producto completo (portal web, agente, flujos y kit de instalación) es privado. Aquí están el problema, la solución, la arquitectura, capturas y el motor en Python con sus pruebas. **Todos los datos son inventados.**

*English summary: an AI-assisted tool that fills in supplier-registration forms (Excel/PDF) that each customer sends in its own layout. It recognizes the form, pre-fills what the company already knows, asks each department only for what is missing, validates every value and returns the customer's original file filled in. Built on Microsoft 365 (Copilot Studio agent, Power Automate, SharePoint, Azure Functions in Python) with a twin edition running in Claude. Version 2.8 adds responsible-AI and compliance controls: the AI never sees or invents company data, AI readings need human review, legal declarations need explicit confirmation, every delivered file gets a SHA-256 fingerprint, and the audit trail is tamper-evident. This repository shows the architecture, screenshots and the tested Python engine; the full product is private.*

---

## El problema

Cada cliente pide sus propios formularios de proveedor, cada uno con un diseño distinto. Diligenciar uno toma **cerca de 3,6 horas** de trabajo de varias personas:

- revisar qué pide el formulario;
- buscar y digitar datos que la empresa ya tiene;
- pedir a cada área lo que falta y hacer seguimiento por correo;
- consolidar y corregir.

## La solución

![Flujo de trabajo hoy y con el Diligenciador](docs/flujo_de_trabajo.png)

1. **Reconoce el formato** del cliente. Si es nuevo, la IA lo lee una sola vez y crea el mapeo de campos; desde ahí se reconoce por código.
2. **Completa lo que la empresa ya sabe**, desde un catálogo de datos por área (con fechas de vigencia) y una memoria por cliente. En las pruebas quedó completo entre el 67 % y el 72 % de cada formulario apenas se cargó.
3. **Avisa a cada área solo lo suyo.** Cada área completa sus datos en una tarjeta de Teams o en el portal, con validación por tipo de dato (teléfono, correo, fecha).
4. **Diligencia el formato original** (Excel o PDF) y deja historial, auditoría de cambios y métricas de tiempos por etapa, área y cliente.

**Resultado esperado:** con los tiempos de referencia, cada formulario pasa de ≈ 3,6 a ≈ 0,6 horas (**83 % menos**). Con 40 formularios al mes se liberan unas **119 horas**.

## Capturas

| | |
|---|---|
| ![Inicio](docs/capturas/1_inicio.png) **Inicio:** formularios agrupados por cliente, con su avance y estado. | ![Informe de campos](docs/capturas/2_informe.png) **Informe de campos:** qué se trajo del catálogo y qué falta, por área. |
| ![Completar campos](docs/capturas/3_completar.png) **Completar:** validación mientras se escribe (el teléfono solo acepta números). | ![Datos de la empresa](docs/capturas/4_datos.png) **Datos de la empresa:** catálogo por bloque y área, con vigencias. |

![Formato en blanco y diligenciado](docs/capturas/5_formulario_antes_despues.png)

## Seguridad, privacidad e IA responsable (versión 2.9)

Pensado para venderse a empresas, el producto pasó por un análisis de cumplimiento legal (Ley 1581 de 2012, Decreto 1377 de 2013, Ley 1266 de 2008 y circulares de la SIC sobre IA, transferencia de tecnología y transferencias internacionales), de transparencia (artículo 50 del reglamento europeo de IA), de trazabilidad y de seguridad (ISO/IEC 27001, OWASP para aplicaciones con LLM), y por una revisión de habeas data frente a Colombia y otros países (RGPD, Brasil, México, Perú, Chile y Ecuador). Resumen en [`docs/seguridad_y_privacidad.md`](docs/seguridad_y_privacidad.md).

| | |
|---|---|
| ![Confirmación de declaraciones](docs/capturas/6_declaraciones.png) **Supervisión humana:** las declaraciones en nombre de la empresa (origen de fondos, autorizaciones) solo pasan a la versión final si una persona las confirma; queda registrado quién. | ![Auditoría con verificación de integridad](docs/capturas/7_auditoria.png) **Trazabilidad:** auditoría con cadena de huellas SHA-256 y verificador que comprueba si un archivo es exactamente el que entregó la herramienta. |

- **La IA no recibe ni inventa los datos:** solo ubica las casillas de los formatos nuevos; sus lecturas las revisa un administrador antes de una versión final, y solo los administradores pueden crear formatos o marcarlos como revisados. El documento se trata como dato, no como instrucciones (defensa contra inyección de instrucciones).
- **Calidad de la IA medida, sin experimentar con usuarios:** cada revisión mide la exactitud de la lectura de la IA (qué tanto dejó igual el administrador) y la herramienta muestra la mediana. Antes de cambiar de modelo o de prompt se compara contra formatos de referencia. No se usa A/B testing: los controles de cumplimiento son iguales para todos y el volumen de un cliente no da para un experimento.
- **Transparencia:** aviso de uso de IA y de privacidad al primer ingreso, con el responsable, la finalidad, los encargados y los derechos del titular, y con registro de su aceptación ([captura](docs/capturas/8_aviso_ia.png)).
- **Habeas data (2.9):** aviso de privacidad con el contenido que exige la ley; registro de las solicitudes de los titulares con los plazos legales calculados en días hábiles de Colombia (festivos incluidos), prórroga y la leyenda «reclamo en trámite», que se revisa antes de enviar un formulario; informe para el titular; supresión; datos sensibles y de menores excluidos por diseño; y una auditoría que registra qué pasó con cada dato sin copiarlo ([captura del registro de solicitudes](docs/capturas/9_solicitudes.png)).
- **Seguridad:** límites de archivos (incluidas «bombas zip»), errores sin detalles internos, dependencias sin vulnerabilidades conocidas, política de seguridad de contenido estricta y tokens de Entra ID en la ruta de IA.

## Arquitectura

![Arquitectura en Microsoft 365](docs/arquitectura.png)

| | Edición Microsoft 365 | Edición Claude |
|---|---|---|
| Interfaz | Portal web (Azure Static Web Apps) y agente en Teams / Microsoft 365 Copilot | Artefacto de Claude (la misma aplicación web) |
| Lógica | Motor en Python 3.11 (Azure Functions) y 21 flujos de Power Automate | JavaScript en el navegador |
| Datos | 10 listas y 2 bibliotecas de SharePoint | Almacenamiento del artefacto |
| IA | Prompt de Copilot Studio; Azure OpenAI opcional | Claude |
| Identidad | Microsoft Entra ID | Cuenta de Claude |

## Decisiones de diseño

- **La IA solo donde aporta.** Lee los formatos nuevos y orquesta la conversación. Reconocer, cruzar, validar y escribir lo hace código determinista: es más barato, auditable y repetible.
- **Flujos delgados, motor probado.** La lógica de negocio vive en el motor: 22 rutas de API, cubiertas por 56 comprobaciones automáticas, más 69 de seguridad, IA responsable y habeas data. Los flujos solo leen SharePoint, llaman al motor y guardan el resultado. Por eso se pueden construir con recetas de copiar y pegar.
- **Una aplicación, dos plataformas.** La misma interfaz corre en Claude y en Microsoft 365; un adaptador traduce el almacenamiento a Microsoft Graph, Entra ID y Outlook.
- **Los datos no salen del cliente.** Todo se instala en su tenant de Microsoft 365 y su suscripción de Azure.
- **Validación en dos capas** (pantalla y servidor) y **auditoría** de los cambios hechos a mano en SharePoint, sin copiar los datos personales.
- **Instalable por un equipo de TI sin experiencia previa:** guía paso a paso de 61 páginas (incluye los controles de producción), scripts para Azure Cloud Shell, 29 pruebas de punta a punta y acta de instalación.

## Qué hay en este repositorio

| Ruta | Contenido |
|---|---|
| `motor/motor.py` | Lectura de Excel y PDF, reconocimiento de formatos, evaluación de faltantes, validación por tipo y diligenciamiento del archivo original |
| `motor/flujos_api.py` | API para los flujos: una ruta por operación con toda la lógica de negocio (rol, área, memoria por cliente, historial, escrituras) |
| `motor/function_app.py` | API REST en Azure Functions |
| `motor/seguridad.py` | Límites de archivos, errores sin detalles internos, huella SHA-256, detección de declaraciones y de datos sensibles, y validación de tokens de Entra ID |
| `motor/test_flujos_api.py` | 56 comprobaciones del ciclo completo con datos en el formato exacto del conector de SharePoint |
| `motor/test_seguridad.py` | 69 comprobaciones de seguridad, IA responsable, trazabilidad y habeas data |
| `motor/semilla.*` | Catálogo y mapeos de ejemplo (empresa y clientes ficticios) |
| `formularios_prueba/` | Dos formatos de ejemplo ficticios, en Excel y en PDF |

## Probarlo

```bash
cd motor
pip install -r requirements.txt
python test_flujos_api.py      # 56 comprobaciones correctas
python test_seguridad.py       # 69 comprobaciones correctas
python pruebas.py ../formularios_prueba/FOR-PRV-001_en_blanco.xlsx ../formularios_prueba/FOR-PRV-002_en_blanco.pdf
```

`pruebas.py` reconoce los dos formatos (39 de 54 y 42 de 63 campos completos al cargar) y deja junto al script los archivos diligenciados.

## Tecnologías

Python 3.11 (pypdf, pdfplumber, reportlab, PyJWT) · Azure Functions · Microsoft Copilot Studio (Power Fx, tarjetas adaptables) · Power Automate · SharePoint y Microsoft Graph · Microsoft Entra ID y MSAL.js · Azure Static Web Apps · HTML, CSS y JavaScript · PowerShell (PnP) · Claude

## Autor

**Gustavo Adolfo Puerta Villamarín** · Technical Product Owner · Ciencia de Datos e IA · [LinkedIn](https://www.linkedin.com/in/gustavopuerta) · [GitHub](https://github.com/GustavoAPuerta)

Hice el producto de punta a punta: entendimiento del proceso con el área financiera, diseño funcional y de arquitectura, desarrollo (motor, portal, agente y flujos), pruebas, documentación de instalación y modelo de entrega.

## Licencia

Código publicado solo para consulta. Todos los derechos reservados: ver [LICENSE](LICENSE). Componentes de terceros: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Reporte de vulnerabilidades: [SECURITY.md](SECURITY.md).
