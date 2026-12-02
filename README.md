# Clase 6 — Workflow + Agente con LangGraph + API

En la [Clase 5](../clase_5/), las consultas normativas se respondían con RAG: **una** pregunta, **una** fuente. Hoy las consultas las atiende un **agente**: el **modelo** elige qué herramientas usar, en qué orden y cuándo terminar. Las altas siguen por el workflow de pasos fijos de la [Clase 4](../clase_4/).

```
Mensaje
  ├─ 1, 2, 4, 5  Acuse, extraer, validar contrato y CUIT ......... 📏 🤖     (Clase 3)
  ├─    Enrutar por intención ................................... 📏 Regla
  │      ├─ ALTA_DISTRIBUIDOR → workflow de pasos fijos ........... 📏 🔧 🙋 🤖 (Clase 4)
  │      ├─ CONSULTA_NORMATIVA ┐
  │      ├─ CONSULTA_CATALOGO  ┴→ 🧭 AGENTE (LangGraph) ............. ← NUEVO
  │      │       el MODELO elige: buscar_normativa · buscar_telas ·
  │      │                        consultar_distribuidor · calcular_condiciones
  │      │       ├─ responde con lo que devolvieron → RESPONDIDA
  │      │       ├─ ✋ pidió una excepción (actuador) → ESPERANDO_DECISION → una persona decide
  │      │       └─ ✋ sin información oficial → DERIVADO
  │      └─ otra → DERIVADO (respuesta fija)
```

**La idea de la clase en una línea:** en un workflow, el desarrollador decide el camino; en un agente, el modelo decide el camino **dentro de los límites que pone el código** (qué herramientas existen, cuántas vueltas puede dar y qué acciones necesitan a una persona).

## Cómo correrlo

Con **uv** (recomendado: crea el entorno e instala todo solo):

```bash
cd practica/clase_6
cp .env.example .env            # opcional: GEMINI_API_KEY para usar un LLM real

uv run app.py                   # los 16 casos del lote, con la traza de cada uno
uv run app.py --pausa 10        # igual, con pausa entre casos (cuenta gratuita de Gemini: error 429)
uv run app.py agente "Soy 30-71402587-9, facturamos 400 millones. ¿Tenemos cuotas sin interés?"
uv run app.py grafo             # el grafo del agente (Mermaid)
uv run app.py api               # la API → abrir http://127.0.0.1:8000/docs
uv run pytest                   # 96 pruebas (no usan la API)
```

Con **pip**: `pip install -r requirements.txt` y después `python app.py ...` / `python -m pytest`.

> ⏳ La primera vez descarga el modelo de embeddings (~640 MB, igual que en la Clase 5). Si ya corriste la Clase 5, ya lo tenés.

### Probar desde el navegador (sin terminal)

1. `uv run app.py api`
2. Abrir **http://127.0.0.1:8000/docs** (Swagger): cada endpoint tiene un botón *Try it out* con un ejemplo ya cargado.
3. O abrir **`consultas.http`** en VS Code (extensión *REST Client*) o PyCharm: es la clase entera, request por request, con un clic en *Send Request*.
4. Postman: *Import* → `http://127.0.0.1:8000/openapi.json`.

| Endpoint | Qué hace |
|---|---|
| `POST /mensajes` | Un mensaje entra por el workflow completo (alta → pasos fijos; consulta → agente) |
| `POST /mensajes/{id}/decision` | ✋ La persona decide: aprueba un legajo o una excepción |
| `POST /agente/consultas` | Hablar directo con el agente (con `thread_id`, recuerda la conversación) |
| `POST /agente/consultas/{thread_id}/decision` | ✋ Aprobar o rechazar la acción de alto riesgo que pidió el agente |
| `GET /agente/grafo` | El grafo en Mermaid (pegarlo en https://mermaid.live) |
| `GET /normativa/buscar`, `GET /telas/buscar` | La búsqueda semántica de la Clase 5, sin LLM |

**El modelo por defecto es `gemini-3.1-flash-lite`** y se cambia en un solo lugar (`GEMINI_MODEL` en el `.env`). Lo elegimos midiendo: `gemini-2.5-flash` tiene **20 pedidos por día** en la cuenta gratuita y un lote completo usa unos 50; los 3.5/3.8-flash tardaban más de 60 s por llamada. La cuota es **por modelo**: si uno da 429 todo el día, cambiá a otro. Para saber qué modelo contestó de verdad (con plan B puede no ser el primero), cada respuesta del agente trae `respondio_cada_vuelta`.

**Sin API key** también funciona: el agente usa un modelo **simulado** que elige herramientas con reglas fijas (palabras clave). Sirve para ver el ciclo del agente, pero **no piensa**: con una key, las decisiones las toma el modelo de verdad y pueden variar.

## Estructura

```
clase_6/
├── app.py                        ← el lote + demos (agente, grafo, api)
├── api.py                        ← NUEVO · la API (FastAPI): Swagger en /docs
├── consultas.http                ← NUEVO · la clase guionada, request por request
├── pyproject.toml · uv.lock      ← NUEVO · para uv (requirements.txt sigue para pip)
├── ortelana/
│   ├── agente.py                 ← NUEVO · el grafo de LangGraph: estado, nodos, aristas, interrupt
│   ├── herramientas_agente.py    ← NUEVO · las 5 herramientas con @tool (el docstring es lo que lee el modelo)
│   ├── agente_simulado.py        ← NUEVO · el "LLM" de mentira para correr sin key
│   ├── modelos.py                ← NUEVO · el modelo con reintentos y plan B (with_retry, with_fallbacks)
│   ├── herramientas.py           ← AMPLÍA · suma el actuador registrar_excepcion
│   ├── workflow.py               ← CAMBIA · las consultas van al agente
│   ├── contrato.py               ← CAMBIA · intención nueva CONSULTA_CATALOGO
│   ├── config.py                 ← CAMBIA · el nombre del modelo en UN solo lugar
│   └── base_conocimiento.py · rag.py · extractor.py · reglas.py · redactor.py · llm.py · cadena_lcel.py
├── prompts/
│   ├── agente_v1.txt             ← NUEVO · las instrucciones del agente
│   ├── extraccion_v2.txt         ← NUEVO · v1 + CONSULTA_CATALOGO
│   └── extraccion_v1.txt · rag_v1.txt · sin_grounding_v1.txt · redaccion_v1.txt
├── datos/                        ← lote_prueba.json: 16 casos (12 de la Clase 5 + 4 del agente)
├── tests/
│   ├── test_agente.py            ← NUEVO · 2 herramientas, loops, pausa humana
│   ├── test_api.py               ← NUEVO · la API de punta a punta
│   └── test_workflow.py · test_rag.py · test_contrato.py · conftest.py
└── docs/                         ← Entregas 1 y 2 (copias) + Entrega 3 completa (A, B y C)
```

## Qué cambia respecto de la Clase 5

| | Clase 5 | Clase 6 |
|---|---|---|
| **Consultas** | RAG: una pregunta, una fuente | **Agente**: el modelo combina varias herramientas |
| **¿Quién decide el camino?** | El desarrollador, siempre | Altas: el desarrollador. Consultas: el **modelo** |
| **Alcance** | El stock fuera del MVP | Intención nueva `CONSULTA_CATALOGO`: qué telas hay y si tienen stock (no cantidades) |
| **Estados** | 7 | 8: se suma `ESPERANDO_DECISION` |
| **Puntos de control** | 5 | 7: límite de iteraciones y freno humano antes de un actuador |
| **Modelo** | Uno; si falla, se deriva | Plan B: reintento → otro proveedor → simulación |
| **Cómo se prueba** | Terminal | Terminal, **Swagger**, **`consultas.http`**, Postman |
| **Lote** | 12 casos | 16 casos |
| **Pruebas** | 71 | 96 |

## Los casos nuevos del lote

| # | Caso | Termina en | Qué enseña |
|---|---|---|---|
| 9 | ¿Tienen stock de denim azul? Necesito 15 rollos | `RESPONDIDA` | Antes `DERIVADO`. Dice **qué** hay con stock, no confirma **cuánto**: la base vectorial no es el ERP |
| 13 | Grupo Norte: ¿nos corresponden cuotas sin interés? | `RESPONDIDA` | **El test del teórico:** dos herramientas (`calcular_condiciones` + `buscar_normativa`) |
| 14 | Tela fresca con stock + ¿a cuántos días me la financian? | `RESPONDIDA` | Tres fuentes en una consulta |
| 15 | Pampa pide 60 días aunque tiene deuda | `ESPERANDO_DECISION` | Un **actuador**: el grafo se pausa hasta que decide una persona |
| 16 | Reclamo por rollos manchados | `DERIVADO` | Fuera de alcance: no pasa por el agente |

## Decisiones de diseño que vale la pena discutir en clase

- **Workflow y agente conviven.** Las altas tienen consecuencia financiera y un orden que fija la normativa: workflow. Las consultas son abiertas e impredecibles: agente. Es la tabla de cierre de la Clase 4, hecha código.
- **El agente no decide plata.** Puede *calcular* condiciones, pero con la herramienta `calcular_condiciones`, que llama a `reglas.py`. El prompt le prohíbe calcular por su cuenta.
- **Sensor vs. actuador.** Las 4 herramientas que leen las ejecuta el agente solo. La única que escribe (`solicitar_excepcion_comercial`) **no la ejecuta el agente**: el grafo la desvía al nodo `revision_humana`, que se pausa con `interrupt()`.
- **El docstring es la interfaz con el modelo.** Con Gemini real, el agente buscaba en la normativa con palabras sueltas ("flete Córdoba") y la similitud daba 0.11 (no superaba el umbral). Con la pregunta completa da 0.42. La solución fue **reescribir el docstring**: *"pasale una pregunta completa, nunca palabras sueltas"*.
- **El código pone los límites.** `MAX_ITERACIONES = 6` corta los loops; el `recursion_limit` de LangGraph es la segunda red.
- **Plan B para el modelo.** Los modelos se retiran, se saturan o se quedan sin cuota. `with_retry` + `with_fallbacks` lo resuelven sin tocar la cadena ni el grafo.

## Qué viene en la Clase 7

Todo junto y endurecido: la matriz de pruebas (incluida la manipulación y lo fuera de dominio), guardrails en la entrada y la salida, el registro con la versión del prompt y la ficha de riesgos. Es la Entrega 4: la versión que se defiende en la Clase 8.
