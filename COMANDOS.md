# Comandos para probar — Clase 6

Todos se corren desde la carpeta del proyecto. Copiá y pegá de a uno.

> **En una Mac Intel**, el `uv.lock` (armado en una Mac con chip Apple) trae versiones que no se pueden instalar ahí. Corré esto **una vez por terminal** antes de todo lo demás:
>
> ```bash
> export UV_NO_SYNC=1
> ```
>
> En una Mac con chip Apple, Linux o Windows no hace falta: `uv run` instala todo solo.

**¿LLM real o simulación?** Si en `.env` la línea `GEMINI_API_KEY=...` está activa (sin `#`), se usa Gemini. Si está comentada, todo corre en simulación: la búsqueda semántica funciona de verdad, pero el agente elige herramientas con reglas fijas y **no piensa**. Si cambiás el `.env` con la API levantada, reiniciala: el archivo se lee solo al arrancar.

---

## 0. Comprobar que todo anda

```bash
uv run pytest
```

Tienen que pasar las 96 pruebas. No usan la API key.

---

## PARTE A · Desde la terminal

### 1. El workflow completo (16 casos)

```bash
uv run app.py
uv run app.py --pausa 10     # con 10 s entre casos: evita el error 429 de la cuenta gratuita de Gemini
uv run app.py --manual       # vos aprobás o rechazás cada legajo
```

### 2. El agente (Clase 6)

```bash
uv run app.py agente "Soy 30-71402587-9, facturamos 400 millones. ¿Tenemos cuotas sin interés?"
uv run app.py agente "¿Aceptan pagos con criptomonedas?"
uv run app.py agente "Somos Confecciones Pampa SRL, CUIT 30-71122334-3. Les pedimos una excepción: 60 días de plazo igual."
```

- La primera necesita **dos herramientas**: el modelo decide cuáles y en qué orden.
- La segunda no está en la normativa: el agente no inventa y deriva.
- La tercera pide una excepción: el agente **pausa** y espera la decisión de una persona.

### 3. El grafo del agente

```bash
uv run app.py grafo
```

Devuelve el grafo en formato Mermaid. Pegalo en https://mermaid.live para verlo dibujado.

Ojo: no imprime el dibujo con flechas del comentario de `ortelana/agente.py`. Ese dibujo está hecho a mano para explicar; el comando devuelve el grafo real que arma LangGraph, como texto Mermaid (empieza con `---` y `config:`).

En la Mac no existe el comando `python`. Si querés usar `python app.py grafo`, como dicen los comentarios del código, activá antes el entorno:

```bash
source .venv/bin/activate
python app.py grafo
```

**Lo mismo desde la API** (con la API levantada, ver la sección 9). Devuelve el mismo texto Mermaid:

- En el navegador: http://127.0.0.1:8000/agente/grafo
- En Swagger: http://127.0.0.1:8000/docs → sección "2 · Agente" → `GET /agente/grafo` → *Try it out* → *Execute*
- Con curl, desde otra terminal:

  ```bash
  curl http://127.0.0.1:8000/agente/grafo
  ```

`app.py grafo` es para quien está en la terminal con el código. `GET /agente/grafo` es para quien solo tiene la API (un frontend, alguien con Postman) y quiere ver cómo está armado el agente.

### 4. La búsqueda semántica (Clase 5)

```bash
uv run app.py buscar "¿El flete a Córdoba lo pagan ustedes?"
uv run app.py buscar "¿Tienen cuotas sin interés?"
uv run app.py buscar "¿Qué papeles necesito para abrir cuenta corriente?"
uv run app.py buscar "¿Aceptan pagos con criptomonedas?"
uv run app.py buscar "¿Quién paga el camión que me trae la mercadería?"
```

La de criptomonedas no tiene regla: ningún fragmento debería superar el umbral. La del camión no dice "flete" y aun así encuentra NOR-ZONA, porque busca por significado.

Sin el filtro de vigencia (aparecen también las reglas derogadas):

```bash
uv run app.py buscar "¿Tienen cuotas sin interés?" --todas
```

### 5. Sin RAG vs. con RAG

```bash
uv run app.py comparar
```

⚠️ Necesita la key activa. Sin key no se ve al modelo inventar.

### 6. El catálogo de telas

```bash
uv run app.py telas
uv run app.py telas "algo abrigado para invierno"
uv run app.py telas "tela elegante para un vestido de fiesta"
```

### 7. Repaso de la Clase 4: el paso 2 como cadena LCEL

```bash
uv run app.py lcel
```

### 8. Rehacer los índices de ChromaDB (el paso offline)

```bash
uv run app.py indexar
```

---

## PARTE B · La API (Swagger)

### 9. Levantar la API

```bash
uv run app.py api
```

Abrí **http://127.0.0.1:8000/docs**. Cada endpoint tiene un botón *Try it out* con un ejemplo ya cargado. Para cortar la API: `Ctrl+C`.

| Endpoint                                         | Qué hace                                                                           |
| ------------------------------------------------ | ----------------------------------------------------------------------------------- |
| `GET /salud`                                   | ¿Anda? ¿Con qué modelo? (LLM real o simulación)                                 |
| `POST /mensajes`                               | Un mensaje entra por el workflow completo (alta → pasos fijos; consulta → agente) |
| `POST /mensajes/{id}/decision`                 | ✋ Una persona aprueba o rechaza un legajo                                          |
| `POST /agente/consultas`                       | Hablar directo con el agente (con `thread_id`, recuerda la conversación)         |
| `GET /agente/consultas/{thread_id}`            | Ver en qué quedó una conversación                                                |
| `POST /agente/consultas/{thread_id}/decision`  | ✋ Aprobar o rechazar la excepción que pidió el agente                            |
| `GET /agente/grafo`                            | El grafo en Mermaid                                                                 |
| `GET /agente/excepciones`                      | Lo que escribió el actuador (vacío si nadie aprobó nada)                         |
| `GET /normativa/buscar`, `GET /telas/buscar` | La búsqueda semántica de la Clase 5, sin LLM                                      |

⚠️ **Sin key, `POST /mensajes` solo funciona con los mensajes del lote.** Si escribís un mensaje nuevo, el paso 2 falla con `FORMATO: No es JSON válido`. Para una demo en vivo con mensajes inventados, activá la key.

### 9b. API y lote al mismo tiempo (dos terminales)

**Terminal 1**, la API:

```bash
uv run --no-sync app.py api
```

**Terminal 2**, el lote:

```bash
uv run --no-sync app.py --pausa 10
```

`--no-sync` es lo mismo que `export UV_NO_SYNC=1`, pero solo para ese comando. En una Mac con chip Apple se puede sacar.

- **El lote no pasa por la API.** `app.py` llama al workflow directamente, desde Python. No importa si la API está levantada o no, y lo que corre el lote no aparece en Swagger: son dos programas separados que usan el mismo código.
- **Comparten la cuota de Gemini.** Usan la misma key y el lote hace unas 50 llamadas al modelo. Si lo corrés mientras probás cosas en Swagger, es fácil llegar al límite de la cuenta gratuita (error 429). Por eso va con `--pausa 10`: espera 10 segundos entre caso y caso.

### 10. La clase guionada, request por request: `consultas.http`

Abrí **[consultas.http](consultas.http)** en VS Code con la extensión **REST Client** (Huachao Mao). Arriba de cada request aparece *Send Request*: un clic y la respuesta se abre al costado. El recorrido es:

1. **Búsqueda semántica:** normativa con y sin filtro, y telas por significado.
2. **El agente:** una consulta que necesita dos herramientas, la **memoria** (seguir la misma conversación sin repetir el CUIT), tres fuentes en una consulta y algo que la normativa no dice.
3. **Humano en el circuito:** pedir una excepción → el grafo se pausa → el jefe la rechaza → intentar decidir dos veces da 409.

### 11. Lo mismo desde la terminal, con `curl` (con la API levantada, en otra terminal)

```bash
curl http://127.0.0.1:8000/salud

curl "http://127.0.0.1:8000/normativa/buscar?q=flete%20a%20Cordoba"

curl -X POST http://127.0.0.1:8000/agente/consultas \
  -H "Content-Type: application/json" \
  -d '{"consulta": "¿Aceptan pagos con criptomonedas?"}'
```

---

## PARTE C · Mirar adentro de ChromaDB

### 12. Los vectores

```bash
uv run python ver_chroma.py
```

Muestra cada fragmento guardado con su texto, sus metadatos y su vector (768 números). Si dice que no hay colecciones, corré antes `uv run app.py indexar`.

### 13. Consultas SQL (desde la extensión de base de datos de VS Code)

Conectá la extensión como **SQLite** al archivo `indice_chroma/chroma.sqlite3`. Usala solo para **mirar**: si editás filas, el índice se rompe (se arregla con `uv run app.py indexar`).

Cómo guarda Chroma los datos: `embeddings` tiene una fila por fragmento, y `embedding_metadata` tiene **una fila por cada dato** de ese fragmento (clave → valor). Por eso casi todas las consultas hacen un `JOIN` entre las dos.

**Cuántos fragmentos hay en cada colección**

```sql
SELECT c.name AS coleccion, COUNT(e.id) AS fragmentos
FROM collections c
JOIN segments s   ON s.collection = c.id
JOIN embeddings e ON e.segment_id = s.id
GROUP BY c.name;
```

**Todas las reglas de la normativa, con vigencia y versión**

```sql
SELECT e.embedding_id AS regla,
       MAX(CASE WHEN m.key='vigente' THEN m.bool_value END)   AS vigente,
       MAX(CASE WHEN m.key='version' THEN m.string_value END) AS version,
       substr(MAX(CASE WHEN m.key='chroma:document' THEN m.string_value END), 1, 50) AS texto
FROM embeddings e JOIN embedding_metadata m ON m.id = e.id
WHERE e.embedding_id LIKE 'NOR-%'
GROUP BY e.id ORDER BY regla;
```

**Solo las reglas derogadas** (las que el filtro `vigente = True` deja afuera)

```sql
SELECT e.embedding_id AS regla,
       MAX(CASE WHEN m.key='version' THEN m.string_value END) AS version
FROM embeddings e JOIN embedding_metadata m ON m.id = e.id
WHERE e.id IN (SELECT id FROM embedding_metadata WHERE key='vigente' AND bool_value = 0)
GROUP BY e.id;
```

**Las reglas agrupadas por sección**

```sql
SELECT e.embedding_id AS regla,
       MAX(CASE WHEN m.key='seccion' THEN m.string_value END) AS seccion
FROM embeddings e JOIN embedding_metadata m ON m.id = e.id
WHERE e.embedding_id LIKE 'NOR-%'
GROUP BY e.id ORDER BY seccion;
```

**El texto completo de una regla** (cambiá `NOR-ZONA` por la que quieras)

```sql
SELECT e.embedding_id AS regla, m.string_value AS texto
FROM embeddings e JOIN embedding_metadata m ON m.id = e.id
WHERE m.key = 'chroma:document' AND e.embedding_id = 'NOR-ZONA';
```

**Todos los datos guardados de un fragmento** (así se ve la estructura clave → valor)

```sql
SELECT m.key, m.string_value, m.bool_value
FROM embeddings e JOIN embedding_metadata m ON m.id = e.id
WHERE e.embedding_id = 'TELA-001';
```

**Búsqueda por palabra exacta** (para comparar con la búsqueda semántica)

```sql
SELECT e.embedding_id AS id, substr(m.string_value, 1, 60) AS texto
FROM embeddings e JOIN embedding_metadata m ON m.id = e.id
WHERE m.key = 'chroma:document' AND m.string_value LIKE '%flete%';
```

Probá después `LIKE '%camión%'`: SQL no encuentra nada, porque la palabra no aparece en ningún texto. En cambio, `uv run app.py buscar "¿Quién paga el camión que me trae la mercadería?"` sí encuentra la regla del flete, porque busca por significado y no por palabras.

**Las telas del catálogo**

```sql
SELECT e.embedding_id AS tela,
       MAX(CASE WHEN m.key='titulo' THEN m.string_value END)       AS titulo,
       MAX(CASE WHEN m.key='linea_textil' THEN m.string_value END) AS linea,
       MAX(CASE WHEN m.key='en_stock' THEN m.bool_value END)       AS en_stock
FROM embeddings e JOIN embedding_metadata m ON m.id = e.id
WHERE e.embedding_id LIKE 'TELA-%'
GROUP BY e.id ORDER BY tela;
```

**Dónde están los vectores** (cada uno ocupa 3072 bytes = 768 números × 4 bytes)

```sql
SELECT seq_id, id, length(vector) AS bytes
FROM embeddings_queue LIMIT 5;
```

El contenido de `vector` es binario y no se puede leer. Para ver los números: `uv run python ver_chroma.py`.
