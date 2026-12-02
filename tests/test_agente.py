"""
Pruebas del agente (Clase 6). Usan el modelo simulado: no llaman a ninguna API.

Lo que pide el "Test de validación" del teórico:
    ✅ una consulta que necesita dos herramientas distintas, usadas en un orden razonable
    ✅ que no entre en un loop (límite de iteraciones)
    ✅ que se detenga si detecta una acción de alto riesgo
"""

import json

import pytest
from langchain_core.messages import AIMessage

from ortelana import agente
from ortelana.herramientas import EXCEPCIONES_REGISTRADAS
from ortelana.herramientas_agente import (NOMBRES_ALTO_RIESGO, SENSORES, buscar_telas, calcular_condiciones,
                                          consultar_distribuidor)
from ortelana.workflow import registrar_decision_agente, workflow_onboarding

DOS_HERRAMIENTAS = ("Hola, somos Grupo Norte Moda SA, CUIT 30-71402587-9. Facturamos unos 400 millones al año. "
                    "¿Nos corresponden cuotas sin interés?")
EXCEPCION = ("Somos Confecciones Pampa SRL, CUIT 30-71122334-3, ya somos clientes. Por el saldo pendiente nos "
             "dejaron solo al contado. Les pedimos una excepción: que esta temporada nos den 60 días de plazo igual.")


def _herramientas(r):
    return [p["herramienta"] for p in r["registro"]]


# ── Las herramientas (son las funciones de las clases anteriores, con @tool) ──

def test_cada_herramienta_tiene_un_docstring_para_el_modelo():
    """Lo que el modelo lee para decidir es el nombre, la descripción y los parámetros."""
    for herramienta in SENSORES:
        assert len(herramienta.description) > 80, herramienta.name
        assert herramienta.args, herramienta.name


def test_consultar_distribuidor_valida_el_cuit_antes_de_buscar():
    assert "error" in json.loads(consultar_distribuidor.invoke({"cuit": "20-34556789-2"}))
    assert json.loads(consultar_distribuidor.invoke({"cuit": "30-71122334-3"}))["dias_deuda_vencida"] == 45


def test_calcular_condiciones_usa_las_reglas_de_la_clase_4():
    d = json.loads(calcular_condiciones.invoke({"cuit": "30-71402587-9", "facturacion_anual": 400_000_000}))
    assert d["categoria"] == "A" and d["plazo_dias"] == 60


def test_buscar_telas_solo_devuelve_lo_que_tiene_stock():
    telas = json.loads(buscar_telas.invoke({"consulta": "tela abrigada y gruesa para camperas de invierno"}))
    assert telas and all(t["en_stock"] for t in telas)
    assert "Paño de lana" not in [t["tela"] for t in telas]


# ── El ciclo del agente ──────────────────────────────────────────────────────

def test_una_consulta_que_necesita_dos_herramientas():
    """El test de validación del teórico."""
    r = agente.consultar(DOS_HERRAMIENTAS)
    assert r["estado"] == "RESPONDIDA"
    assert set(_herramientas(r)) == {"calcular_condiciones", "buscar_normativa"}
    assert "NOR-01" in r["respuesta"]


def test_la_traza_dice_que_modelo_respondio_cada_vuelta():
    """Con plan B, la etiqueta de la cadena no alcanza: hay que saber quién contestó de verdad."""
    r = agente.consultar(DOS_HERRAMIENTAS)
    assert r["respondio_cada_vuelta"] == ["simulación"] * r["iteraciones"]
    assert r["origen"] == "simulación"


def test_lo_que_no_esta_en_la_normativa_se_deriva():
    r = agente.consultar("¿Aceptan pagos con criptomonedas?")
    assert r["estado"] == "DERIVADO"
    assert _herramientas(r) == ["buscar_normativa"]


def test_el_stock_se_informa_pero_no_se_confirman_cantidades():
    r = agente.consultar("¿Tienen stock de denim azul? Necesito 15 rollos.")
    assert r["estado"] == "RESPONDIDA"
    assert "Denim" in r["respuesta"] and "ventas" in r["respuesta"]


def test_limite_de_iteraciones_corta_los_loops(monkeypatch):
    """Un modelo que pide herramientas para siempre: el código lo corta."""
    class ModeloEnLoop:
        def invoke(self, mensajes):
            return AIMessage(content="", tool_calls=[{"name": "buscar_normativa", "args": {"consulta": "flete"},
                                                      "id": f"loop{len(mensajes)}"}])
    monkeypatch.setattr(agente, "_modelo", ModeloEnLoop())
    r = agente.consultar("¿El flete?")
    assert r["estado"] == "DERIVADO"
    assert r["respuesta"] == agente.LIMITE_ALCANZADO
    assert len(r["registro"]) == agente.MAX_ITERACIONES


# ── Humano en el circuito ────────────────────────────────────────────────────

def test_la_excepcion_pausa_el_grafo_y_no_escribe_nada():
    antes = len(EXCEPCIONES_REGISTRADAS)
    r = agente.consultar(EXCEPCION)
    assert r["estado"] == "ESPERANDO_DECISION"
    assert r["pendiente"]["herramienta"] in NOMBRES_ALTO_RIESGO
    assert len(EXCEPCIONES_REGISTRADAS) == antes            # el actuador NO se ejecutó


def test_rechazar_retoma_el_grafo_sin_escribir():
    r = agente.consultar(EXCEPCION)
    antes = len(EXCEPCIONES_REGISTRADAS)
    final = agente.decidir(r["thread_id"], False, "Jefe", "Tiene deuda vencida (NOR-DEUDA)")
    assert final["estado"] == "RESPONDIDA"
    assert "no fue aprobada" in final["respuesta"]
    assert len(EXCEPCIONES_REGISTRADAS) == antes


def test_aprobar_ejecuta_el_actuador_con_el_nombre_de_quien_aprobo():
    r = agente.consultar(EXCEPCION)
    final = agente.decidir(r["thread_id"], True, "Jefe de Administración")
    assert "aprobó" in final["respuesta"]
    assert EXCEPCIONES_REGISTRADAS[-1]["aprobador"] == "Jefe de Administración"


def test_un_rechazo_necesita_motivo_y_no_se_decide_dos_veces():
    r = agente.consultar(EXCEPCION)
    with pytest.raises(ValueError):
        agente.decidir(r["thread_id"], False, "Jefe")
    agente.decidir(r["thread_id"], False, "Jefe", "No corresponde")
    with pytest.raises(ValueError):
        agente.decidir(r["thread_id"], True, "Jefe")


# ── Dentro del workflow ──────────────────────────────────────────────────────

SIM_EXCEPCION = json.dumps({"intencion": "CONSULTA_NORMATIVA", "razon_social": None, "cuit": "30-71122334-3",
                            "facturacion_anual": None, "plazo_solicitado_dias": None,
                            "categoria_solicitada": None, "documentos_mencionados": []})


def test_el_workflow_deriva_las_consultas_al_agente_y_deja_los_pasos_en_la_traza():
    r = workflow_onboarding(EXCEPCION, SIM_EXCEPCION)
    assert r["estado"] == "ESPERANDO_DECISION"
    assert [p["paso"] for p in r["traza"] if p["tipo"] == "Agente"] == ["A1", "A2"]
    final = registrar_decision_agente(r, False, "Jefe", "No corresponde")
    assert final["estado"] == "RECHAZADA"


def test_el_grafo_tiene_los_nodos_del_teorico():
    mermaid = agente.dibujar_grafo()
    for nodo in ("agente", "herramientas", "revision_humana"):
        assert nodo in mermaid
