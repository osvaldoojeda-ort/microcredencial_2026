"""
El AGENTE de Ortelana, armado con LangGraph (Clase 6).

Diferencia con el workflow (workflow.py):
    workflow → el DESARROLLADOR fijó el orden de los pasos.
    agente   → el MODELO decide qué herramienta usar, en qué orden y cuándo terminar.

El grafo (dibujado a mano para explicar). El grafo real, en formato Mermaid, se ve con
`uv run app.py grafo` o con GET /agente/grafo (API levantada); pegalo en https://mermaid.live:

                 ┌──────────────────────────────┐
                 ▼                              │
    START ──▶ [agente] ──¿pidió herramientas?──┤
                 │          ├─ sensores ──▶ [herramientas] ─┘   (consultar, calcular, buscar)
                 │          └─ alto riesgo ─▶ [revision_humana] ─▶ ✋ PAUSA (interrupt)
                 │                                   │  una persona aprueba o rechaza
                 │                                   └──▶ vuelve a [agente]
                 └─ no pidió nada (ya respondió) ──▶ END

El ciclo agente → herramientas → agente es el patrón ReAct del teórico:
    Pensar (el modelo decide) → Actuar (se ejecuta la herramienta) → Observar (lee el resultado) → ...

Tres controles que pone el CÓDIGO, no el modelo:
    1. MAX_ITERACIONES: si da demasiadas vueltas, se corta (evita loops infinitos y costo).
    2. Las herramientas de alto riesgo NO las ejecuta el agente: pausan el grafo hasta que decide
       una persona (NOR-APROB). Es el `interrupt()` de LangGraph.
    3. El registro de decisiones: qué herramienta usó, con qué datos y qué devolvió.
"""

import json
import operator
import uuid
from typing import Annotated, Optional, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import Command, interrupt

from .agente_simulado import AgenteSimulado
from .config import RAIZ_PROYECTO, detectar_proveedor
from .herramientas import registrar_excepcion
from .herramientas_agente import NOMBRES_ALTO_RIESGO, SENSORES, SIN_INFORMACION, TODAS
from .modelos import con_plan_b, describir, modelos_reales

MAX_ITERACIONES = 6
LIMITE_ALCANZADO = "No pude resolver la consulta en un número razonable de pasos. La derivamos al área comercial."
PROMPT_AGENTE = (RAIZ_PROYECTO / "prompts" / "agente_v1.txt").read_text(encoding="utf-8")


# ── El ESTADO: lo que viaja entre los nodos ─────────────────────────────────

class EstadoAgente(TypedDict):
    # operator.add: cada nodo AGREGA mensajes a la lista; no la reemplaza (es la memoria de la charla)
    messages: Annotated[list[BaseMessage], operator.add]
    iteraciones: int  # cuántas veces "pensó" el modelo en este turno


# ── El MODELO: el real con herramientas, o el simulado ──────────────────────

_modelo = None
ORIGEN = ""


def _obtener_modelo():
    """El modelo con las herramientas "atadas" (bind_tools): así sabe qué puede pedir."""
    global _modelo, ORIGEN
    if _modelo is None:
        simulado = AgenteSimulado()
        reales = modelos_reales(temperatura=0) if detectar_proveedor() else []
        if not reales:
            _modelo, ORIGEN = simulado, "SIMULACIÓN (sin API key)"
        else:
            con_herramientas = [m.bind_tools(TODAS) for _, m in reales]
            _modelo = con_plan_b(con_herramientas, plan_final=simulado)
            ORIGEN = describir([etiqueta for etiqueta, _ in reales], "simulación")
    return _modelo


def texto(mensaje) -> str:
    """El texto de un mensaje. Algunos modelos (Gemini 3) devuelven una lista de partes en vez de un str."""
    contenido = mensaje.content
    if isinstance(contenido, str):
        return contenido
    return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in contenido)


# ── Los NODOS: funciones que reciben el estado y devuelven lo que cambia ────

def nodo_agente(estado: EstadoAgente) -> dict:
    """PENSAR: el modelo lee la charla y decide si pide una herramienta o ya responde."""
    if estado["iteraciones"] >= MAX_ITERACIONES:  # ✋ control 1: corta los loops
        return {"messages": [AIMessage(content=LIMITE_ALCANZADO)]}
    respuesta = _obtener_modelo().invoke([SystemMessage(content=PROMPT_AGENTE)] + estado["messages"])
    return {"messages": [respuesta], "iteraciones": estado["iteraciones"] + 1}


def nodo_revision_humana(estado: EstadoAgente) -> dict:
    """
    ✋ control 2: el modelo pidió una herramienta de ALTO RIESGO. No se ejecuta: el grafo se PAUSA
    con interrupt() y queda guardado (checkpointer) hasta que una persona decide.
    Cuando decide, el grafo sigue desde acá: interrupt() devuelve la decisión.
    """
    respuestas = []
    herramientas = {h.name: h for h in TODAS}
    for pedido in estado["messages"][-1].tool_calls:
        if pedido["name"] in NOMBRES_ALTO_RIESGO:
            decision = interrupt({
                "herramienta": pedido["name"],
                "argumentos": pedido["args"],
                "motivo": "Acción de alto riesgo (actuador): NOR-APROB exige la aprobación del Jefe de Administración.",
            })
            if decision.get("aprobada"):
                registro = registrar_excepcion(pedido["args"]["cuit"], pedido["args"]["pedido"], decision["aprobador"])
                resultado = {"estado": "APROBADA", "aprobador": decision["aprobador"], "numero": registro["numero"]}
            else:
                resultado = {"estado": "RECHAZADA", "aprobador": decision.get("aprobador"),
                             "motivo": decision.get("motivo")}
            contenido = json.dumps(resultado, ensure_ascii=False)
        else:  # si en la misma vuelta pidió también un sensor, se ejecuta normal
            contenido = herramientas[pedido["name"]].invoke(pedido["args"])
        respuestas.append(ToolMessage(content=contenido, tool_call_id=pedido["id"], name=pedido["name"]))
    return {"messages": respuestas}


# ── Las ARISTAS: quién sigue después del agente ─────────────────────────────

def debe_continuar(estado: EstadoAgente) -> str:
    """La arista CONDICIONAL. La decide el código mirando lo que pidió el modelo."""
    pedidos = getattr(estado["messages"][-1], "tool_calls", None)
    if not pedidos:
        return END                                   # no pidió herramientas: ya respondió
    if any(p["name"] in NOMBRES_ALTO_RIESGO for p in pedidos):
        return "revision_humana"                     # pidió algo de alto riesgo → humano
    return "herramientas"                            # pidió sensores → se ejecutan


def construir_grafo():
    grafo = StateGraph(EstadoAgente)
    grafo.add_node("agente", nodo_agente)
    grafo.add_node("herramientas", ToolNode(SENSORES))      # ejecuta las herramientas que pidió el modelo
    grafo.add_node("revision_humana", nodo_revision_humana)
    grafo.add_edge(START, "agente")
    grafo.add_conditional_edges("agente", debe_continuar,
                                {"herramientas": "herramientas", "revision_humana": "revision_humana", END: END})
    grafo.add_edge("herramientas", "agente")                # después de actuar, vuelve a pensar (ReAct)
    grafo.add_edge("revision_humana", "agente")
    # El checkpointer guarda el estado de cada conversación (thread_id): permite pausar y retomar,
    # y que el agente recuerde lo que se habló antes en la misma conversación.
    return grafo.compile(checkpointer=InMemorySaver())


GRAFO = construir_grafo()


# ── Lo que usan el workflow, la API y app.py ─────────────────────────────────

def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": 4 * MAX_ITERACIONES}


def registro_de_decisiones(mensajes: list) -> list[dict]:
    """✋ control 3: qué herramientas usó, en qué orden, con qué argumentos y qué devolvieron."""
    resultados = {m.tool_call_id: texto(m) for m in mensajes if isinstance(m, ToolMessage)}
    registro = []
    for m in mensajes:
        for pedido in getattr(m, "tool_calls", None) or []:
            registro.append({"herramienta": pedido["name"], "argumentos": pedido["args"],
                             "resultado": resultados.get(pedido["id"], "⏸ esperando decisión humana")})
    return registro


def quien_respondio(mensajes: list) -> list[str]:
    """Qué modelo contestó cada vuelta. Con plan B, puede no ser el primero de la cadena:
    si Gemini dio error (429, timeout), la vuelta la contestó el respaldo."""
    return [m.response_metadata.get("model_name", "?") for m in mensajes
            if isinstance(m, AIMessage) and m.content != LIMITE_ALCANZADO]


def _origen_real(vueltas: list[str]) -> str:
    """'gemini-2.5-flash' si contestó siempre el mismo; 'gemini-2.5-flash + simulación' si hubo plan B."""
    distintos = list(dict.fromkeys(vueltas))
    return " + ".join(distintos) if distintos else ORIGEN


def resultado(thread_id: str) -> dict:
    """El estado de una conversación, listo para mostrar."""
    foto = GRAFO.get_state(_config(thread_id))
    mensajes = foto.values.get("messages", [])
    ultimo_humano = max((i for i, m in enumerate(mensajes) if isinstance(m, HumanMessage)), default=0)
    turno = mensajes[ultimo_humano:]
    vueltas = quien_respondio(turno)
    base = {"thread_id": thread_id, "origen": _origen_real(vueltas), "configurado": ORIGEN,
            "respondio_cada_vuelta": vueltas, "registro": registro_de_decisiones(turno),
            "iteraciones": foto.values.get("iteraciones", 0)}

    pausas = [i.value for i in getattr(foto, "interrupts", ())]
    if pausas:
        return {**base, "estado": "ESPERANDO_DECISION", "pendiente": pausas[0], "respuesta": None}

    respuesta = texto(turno[-1]) if turno and isinstance(turno[-1], AIMessage) else ""
    derivar = (not respuesta.strip()) or SIN_INFORMACION in respuesta or respuesta == LIMITE_ALCANZADO
    return {**base, "estado": "DERIVADO" if derivar else "RESPONDIDA", "respuesta": respuesta}


def consultar(consulta: str, thread_id: Optional[str] = None) -> dict:
    """Un turno de conversación. Con el mismo thread_id, el agente recuerda lo anterior."""
    thread_id = thread_id or uuid.uuid4().hex[:12]
    _obtener_modelo()
    try:
        GRAFO.invoke({"messages": [HumanMessage(content=consulta)], "iteraciones": 0}, _config(thread_id))
    except Exception as e:  # todos los modelos fallaron: no inventamos, derivamos
        return {"thread_id": thread_id, "origen": ORIGEN, "estado": "DERIVADO", "registro": [],
                "respuesta": None, "error": f"{type(e).__name__}: {e}"[:300]}
    return resultado(thread_id)


def decidir(thread_id: str, aprobada: bool, aprobador: str, motivo: Optional[str] = None) -> dict:
    """La persona decide sobre la acción de alto riesgo, y el grafo sigue desde donde se pausó."""
    if resultado(thread_id)["estado"] != "ESPERANDO_DECISION":
        raise ValueError("Esta conversación no tiene ninguna acción esperando una decisión")
    if not aprobada and not motivo:
        raise ValueError("Un rechazo necesita un motivo para poder comunicarlo")
    GRAFO.invoke(Command(resume={"aprobada": aprobada, "aprobador": aprobador, "motivo": motivo}),
                 _config(thread_id))
    return resultado(thread_id)


def dibujar_grafo() -> str:
    """El grafo en formato Mermaid (se pega en https://mermaid.live o se ve en GitHub)."""
    return GRAFO.get_graph().draw_mermaid()
