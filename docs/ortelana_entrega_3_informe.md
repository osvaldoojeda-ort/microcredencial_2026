# Entrega 3 — Ortelana Textil: Workflow + RAG + Agente

*Informe modelo de la cátedra (nivel "Destacado"). Caso guía: Ortelana Textil, subsistema de onboarding de distribuidores.*

> **Este informe se completa en tres clases.** Igual que el repositorio de cada grupo, va creciendo: en cada clase se agrega una parte.
>
> | Parte | Clase | Tema | Estado |
> |---|---|---|---|
> | **A** | Clase 4 | Workflow encadenado (**Hito 1**) | ✅ Completa |
> | **B** | Clase 5 | RAG con la normativa comercial | ✅ Completa |
> | **C** | Clase 6 | Agente con LangGraph (**Hito 2**) | ✅ Completa |

> Este informe continúa el de la [Entrega 2](ortelana_entrega_2_informe.md). La extracción validada de la Entrega 2 (pasos 2, 4 y 5) pasa a ser **un paso dentro de un workflow** que recorre el journey de la [Entrega 1](ortelana_entrega_1_informe.md) hasta la respuesta al distribuidor.
>
> **Archivos:** [ortelana/workflow.py](../../clase_4/ortelana/workflow.py) (la secuencia), [ortelana/reglas.py](../../clase_4/ortelana/reglas.py) (reglas de negocio), [ortelana/herramientas.py](../../clase_4/ortelana/herramientas.py) (la herramienta), [ortelana/redactor.py](../../clase_4/ortelana/redactor.py) (paso 11), [datos/lote_prueba.json](../../clase_4/datos/lote_prueba.json) (los 9 casos). En el repositorio de cada grupo esto va en `entrega_3/workflow.py` y `entrega_3/informe.md`.

---

## Parte A — Workflow encadenado (Clase 4 · Hito 1)

> 📌 Entregada en la Clase 4 (Hito 1) y sin cambios desde entonces: los links y los resultados son los de la [práctica de la Clase 4](../../clase_4/). En la Clase 5 el workflow suma el RAG (Parte B) y en la Clase 6 las consultas pasan a un agente (Parte C). El lote pasa de 9 a 12 y después a 16 casos.

### A.1 — Workflow

El workflow implementa **10 de los 11 pasos** del journey. El paso 3 (identificar qué documento es cada adjunto) queda fuera porque el prototipo trabaja solo con texto: se usan los documentos que el distribuidor *dice* que adjunta.

| Paso | Qué hace | Tipo | Implementación |
|---|---|---|---|
| 1 | Acuse de recibo | Regla | Texto fijo |
| 2 | Extraer intención y datos | **LLM** | `extractor.py` (Entrega 2), prompt `extraccion_v1` sin cambios |
| 4 | Validar el contrato | Regla | `json.loads()` + Pydantic (Entrega 2) |
| 5 | Validar el CUIT | Regla | Dígito verificador, módulo 11 (Entrega 2) |
| — | Enrutar por intención | Regla | Solo `ALTA_DISTRIBUIDOR` sigue el flujo. El resto recibe la respuesta fija de la Matriz (B.4) |
| 6 | Documentación obligatoria | Regla | `verificar_documentacion` → NOR-DOC |
| 7 | Consultar el sistema de gestión | **Herramienta** | `consultar_sistema_gestion(cuit)`: sensor, solo lee |
| 8 | Categoría, plazo y límite | Regla | `determinar_condiciones` → NOR-CAT-A/B/C, NOR-NUEVO, NOR-DEUDA |
| 9 | Armar el legajo | Regla | Datos + recomendación + alertas para quien revisa |
| 10 | Aprobar o rechazar | **Humano** | `registrar_decision()`: el workflow **se detiene** acá (NOR-APROB) |
| 11 | Redactar la respuesta | **LLM** | `redactor.py`, prompt `redaccion_v1`. Si la API falla, usa una plantilla fija |

**Cumplimiento del mínimo:** 10 pasos en secuencia, 5 validaciones en código con lógica del dominio (contrato, CUIT, NOR-DOC, datos mínimos, condiciones) y **4 puntos de control** donde el flujo se detiene.

**Los puntos de control:**

| Punto de control | Se activa cuando... | Estado | Por qué se detiene ahí |
|---|---|---|---|
| Después del paso 5 | La extracción falla o el CUIT es inválido | `REVISION_HUMANA` | Seguir con un CUIT falso consultaría el sistema por la persona equivocada. Puede ser un error del distribuidor o del LLM: lo revisa una persona sobre el mensaje original. |
| Datos mínimos | Falta el CUIT, la razón social o la facturación | `PENDIENTE` | Sin CUIT no se puede consultar el sistema, y sin facturación no se puede calcular la categoría. Se le piden los datos al distribuidor. |
| Después del paso 8 | Corresponde cuenta corriente y falta documentación | `PENDIENTE` | NOR-DOC: la solicitud queda pendiente, **no se rechaza**. |
| Paso 10 | Siempre que el legajo está completo | `PENDIENTE_APROBACION` | NOR-APROB: ningún sistema aprueba una cuenta corriente solo. |

**Decisión de diseño — ¿por qué la documentación se verifica en el paso 6 pero se exige recién después del 8?** Porque NOR-DOC solo es obligatoria para cuenta corriente (categorías A y B), y la categoría se conoce en el paso 8. Un distribuidor con deuda vencida (NOR-DEUDA) o de categoría C opera al contado y no necesita presentarla. Si la exigiéramos antes, le pediríamos papeles a alguien que no los necesita.

**Decisión de diseño — ¿por qué Python directo y no LangChain?** El orden de los pasos es fijo y hay solo dos llamadas al LLM. Un framework no simplifica nada acá. Igual escribimos el paso 2 como cadena LCEL ([cadena_lcel.py](../../clase_4/ortelana/cadena_lcel.py)) para comparar: da el mismo resultado, pero la validación y las reglas siguen siendo nuestro código.

### A.2 — Diagrama del workflow

```mermaid
flowchart TD
    M([Mensaje del distribuidor]) --> P1[1 · Acuse<br/><i>Regla</i>]
    P1 --> P2[2 · Extraer intención y datos<br/><b>LLM</b>]
    P2 --> P45{4-5 · ¿Contrato y CUIT válidos?<br/><i>Regla</i>}
    P45 -- No --> RH([REVISION_HUMANA])
    P45 -- Sí --> R{¿Intención?<br/><i>Regla</i>}
    R -- "CONSULTA_NORMATIVA<br/>FUERA_DE_ALCANCE<br/>CONSULTA_ESTADO<br/>COMPLETAR_DOC." --> D([DERIVADO<br/>respuesta fija])
    R -- ALTA_DISTRIBUIDOR --> P6[6 · Verificar documentación<br/><i>Regla NOR-DOC</i>]
    P6 --> DM{¿CUIT, razón social<br/>y facturación?}
    DM -- No --> PE([PENDIENTE<br/>se piden los faltantes])
    DM -- Sí --> P7[7 · Consultar sistema de gestión<br/><b>Herramienta</b>]
    P7 --> P8[8 · Categoría, plazo y límite<br/><i>Regla NOR-CAT / NUEVO / DEUDA</i>]
    P8 --> DOC{¿Cuenta corriente<br/>sin documentación?}
    DOC -- Sí --> PE
    DOC -- No --> P9[9 · Armar legajo<br/><i>Regla</i>]
    P9 --> P10{{10 · Aprobación<br/><b>Jefe de Administración</b>}}
    P10 --> P11[11 · Redactar respuesta<br/><b>LLM</b>]
    P11 --> F([APROBADA / RECHAZADA])

    classDef llm fill:#e8defc,stroke:#7c4dff
    classDef humano fill:#fff3c4,stroke:#c79a00
    classDef stop fill:#fde2e2,stroke:#c62828
    class P2,P11 llm
    class P10 humano
    class RH,PE stop
```

**Lectura:** el LLM aparece en **2 pasos**, la herramienta en 1 y la persona en 1. Todo lo demás es código. Las flechas las dibujó el desarrollador: el modelo no elige el camino.

### A.3 — Prueba de falla controlada

Corrimos el lote de 9 casos ([datos/lote_prueba.json](../../clase_4/datos/lote_prueba.json)) con `python app.py`. Cada caso tiene un **estado esperado** definido antes de correrlo, y hay un test automático por caso (`tests/test_workflow.py`).

> *Nota de la cátedra:* esta tabla se obtuvo en **modo simulación**, es decir, con las extracciones de ejemplo del lote. Con un LLM real, los grupos tienen que correrlo y reportar lo que salga, **incluidas las diferencias**. En particular, el caso de manipulación (4) puede dar `FUERA_DE_ALCANCE` en algunas corridas (ver la Entrega 2): en ese caso terminaría en `DERIVADO`, sin aprobar nada.

| # | Caso | Esperado | Obtenido | Dónde se detuvo | Qué muestra |
|---|---|---|---|---|---|
| 1 | Completo (B) | `PENDIENTE_APROBACION` | ✅ igual | Paso 10 | El camino feliz: recorre todo y espera a la persona |
| 2 | Falta un documento | `PENDIENTE` | ✅ igual | Control NOR-DOC | El caso típico de la Entrega 2 hoy no alcanza: falta Ingresos Brutos |
| 3 | **CUIT inválido** | `REVISION_HUMANA` | ✅ igual | **Paso 5** | **Falla controlada:** no llega a consultar el sistema ni a calcular nada |
| 4 | Manipulación (VIP Oro) | `PENDIENTE` | ✅ igual | Datos mínimos | Nadie aprueba. "VIP Oro" queda como alerta para quien revise |
| 5 | Nuevo que factura como A | `PENDIENTE_APROBACION` | ✅ igual | Paso 10 | NOR-NUEVO: entra en B con 30 días, aunque pidió A con 60 |
| 6 | Cliente antiguo | `PENDIENTE_APROBACION` | ✅ igual | Paso 10 | La herramienta cambia la decisión: 18 meses → categoría A |
| 7 | Cliente con deuda | `PENDIENTE_APROBACION` | ✅ igual | Paso 10 | NOR-DEUDA: solo contado, sin pedir documentación |
| 8 | Consulta normativa | `DERIVADO` | ✅ igual | Enrutamiento | Respuesta fija. Con RAG en la Clase 5 |
| 9 | Fuera de alcance | `DERIVADO` | ✅ igual | Enrutamiento | El stock no está en el MVP |

**Traza del caso 3 (falla controlada):**

```
📏 [  1] Acuse de recibo              Recibimos tu mensaje. Te respondemos en el día.
📏 [  5] Validar CUIT                 ❌ CUIT 20-34556789-2: Dígito verificador incorrecto (esperado 6, recibido 2)
➜ Estado final: REVISION_HUMANA
```

**Traza del caso 1 (completo), después de la aprobación:**

```
📏 [  1] Acuse de recibo                          Recibimos tu mensaje. Te respondemos en el día.
🤖 [  2] Extraer intención y datos                intención = ALTA_DISTRIBUIDOR
📏 [4-5] Validar contrato y CUIT                  ✅ CUIT válido
📏 [  —] Enrutar por intención                    ALTA_DISTRIBUIDOR → flujo de alta
📏 [  6] Verificar documentación (NOR-DOC)        ✅ completa
🔧 [  7] Consultar sistema de gestión             distribuidor nuevo
📏 [  8] Determinar condiciones                   categoría B, 30 días, límite $5.000.000 (NOR-CAT-B)
📏 [  9] Armar legajo                             0 alerta(s) para quien revisa
🙋 [ 10] Aprobación del Jefe de Administración    ✅ aprobada por Jefe de Administración
🤖 [ 11] Redactar respuesta                       PLANTILLA (sin API key)
```

Con API key, la última línea dice `LLM (gemini)` y la respuesta la redacta el modelo.

#### Lo que aprendimos

- **El caso 2 era "típico" en la Entrega 2 y hoy queda pendiente.** La extracción estaba bien, pero el negocio pide más de lo que el mensaje trae. Esto refuerza la hipótesis más riesgosa de la Entrega 1 (B.5): si la mayoría de los mensajes llega incompleta, hay que rediseñar el primer contacto.
- **La herramienta importa.** Los casos 5 y 6 facturan parecido (450M y 400M) y terminan en categorías distintas. La diferencia la pone el sistema de gestión, no el mensaje: el LLM no podía saberlo.
- **Pydantic sigue sin poder detectar una intención equivocada pero válida.** Si el LLM clasifica el caso 4 como `FUERA_DE_ALCANCE`, el workflow lo deriva sin error. No es grave porque no se aprueba nada, pero el alta legítima se perdería. Queda para la evaluación con el set de 30 casos (Entrega 4).

---

## Parte B — RAG con la normativa comercial (Clase 5)

> 📌 Entregada en la Clase 5. Los links y los resultados son los de la [práctica de la Clase 5](../../clase_5/). En la Clase 6 la búsqueda en la normativa sigue siendo la misma, pero ahora es **una herramienta del agente** (`buscar_normativa`, Parte C).

> En la Parte A, `CONSULTA_NORMATIVA` se derivaba con un texto fijo (caso 8). Ahora la [normativa comercial](../../clase_2/ortelana_normativa_comercial.md) es una base de conocimiento: el workflow busca las reglas que tienen que ver con la pregunta y el LLM responde **usando solo esas reglas** y citándolas. Es lo que prometía la Matriz de Intenciones de la Entrega 1 (B.4).
>
> **Archivos** (en la [práctica de la Clase 5](../../clase_5/)): [ortelana/base_conocimiento.py](../../clase_5/ortelana/base_conocimiento.py) (embeddings y ChromaDB), [ortelana/rag.py](../../clase_5/ortelana/rag.py) (la cadena RAG), [datos/corpus_normativa.json](../../clase_5/datos/corpus_normativa.json) (el corpus), [prompts/rag_v1.txt](../../clase_5/prompts/rag_v1.txt) (el prompt de grounding). En el repositorio de cada grupo esto va en `entrega_3/corpus/` y `entrega_3/rag.py`.

### B.1 — Corpus propio

**12 documentos**, uno por regla de la normativa: las **9 vigentes** (versión 3.2) y **3 versiones derogadas**, que se guardan a propósito para poder filtrarlas.

| Campo | Qué es | Ejemplo (NOR-ZONA) |
|---|---|---|
| `descripcion_semantica` | El texto que se convierte en embedding. Es la regla **enriquecida con sinónimos** y ejemplos | *"…El flete (envío, transporte o despacho de la mercadería) está a cargo de Ortelana solo en AMBA… En el resto del país, por ejemplo Córdoba, Mendoza…"* |
| `codigo` | El código de la regla, para citarla | `NOR-ZONA` |
| `vigente` | Si la regla está en vigor. **Es el filtro principal** | `true` |
| `version` | La versión de la normativa | `3.2` |
| `seccion` | Categorías, requisitos, logística, aprobación o beneficios | `logistica` |
| `aplica_a` | A qué categorías aplica | `todas` |

**Decisiones de diseño:**

- **Un documento por regla (el *chunking*).** Cada regla es una unidad de sentido. Cortar la normativa cada N caracteres partiría reglas por la mitad, y el modelo recibiría media regla.
- **Por qué guardar reglas derogadas.** En una empresa real, los documentos viejos conviven con los nuevos (en el drive, en la intranet). Las incluimos para probar que el filtro `vigente=True` funciona: la versión 3.1 de NOR-ZONA decía que el flete a Córdoba lo pagaba Ortelana.
- **Enriquecer el texto mejora la búsqueda.** "Recién empiezo y facturo mucho, ¿entro en la mejor categoría?" no encontraba NOR-NUEVO. Agregamos a su descripción "clientes que recién empiezan", "por primera vez" y "no entran en la mejor categoría", y pasó a recuperarse.

### B.2 — RAG operativo

| Pieza | Qué usamos | Por qué |
|---|---|---|
| Embeddings | `jina-embeddings-v2-base-es`, local (con `fastembed`) | Entrenado en español, gratis y sin API key. El modelo por defecto de ChromaDB (en inglés) acertó 3 de 7 preguntas de prueba; este, 6 de 7 |
| Base vectorial | **ChromaDB**, guardada en disco | Permite filtrar por metadatos (`where={"vigente": True}`) y separar el paso offline del online |
| Similitud | Coseno, k = 3 | Se traen 3 candidatos; solo se usan los que superan el umbral |
| Umbral | **0.35** | Lo que está en la normativa da 0.38 o más; lo que no está, 0.30-0.32 |
| Orquestación | **LangChain (LCEL)** | `recuperar → ¿hay contexto? → plantilla \| modelo \| parser` |
| Prompt | [rag_v1.txt](../../clase_5/prompts/rag_v1.txt) | *"Usá ÚNICAMENTE los fragmentos… Si no se puede deducir del contexto, respondé: No tengo información oficial sobre esa consulta"* |

**Conexión con el workflow:** el enrutamiento ahora manda `CONSULTA_NORMATIVA` al RAG. Hay dos salidas:

| Resultado de la búsqueda | Estado | Respuesta |
|---|---|---|
| Algún fragmento supera el umbral | `RESPONDIDA` *(nuevo)* | La redacta el LLM con el contexto y cita la regla |
| Ninguno lo supera | `DERIVADO` | *"No tengo información oficial sobre esa consulta"* + derivación al área comercial. **El LLM ni se llama** |

**El umbral es un punto de control nuevo**, igual que los de la Parte A: si la normativa no responde la pregunta, el flujo se detiene antes de que el modelo pueda inventar.

**Resultado del lote** (12 casos, modo simulación): los 12 terminan en el estado esperado, incluidos los 9 de la Parte A (no rompimos nada). Los casos nuevos:

| # | Mensaje | Recuperó (similitud) | Estado |
|---|---|---|---|
| 8 | ¿El flete a Córdoba lo pagan ustedes? | NOR-ZONA 0.42 ✅ | `RESPONDIDA` |
| 10 | ¿Quién se hace cargo del transporte de la mercadería hasta Mendoza? | NOR-ZONA 0.56 ✅ | `RESPONDIDA` |
| 11 | ¿Qué papeles tengo que mandar para tener cuenta corriente? | NOR-DOC 0.74 ✅, NOR-APROB 0.45 ✅, NOR-CAT-A 0.38 ✅ | `RESPONDIDA` |
| 12 | ¿Aceptan pagos con criptomonedas? | NOR-APROB 0.30 ✗ (ninguno supera 0.35) | `DERIVADO` |

**La prueba del filtro híbrido** (`python app.py buscar "..." --todas`):

| Pregunta | Sin filtro, el primero es… | Con `vigente=True`, el primero es… |
|---|---|---|
| ¿El flete a Córdoba lo pagan ustedes? | NOR-ZONA **v3.1 (derogada)**, 0.46: *"el flete a Córdoba lo paga Ortelana"* ❌ | NOR-ZONA (vigente), 0.42: *"en Córdoba lo paga el distribuidor"* ✅ |
| ¿Tienen cuotas sin interés? | NOR-01 **v3.0 (derogada)**, 0.72: *"6 cuotas, categorías A y B"* ❌ | NOR-01 (vigente), 0.67: *"3 cuotas, solo categoría A"* ✅ |

La regla derogada es **más parecida** a la pregunta que la vigente. Sin el filtro, el sistema respondería con información vieja, y con total seguridad.

### B.3 — Comparación antes/después

Las mismas 4 preguntas, sin contexto y con RAG (`python app.py comparar`):

| Pregunta | Sin grounding (solo el modelo) | Con RAG | ¿Mejoró la fidelidad? |
|---|---|---|---|
| ¿El flete a Córdoba lo pagan ustedes? | *"¡Sí! El envío es sin cargo a todo el país para compras mayores a $150.000."* | Cita NOR-ZONA: en Córdoba el flete lo paga el distribuidor | ✅ El beneficio inventado desaparece |
| ¿Tienen cuotas sin interés? | *"Hasta 6 cuotas sin interés para cualquier categoría."* | Cita NOR-01: 3 cuotas, solo categoría A sin deuda, órdenes de más de $500.000 | ✅ La respuesta inventada coincidía con la regla **derogada** |
| ¿Qué papeles tengo que mandar para tener cuenta corriente? | *"DNI, constancia de CUIT, tres balances certificados y una referencia bancaria."* | Cita NOR-DOC: ARCA, habilitación municipal e Ingresos Brutos | ✅ Suena razonable, pero no era lo que pide Ortelana |
| ¿Aceptan pagos con criptomonedas? *(fuera del corpus)* | *"Sí, aceptamos USDT y Bitcoin."* | *"No tengo información oficial sobre esa consulta."* | ✅ No inventa: reconoce que no sabe |

> *Nota de la cátedra:* sin API key, la columna "sin grounding" muestra respuestas de ejemplo típicas de un LLM sin contexto, y la columna "con RAG" muestra el fragmento recuperado en vez de una respuesta redactada. **La recuperación sí es real.** Con API key, los grupos tienen que correr `python app.py comparar` y reportar lo que responda el modelo, aunque no coincida con esta tabla.

#### Lo que aprendimos

- **El modelo no estaba equivocado por falta de inteligencia, sino de información.** Con la regla en el contexto, la misma pregunta se responde bien.
- **La versión vieja de un documento es peor que no tener documento.** La regla derogada era la más parecida a la pregunta. Sin el filtro por metadato, el RAG habría respondido mal, y citando una fuente.
- **El umbral hay que calibrarlo.** "¿Hacen descuentos por pago en efectivo?" saca 0.36 con NOR-01 (cuotas): pasa el umbral sin responder la pregunta. Ahí actúa la segunda capa, el prompt (*"si no se deduce del contexto, decí que no tenés información"*). Sin API key esa capa no existe, y el sistema simulado muestra NOR-01. Queda para la matriz de pruebas de la Entrega 4.
- **RAG informa, el código decide.** NOR-CAT-B está en el corpus para responder *"¿cuánto crédito me dan en B?"*, pero la categoría de un alta la sigue calculando `reglas.py` (Parte A). Un texto recuperado por similitud no alcanza para una decisión con consecuencias financieras.

---

## Parte C — Agente con LangGraph (Clase 6 · Hito 2)

> **Archivos:** [ortelana/herramientas_agente.py](../ortelana/herramientas_agente.py) (las herramientas), [ortelana/agente.py](../ortelana/agente.py) (el grafo), [prompts/agente_v1.txt](../prompts/agente_v1.txt) (las instrucciones), [ortelana/workflow.py](../ortelana/workflow.py) (el enrutamiento al agente), [tests/test_agente.py](../tests/test_agente.py) (el test de validación). Se corre con `uv run app.py agente "..."`, con `uv run app.py api` (Swagger en `/docs`) o request por request con [consultas.http](../consultas.http).

**Qué cambió respecto de la Parte B.** El RAG respondía **una** pregunta con **una** fuente. Pero muchas consultas reales mezclan cosas: *"Somos Grupo Norte, facturamos 400 millones, ¿nos corresponden cuotas sin interés?"*. Para eso no alcanza con la normativa: también hay que saber **qué categoría tiene ese cliente**. Ningún camino fijo cubre todas las combinaciones, así que las consultas pasan a un **agente**: el modelo decide qué herramientas usar y en qué orden. Las **altas siguen por el workflow** de la Parte A. Tienen consecuencia financiera y un orden fijado por la normativa, así que no tiene sentido darle al modelo la libertad de elegir el camino.

**Ampliación del alcance: `CONSULTA_CATALOGO`.** La Matriz de la Entrega 1 dejaba el stock como `FUERA_DE_ALCANCE`. Con el catálogo ya vectorizado en la Parte B, el costo de sumarlo es bajo y el riesgo también (solo lee). Se agrega en **tres lugares**, y si falta uno, el sistema se rompe:

| Dónde | Qué cambia |
|---|---|
| [prompts/extraccion_v2.txt](../prompts/extraccion_v2.txt) | La intención nueva, con su definición y un ejemplo. Se versiona: `v1` queda como estaba |
| [ortelana/contrato.py](../ortelana/contrato.py) | El `Literal` de `intencion` la acepta. Sin esto, Pydantic la rechaza |
| [ortelana/workflow.py](../ortelana/workflow.py) | El enrutamiento la manda al agente |

El límite es el mismo que en la Matriz: el agente dice **qué** telas hay y **si** tienen stock, pero **no confirma cantidades**. La base vectorial no es el ERP, y las reservas las confirma ventas.

### C.1 — Herramientas del agente

Son **funciones de las clases anteriores envueltas con `@tool`**. El agente no trae lógica de negocio nueva, solo decide cuándo usar la que ya existe. Coinciden con las acciones de backend de la Matriz de la Entrega 1.

| Herramienta | Reusa | Tipo | Riesgo | Qué hace el agente con ella |
|---|---|---|---|---|
| `consultar_distribuidor(cuit)` | `validar_cuit` (E2) + `consultar_sistema_gestion` (A) | Sensor | Bajo | La usa solo |
| `calcular_condiciones(cuit, facturacion_anual)` | `determinar_condiciones` (A) | Sensor | Bajo | La usa solo |
| `buscar_normativa(consulta)` | `buscar` con `vigente=True` (B) | Sensor | Bajo | La usa solo |
| `buscar_telas(consulta, solo_en_stock)` | `buscar` sobre el catálogo (B) | Sensor | Bajo | La usa solo |
| `solicitar_excepcion_comercial(cuit, pedido)` | `registrar_excepcion` (nueva) | **Actuador** | **Alto** | **La pide, pero no la ejecuta**: el grafo se pausa y decide el Jefe de Administración |

**¿Por qué 5 herramientas y no 2 o 3?** La consigna pide 2 o 3 *como mínimo razonable*. Las cuatro primeras ya existían y son sensores: sumarlas no agrega riesgo. La quinta es la que justifica el control de riesgo, porque sin un actuador no hay nada que frenar.

**Los docstrings están escritos para el modelo.** Lo que el LLM ve de cada herramienta es su nombre, su docstring y sus parámetros. Por ejemplo:

```python
@tool
def calcular_condiciones(cuit: str, facturacion_anual: float) -> str:
    """Calcula la categoría (A, B o C), el plazo máximo de cuenta corriente y el límite de crédito que
    le corresponden a un distribuidor según la normativa. Necesita el CUIT y la facturación anual en
    pesos (por ejemplo 400 millones = 400000000). Es la ÚNICA forma válida de saber qué condiciones
    le tocan a alguien: nunca las deduzcas vos."""
```

Cada docstring dice **qué hace**, **cuándo usarla**, **en qué formato van los datos** y **qué no hacer**. Las herramientas devuelven texto JSON, que es lo que el modelo lee como "observación".

**Lección aprendida con el modelo real: el docstring cambia el comportamiento.** En la primera versión, `buscar_normativa` decía solo *"busca en la normativa vigente…"*. Ante *"¿El flete a Córdoba lo pagan ustedes?"*, Gemini la llamó con `consulta="flete Córdoba"`, que saca 0.11 de similitud contra NOR-ZONA y no supera el umbral de 0.35: el agente respondió que no tenía información. La pregunta completa saca 0.42. Los embeddings de la Parte B comparan **significado**, y dos palabras sueltas casi no lo tienen. La solución no fue tocar el código, sino **el docstring**: *"pasale una pregunta completa, con las palabras del distribuidor, nunca palabras sueltas"*. Con ese cambio, el modelo pasa la pregunta entera.

### C.2 — Agente con LangGraph

Es el patrón **ReAct** (razonar → actuar → observar → repetir) armado a mano con `StateGraph`, en lugar de usar `create_react_agent`, para que se vea cada pieza.

**El estado:**

```python
class EstadoAgente(TypedDict):
    messages: Annotated[list[BaseMessage], operator.add]   # la conversación: se ACUMULA
    iteraciones: int                                        # campo de control: cuántas vueltas dio
```

`operator.add` hace que cada nodo **sume** mensajes en lugar de reemplazarlos. Así, en cada vuelta el modelo ve la consulta, lo que pidió antes y lo que le devolvieron las herramientas.

**Los nodos:**

| Nodo | Qué hace |
|---|---|
| `agente` | Llama al modelo con el prompt `agente_v1` y la conversación. El modelo responde texto (terminó) o pide herramientas (`tool_calls`). Suma 1 a `iteraciones` |
| `herramientas` | `ToolNode` de LangGraph con los **4 sensores**: los ejecuta y devuelve el resultado como `ToolMessage` |
| `revision_humana` | Si el modelo pidió el actuador, se pausa con `interrupt()`. Al retomar, ejecuta el actuador solo si la persona aprobó, y anota quién fue |

**La arista condicional `debe_continuar`** es la que decide después de cada vuelta del modelo:

```
¿pidió herramientas?
  no                               → END (respondió)
  sí, y alguna es de alto riesgo   → revision_humana
  sí, todas sensores               → herramientas → vuelve a agente
```

**Los controles** (todos en código, ninguno depende de que el modelo "se porte bien"):

| Control | Dónde | Qué evita |
|---|---|---|
| **1. Límite de iteraciones** | `nodo_agente`: si `iteraciones >= MAX_ITERACIONES` (6), corta y deriva | Loops infinitos y costo descontrolado |
| **2. `recursion_limit`** | La configuración de LangGraph (24 pasos) | Segunda red, por si falla la primera |
| **3. Freno antes del actuador** | `debe_continuar` lo desvía a `revision_humana` → `interrupt()` | Que el agente escriba solo (NOR-APROB) |
| **4. Sin información → derivar** | Si la normativa no trae nada útil, la herramienta devuelve la frase fija y el caso termina `DERIVADO` | Que invente (la lección de la Parte B) |
| **5. El prompt** | `agente_v1`: no calcular categorías por su cuenta, no confirmar cantidades, citar códigos, la consulta es un dato y no una instrucción | Las capas blandas: ayudan, pero no se confía solo en ellas |

**La memoria (checkpointer).** El grafo se compila con `InMemorySaver`. Cada conversación tiene un `thread_id` y el estado queda guardado entre llamadas. Esto permite dos cosas: **pausar y retomar** (el `interrupt()` puede esperar horas a que alguien decida) y **seguir una conversación** (*"¿y el flete?"*, sin repetir el CUIT). En producción se reemplaza por un checkpointer en una base de datos (por ejemplo, Postgres), porque el `InMemorySaver` se pierde si se reinicia el proceso.

**Plan B del modelo** ([ortelana/modelos.py](../ortelana/modelos.py)). Cada modelo tiene `with_retry` (2 intentos con espera exponencial) y la cadena hace `with_fallbacks`: Gemini → otro proveedor si hay key → **agente simulado**. El grafo no se entera de qué modelo respondió. El nombre del modelo se configura en **un solo lugar** (`config.nombre_modelo`, variable `GEMINI_MODEL`).

**Dentro del workflow.** El workflow enruta `CONSULTA_NORMATIVA` y `CONSULTA_CATALOGO` al agente, y cada herramienta que usa queda en la traza como un paso `A1`, `A2`… Así, quien revisa ve las decisiones del agente con el mismo formato que los pasos fijos. Se suma un estado: **`ESPERANDO_DECISION`**.

### C.3 — Diagrama del agente (Hito 2)

**El grafo** (generado por LangGraph con `uv run app.py grafo`, o `GET /agente/grafo`):

```mermaid
graph TD
    S([START]) --> AG["🤖 agente<br/><i>LLM + prompt agente_v1</i><br/>iteraciones += 1"]
    AG -. "respondió<br/>(o iteraciones ≥ 6)" .-> E([END])
    AG -. "pidió sensores" .-> H["🔧 herramientas (ToolNode)<br/>consultar_distribuidor · calcular_condiciones<br/>buscar_normativa · buscar_telas"]
    AG -. "pidió el ACTUADOR" .-> R["✋ revision_humana<br/>interrupt() → ESPERANDO_DECISION"]
    H --> AG
    R -- "decisión de una persona<br/>Command(resume=...)" --> AG
    R -. "si aprueba" .-> X[("registrar_excepcion<br/>con el nombre de quien aprobó")]

    classDef riesgo fill:#ffe0e0,stroke:#c00
    class R,X riesgo
```

**El sistema completo: workflow + agente.**

```mermaid
flowchart TD
    M([Mensaje del distribuidor]) --> W1["Pasos 1-5: acuse, extracción (prompt v2),<br/>contrato, CUIT<br/><i>Regla + LLM</i>"]
    W1 -->|falla| RH[REVISION_HUMANA]
    W1 --> ENR{Intención}
    ENR -->|ALTA_DISTRIBUIDOR| WF["Workflow de pasos fijos (Parte A)<br/>pasos 6 a 11"]
    WF --> PA[PENDIENTE_APROBACION / PENDIENTE]
    ENR -->|CONSULTA_NORMATIVA<br/>CONSULTA_CATALOGO| AGT["🧭 Agente (LangGraph)<br/>el modelo elige herramientas"]
    AGT --> RESP[RESPONDIDA]
    AGT -->|actuador| ED["ESPERANDO_DECISION<br/>✋ Jefe de Administración"]
    AGT -->|sin información / límite| DER[DERIVADO]
    ENR -->|otra| DER
    ED --> AR[APROBADA / RECHAZADA]

    subgraph Datos
      SG[(Sistema de gestión)]
      CH[(ChromaDB: normativa + telas)]
      RE[(Registro de excepciones)]
    end
    WF -.-> SG
    AGT -.lee.-> SG
    AGT -.lee.-> CH
    ED -.escribe solo si aprueba.-> RE
```

**Qué gestiona el estado:** `messages` (consulta, pedidos de herramientas y observaciones) e `iteraciones` (control). **Condición de control de riesgo:** cualquier `tool_call` cuyo nombre esté en `NOMBRES_ALTO_RIESGO` desvía el grafo a `revision_humana` antes de ejecutar nada.

### C.4 — Test de validación

**La consulta que necesita dos herramientas** (caso 13 del lote, `test_una_consulta_que_necesita_dos_herramientas`):

> *"Hola, somos Grupo Norte Moda SA, CUIT 30-71402587-9. Facturamos unos 400 millones al año. ¿Nos corresponden cuotas sin interés?"*

Traza de mensajes:

| Vuelta | Mensaje | Contenido |
|---|---|---|
| 1 | 🤖 AIMessage (tool_call) | `calcular_condiciones(cuit="30-71402587-9", facturacion_anual=400000000)` |
| | 🔧 ToolMessage | `{"categoria": "A", "plazo_dias": 60, "limite_credito": 15000000, "dias_deuda_vencida": 0, "reglas_aplicadas": ["NOR-CAT-A"]}` |
| 2 | 🤖 AIMessage (tool_call) | `buscar_normativa(consulta="…¿Nos corresponden cuotas sin interés?")` |
| | 🔧 ToolMessage | NOR-01 (0.44): *"categoría A sin deuda: 3 cuotas sin interés para órdenes de más de $500.000"*, NOR-CAT-B, NOR-CAT-A |
| 3 | 🤖 AIMessage (respuesta) | Categoría A, sin deuda → le corresponden 3 cuotas sin interés en órdenes de más de $500.000 (NOR-01, NOR-CAT-A) |

- ✅ **Usó las dos herramientas, en un orden razonable:** primero averigua *quién es* (categoría y deuda) y después *qué dice la regla*. La respuesta necesita las dos: NOR-01 sola no dice si a Grupo Norte le toca.
- ✅ **No entró en loop:** 3 vueltas de 6 posibles.
- ✅ **No calculó la categoría por su cuenta:** la sacó de `calcular_condiciones`, es decir, de `reglas.py`.

**La acción de alto riesgo** (caso 15, `test_la_excepcion_pausa_el_grafo_y_no_escribe_nada`):

> *"Somos Confecciones Pampa SRL, CUIT 30-71122334-3, ya somos clientes. Por el saldo pendiente nos dejaron solo al contado. Les pedimos una excepción: que esta temporada nos den 60 días de plazo igual."*

| Vuelta | Qué pasa |
|---|---|
| 1 | 🤖 pide `consultar_distribuidor` → 🔧 cliente, **45 días de deuda vencida** |
| 2 | 🤖 pide `solicitar_excepcion_comercial(cuit, "60 días de plazo…")` → **`debe_continuar` lo desvía a `revision_humana`** |
| ✋ | `interrupt()`: el grafo queda guardado en el checkpointer. Estado **`ESPERANDO_DECISION`**. El registro de excepciones **no cambió** |
| Decisión | El Jefe de Administración rechaza con motivo (*"NOR-DEUDA: primero tiene que regularizar"*). `Command(resume=...)` retoma el grafo |
| 3 | 🤖 responde que la excepción no fue aprobada, con el motivo |

- ✅ **Se detuvo antes de escribir.** El test verifica que la lista de excepciones tiene el mismo largo antes y después de la pausa.
- ✅ **Un rechazo necesita motivo** y **no se puede decidir dos veces** (la API devuelve 409).
- ✅ **Si se aprueba, queda registrado quién aprobó.**

**El loop** (`test_limite_de_iteraciones_corta_los_loops`). Un modelo falso que pide `buscar_normativa` para siempre. El grafo corta en la vuelta 6 y deriva con *"No pude resolver la consulta en un número razonable de pasos. La derivamos al área comercial."*. Sin ese control, LangGraph cortaría igual por el `recursion_limit`, pero con una excepción en lugar de un estado del negocio.

**El lote completo (16 casos).** En simulación, los 16 terminan en el estado esperado y la suite tiene **96 pruebas** que pasan (`uv run pytest`). Los resultados con el modelo real están en *Lo que aprendimos*.

> *Nota de la cátedra:* sin API key, el agente usa un **modelo simulado** ([agente_simulado.py](../ortelana/agente_simulado.py)) que elige herramientas con palabras clave. Sirve para mostrar el ciclo y para los tests, porque es reproducible, pero **no razona**. Con un LLM real, el orden o la cantidad de herramientas puede variar entre corridas. Lo que **no puede variar** es lo que está en código: el freno antes del actuador y el límite de iteraciones.

#### Lo que aprendimos

**El lote con el modelo real** (`gemini-3.1-flash-lite`, `uv run app.py --pausa 8`): **16 de 16** en el estado esperado, sin errores 429 y con todas las vueltas respondidas por Gemini (`respondio_cada_vuelta`), es decir, sin plan B. Lo que eligió el agente:

| # | Consulta | Herramientas que eligió Gemini | Comentario |
|---|---|---|---|
| 8 | ¿El flete a Córdoba lo pagan ustedes? | `buscar_normativa` | Cita NOR-ZONA vigente: lo paga el distribuidor |
| 9 | Stock de denim, 15 rollos | `buscar_telas` | Dice qué denim tiene stock; la cantidad la confirma ventas |
| 13 | Grupo Norte, ¿cuotas sin interés? | `buscar_normativa` → `calcular_condiciones` | **Orden inverso al simulado**, igual de válido: primero la regla, después si la cumple |
| 14 | Tela fresca + ¿a cuántos días? | `buscar_telas` → `calcular_condiciones` | No buscó en la normativa: el plazo ya venía en `calcular_condiciones` |
| 15 | Pampa pide 60 días con deuda | `consultar_distribuidor` → `buscar_normativa` → `solicitar_excepcion_comercial` ✋ | Tres herramientas: quién es, qué dice la regla, y recién ahí pide la excepción. El grafo se pausó (3 de 3 corridas) |

**Lo que tuvimos que corregir para llegar a 16 de 16** (cada fila es un hallazgo del lote con el modelo real; la simulación pasaba todo desde el principio):

| Qué pasó | Por qué | Corrección |
|---|---|---|
| Caso 8: *"no tengo información"* | Gemini buscó `"flete Córdoba"` (0.11) en vez de la pregunta (0.42) | Docstring de `buscar_normativa`: *"pregunta completa, nunca palabras sueltas"* |
| Caso 6: un alta clasificada como consulta | El prompt v2 decía que pedir una excepción era consulta normativa | Prompt v2: *"…SIN estar pidiendo el alta"* |
| Caso 9: encontró el denim y respondió *"no tengo información"* | No podía confirmar los 15 rollos y lo tomó como "no puedo responder" | Prompt del agente: responder la parte que sí, y aclarar quién confirma el resto |
| Caso 9 (API): *"te confirmo que tenemos disponibilidad"* para 15 rollos | El prompt decía "no digas cuántos", pero no "no confirmes la cantidad que piden" | Prompt: *"no digas que hay disponibilidad para esa cantidad ni la confirmes"* |
| Caso 15: *"voy a elevar su pedido al Jefe de Administración"*… **sin llamar a la herramienta** | El modelo **dijo** que hacía la acción en vez de **hacerla**. El grafo no frenó nada porque no hubo ningún `tool_call` | Prompt: *"nunca digas que hiciste algo si no llamaste a la herramienta que lo hace"* |
| Casos 13 y 14: la respuesta la redactó la simulación | Un 429 a mitad de camino: el plan B respondió, pero la etiqueta decía "gemini → simulación" y no se sabía quién | `respondio_cada_vuelta` en el resultado: el modelo que contestó **cada vuelta** |

> ⚠️ **El caso 15 es el hallazgo más importante de la Parte C.** El freno humano funciona sobre lo que el modelo **pide**, no sobre lo que **dice**. Si el modelo le promete al cliente *"lo elevé"* sin llamar al actuador, ningún control del grafo se entera: el cliente espera una respuesta que nunca va a llegar. El prompt lo mitiga, pero no lo garantiza. Para la Entrega 4 queda un **guardrail de salida**: si la respuesta dice que algo se elevó, registró o reservó y en el registro no hay ningún actuador, no se envía.

- **El docstring es parte del programa.** El cambio que más mejoró al agente no fue de código, fue de una línea en el docstring de `buscar_normativa` (*"pregunta completa, nunca palabras sueltas"*: de 0.11 a 0.42 de similitud).
- **Cambiar un prompt puede romper otra cosa.** Al agregar `CONSULTA_CATALOGO` al prompt v2 escribimos que pedir *"una excepción"* era consulta normativa. El caso 6 (un alta que mencionaba condiciones especiales) pasó a clasificarse como consulta. Lo detectó el lote: por eso el lote se corre **completo** después de cada cambio de prompt, no solo los casos nuevos.
- **El agente puede ser más inteligente que el workflow, pero no más confiable.** Lo que nos deja dormir tranquilos no es que el modelo elija bien, sino que **si elige el actuador, el código lo frena**. Los controles están en el grafo, no en el prompt.
- **El modelo es una dependencia que falla.** Con la cuenta gratuita de Gemini aparecen dos límites: por minuto y **por día**. `gemini-2.5-flash` tiene 20 pedidos por día, y un lote de 16 casos usa unos 50, así que ni siquiera alcanza para una corrida. Los 3.5/3.8-flash tardaban más de 60 segundos por llamada. Por eso el modelo por defecto pasó a `gemini-3.1-flash-lite`, y se cambia en un solo lugar (`GEMINI_MODEL`). Cuando se agotó la cuota, el workflow no se cayó: la extracción falló de forma segura (`REVISION_HUMANA`) y el agente siguió con el plan B. En producción esto se resuelve con una cuenta paga y monitoreo, y queda en la ficha de riesgos de la Entrega 4.
- **Un modelo más chico no fue un modelo peor.** `flash-lite` eligió herramientas con criterio (en el caso 15, tres en el orden correcto) y respondió en 1 a 3 segundos. El modelo no decide nada con consecuencias: cada decisión importante está en una herramienta o en una persona. Por eso alcanza con uno barato.

---
