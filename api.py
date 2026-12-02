"""
La API de Ortelana (Clase 6): lo mismo que app.py, pero se usa desde el navegador.

    uv run uvicorn api:app --reload        (o: uv run app.py api)
    → http://127.0.0.1:8000/docs           Swagger: una página para probar cada endpoint con clics
    → http://127.0.0.1:8000/openapi.json   la descripción OpenAPI (Postman la importa)
    → consultas.http                        la clase guionada, request por request

FastAPI arma Swagger y OpenAPI SOLO, leyendo estas funciones: los tipos de cada parámetro y los
modelos de Pydantic (los mismos que ya usamos para validar el JSON del LLM en la Clase 3).

Las conversaciones y los resultados se guardan EN MEMORIA: si se reinicia el servidor, se pierden.
"""

import uuid
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse, RedirectResponse
from pydantic import BaseModel, Field

from ortelana import agente
from ortelana.base_conocimiento import abrir, buscar
from ortelana.herramientas import EXCEPCIONES_REGISTRADAS
from ortelana.workflow import registrar_decision, registrar_decision_agente, workflow_onboarding

app = FastAPI(
    title="Ortelana Textil — Onboarding de distribuidores",
    version="0.6.0",
    description=(
        "Microcredencial · Clase 6. **Workflow** para las altas (el desarrollador fija los pasos) y "
        "**agente** con LangGraph para las consultas (el modelo elige las herramientas). "
        "Lo de alto riesgo espera la decisión de una persona."
    ),
    openapi_tags=[
        {"name": "1 · Mensajes (workflow completo)", "description": "Lo que entra por el canal de Ortelana: "
         "el workflow decide si es un alta (pasos fijos) o una consulta (agente)."},
        {"name": "2 · Agente", "description": "Hablar directo con el agente, ver qué herramientas usó y decidir "
         "las acciones de alto riesgo."},
        {"name": "3 · Base de conocimiento", "description": "La búsqueda semántica de la Clase 5, sin LLM."},
        {"name": "Sistema"},
    ],
)

RESULTADOS: dict[str, dict] = {}  # id → resultado del workflow (en memoria)


# ── Lo que se manda (request) ────────────────────────────────────────────────

class Mensaje(BaseModel):
    mensaje: str = Field(description="Lo que escribió el distribuidor")
    simulacion: Optional[str] = Field(
        default=None,
        description="Solo sin API key: el JSON que 'devolvería' el LLM en el paso 2 (como en lote_prueba.json)")
    model_config = {"json_schema_extra": {"examples": [
        {"mensaje": "Hola, somos Grupo Norte Moda SA, CUIT 30-71402587-9. Facturamos unos 400 millones al año. "
                    "¿Nos corresponden cuotas sin interés?"}]}}


class Consulta(BaseModel):
    consulta: str = Field(description="La pregunta para el agente")
    thread_id: Optional[str] = Field(default=None, description="Para seguir una conversación anterior (memoria)")
    model_config = {"json_schema_extra": {"examples": [
        {"consulta": "Soy 30-71402587-9, facturamos 400 millones. ¿Tienen alguna tela fresca para vestidos "
                     "de verano y a cuántos días me la financian?"}]}}


class Decision(BaseModel):
    aprobada: bool
    aprobador: str = "Jefe de Administración"
    motivo: Optional[str] = Field(default=None, description="Obligatorio si se rechaza")
    model_config = {"json_schema_extra": {"examples": [
        {"aprobada": False, "aprobador": "Jefe de Administración",
         "motivo": "Tiene 45 días de deuda vencida (NOR-DEUDA): primero tiene que regularizar"}]}}


# ── Sistema ──────────────────────────────────────────────────────────────────

@app.get("/", include_in_schema=False)
def inicio():
    return RedirectResponse("/docs")


@app.get("/salud", tags=["Sistema"], summary="¿Está andando? ¿Con qué modelo?")
def salud():
    agente._obtener_modelo()
    simulado = agente.ORIGEN.startswith("SIMULACIÓN")
    return {"estado": "ok", "modo": "SIMULACIÓN (sin API key)" if simulado else "LLM real", "modelo": agente.ORIGEN}


# ── 1 · El workflow completo ─────────────────────────────────────────────────

@app.post("/mensajes", tags=["1 · Mensajes (workflow completo)"],
          summary="Procesar un mensaje de un distribuidor (alta o consulta)")
def procesar_mensaje(body: Mensaje):
    resultado = workflow_onboarding(body.mensaje, body.simulacion)
    id_ = uuid.uuid4().hex[:8]
    RESULTADOS[id_] = resultado
    return {"id": id_, **resultado}


@app.get("/mensajes/{id_}", tags=["1 · Mensajes (workflow completo)"], summary="Ver un resultado guardado")
def ver_mensaje(id_: str):
    if id_ not in RESULTADOS:
        raise HTTPException(404, "No existe ese id (¿se reinició el servidor?)")
    return {"id": id_, **RESULTADOS[id_]}


@app.post("/mensajes/{id_}/decision", tags=["1 · Mensajes (workflow completo)"],
          summary="✋ La persona decide: un legajo (alta) o una excepción (agente)")
def decidir_mensaje(id_: str, body: Decision):
    if id_ not in RESULTADOS:
        raise HTTPException(404, "No existe ese id (¿se reinició el servidor?)")
    resultado = RESULTADOS[id_]
    try:
        if resultado["estado"] == "PENDIENTE_APROBACION":
            nuevo = registrar_decision(resultado, body.aprobada, body.aprobador, body.motivo)
        elif resultado["estado"] == "ESPERANDO_DECISION":
            nuevo = registrar_decision_agente(resultado, body.aprobada, body.aprobador, body.motivo)
        else:
            raise ValueError(f"No hay nada que decidir: el estado es {resultado['estado']}")
    except ValueError as e:
        raise HTTPException(409, str(e))
    RESULTADOS[id_] = nuevo
    return {"id": id_, **nuevo}


# ── 2 · El agente ────────────────────────────────────────────────────────────

@app.post("/agente/consultas", tags=["2 · Agente"],
          summary="Preguntarle al agente (con thread_id, recuerda la conversación)")
def consultar_agente(body: Consulta):
    return agente.consultar(body.consulta, body.thread_id)


@app.get("/agente/consultas/{thread_id}", tags=["2 · Agente"], summary="Ver en qué quedó una conversación")
def ver_consulta(thread_id: str):
    return agente.resultado(thread_id)


@app.post("/agente/consultas/{thread_id}/decision", tags=["2 · Agente"],
          summary="✋ Aprobar o rechazar la acción de alto riesgo que pidió el agente")
def decidir_consulta(thread_id: str, body: Decision):
    try:
        return agente.decidir(thread_id, body.aprobada, body.aprobador, body.motivo)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.get("/agente/grafo", tags=["2 · Agente"], response_class=PlainTextResponse,
         summary="El grafo de LangGraph en Mermaid (pegarlo en mermaid.live)")
def grafo():
    return agente.dibujar_grafo()


@app.get("/agente/excepciones", tags=["2 · Agente"],
         summary="Lo que escribió el actuador: excepciones aprobadas por una persona")
def excepciones():
    return EXCEPCIONES_REGISTRADAS


# ── 3 · La base de conocimiento (Clase 5) ────────────────────────────────────

def _candidatos(documentos) -> list[dict]:
    return [{"id": d.metadata["id"], "titulo": d.metadata["titulo"], "similitud": d.metadata["similitud"],
             "supera_umbral": d.metadata["supera_umbral"], "metadatos": d.metadata, "texto": d.page_content}
            for d in documentos]


@app.get("/normativa/buscar", tags=["3 · Base de conocimiento"],
         summary="Buscar en la normativa por significado (k=3, umbral 0.35)")
def buscar_normativa(q: str = Query(examples=["¿El flete a Córdoba lo pagan ustedes?"]),
                     incluir_derogadas: bool = False):
    filtro = None if incluir_derogadas else {"vigente": True}
    return _candidatos(buscar(abrir("normativa"), q, filtro=filtro))


@app.get("/telas/buscar", tags=["3 · Base de conocimiento"], summary="Buscar telas por significado")
def buscar_telas(q: str = Query(examples=["busco algo fresco para un vestido de verano"]),
                 solo_en_stock: bool = False):
    filtro = {"en_stock": True} if solo_en_stock else None
    return _candidatos(buscar(abrir("telas"), q, filtro=filtro))
