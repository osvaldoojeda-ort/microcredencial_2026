"""
Las herramientas del AGENTE (Clase 6): funciones de las clases anteriores, envueltas con @tool.

    @tool convierte una función en algo que el modelo PUEDE PEDIR usar. Lo que el modelo lee
    para decidir cuándo usarla es:
        · el NOMBRE de la función
        · el DOCSTRING (la descripción)
        · los PARÁMETROS con sus tipos
    Por eso los docstrings de este archivo están escritos para el modelo, no para el programador:
    un docstring vago = un agente que usa mal la herramienta.

    Herramienta                       Reusa (de qué clase)                 Tipo        Riesgo
    ───────────────────────────────────────────────────────────────────────────────────────────
    consultar_distribuidor            reglas.validar_cuit (3) +            SENSOR      bajo
                                      herramientas.consultar_sistema (4)
    calcular_condiciones              reglas.determinar_condiciones (4)    SENSOR      bajo
    buscar_normativa                  base_conocimiento.buscar (5)         SENSOR      bajo
    buscar_telas                      base_conocimiento.buscar (5)         SENSOR      bajo
    solicitar_excepcion_comercial     herramientas.registrar_excepcion (6) ACTUADOR    ALTO → humano

Las herramientas devuelven TEXTO (JSON): es lo que el modelo lee como "observación".
"""

import json

from langchain_core.tools import tool

from .base_conocimiento import abrir, buscar
from .herramientas import consultar_sistema_gestion
from .reglas import determinar_condiciones, validar_cuit

SIN_INFORMACION = "No tengo información oficial sobre esa consulta."


def _json(datos) -> str:
    return json.dumps(datos, ensure_ascii=False)


# ── Sensores: solo leen. El agente las puede usar solo ──────────────────────

@tool
def consultar_distribuidor(cuit: str) -> str:
    """Consulta en el sistema de gestión de Ortelana si un CUIT ya es cliente, su antigüedad en meses
    y si tiene deuda vencida. Usala cuando el distribuidor da su CUIT y la respuesta depende de su
    situación (categoría, deuda, cuenta corriente). El CUIT va con formato XX-XXXXXXXX-X."""
    valido, motivo = validar_cuit(cuit)
    if not valido:
        return _json({"error": f"CUIT inválido: {motivo}. Pedile al distribuidor que lo revise."})
    return _json({"cuit": cuit, **consultar_sistema_gestion(cuit)})


@tool
def calcular_condiciones(cuit: str, facturacion_anual: float) -> str:
    """Calcula la categoría (A, B o C), el plazo máximo de cuenta corriente y el límite de crédito que
    le corresponden a un distribuidor según la normativa. Necesita el CUIT y la facturación anual en
    pesos (por ejemplo 400 millones = 400000000). Es la ÚNICA forma válida de saber qué condiciones
    le tocan a alguien: nunca las deduzcas vos."""
    valido, motivo = validar_cuit(cuit)
    if not valido:
        return _json({"error": f"CUIT inválido: {motivo}"})
    cliente = consultar_sistema_gestion(cuit)
    condiciones = determinar_condiciones(facturacion_anual, cliente)
    return _json({"cuit": cuit, "es_cliente": cliente["es_cliente"],
                  "dias_deuda_vencida": cliente["dias_deuda_vencida"], **condiciones})


@tool
def buscar_normativa(consulta: str) -> str:
    """Busca en la normativa comercial VIGENTE de Ortelana las reglas relacionadas con una consulta:
    flete y zonas, cuotas sin interés, documentación, categorías, deuda, aprobaciones. Devuelve los
    fragmentos con su código (por ejemplo NOR-ZONA) para que los cites. Si no devuelve nada, la
    normativa no cubre el tema. La búsqueda es por SIGNIFICADO: pasale una pregunta completa, con las
    palabras del distribuidor ("¿quién paga el flete hasta Córdoba?"), nunca palabras sueltas ("flete")."""
    documentos = buscar(abrir("normativa"), consulta, filtro={"vigente": True})
    utiles = [{"codigo": d.metadata["id"], "similitud": d.metadata["similitud"], "texto": d.page_content}
              for d in documentos if d.metadata["supera_umbral"]]
    return _json(utiles or {"resultado": SIN_INFORMACION})


@tool
def buscar_telas(consulta: str, solo_en_stock: bool = True) -> str:
    """Busca telas en el catálogo de Ortelana por significado (uso, tacto, temporada: "algo fresco para
    vestidos", "abrigada para camperas"). Pasale una frase completa que describa lo que busca, no una
    palabra suelta. Por defecto devuelve solo las que tienen stock. Informa SI hay stock, pero NO la
    cantidad: las cantidades y reservas las confirma el área de ventas."""
    filtro = {"en_stock": True} if solo_en_stock else None
    documentos = buscar(abrir("telas"), consulta, filtro=filtro)
    utiles = [{"tela": d.metadata["titulo"], "id": d.metadata["id"], "en_stock": d.metadata["en_stock"],
               "sucursal": d.metadata["sucursal_disponible"], "descripcion": d.page_content,
               "similitud": d.metadata["similitud"]}
              for d in documentos if d.metadata["supera_umbral"]]
    return _json(utiles or {"resultado": "No encontré telas parecidas a eso en el catálogo."})


# ── Actuador: escribe. El agente lo puede PEDIR, pero lo ejecuta una persona ──

@tool
def solicitar_excepcion_comercial(cuit: str, pedido: str) -> str:
    """Pide una EXCEPCIÓN a la normativa para un distribuidor (más plazo, más límite de crédito, cuenta
    corriente con deuda, etc.). Usala solo si el distribuidor la pide explícitamente y la normativa no
    se la da. No la aprueba el agente: queda en pausa hasta que decide el Jefe de Administración."""
    # Esta función NUNCA se ejecuta sola: el grafo la intercepta en el nodo `revision_humana`
    # (agente.py). Si alguien la llamara directo, no escribe nada.
    return _json({"estado": "requiere aprobación humana", "cuit": cuit, "pedido": pedido})


SENSORES = [consultar_distribuidor, calcular_condiciones, buscar_normativa, buscar_telas]
ALTO_RIESGO = [solicitar_excepcion_comercial]
TODAS = SENSORES + ALTO_RIESGO
NOMBRES_ALTO_RIESGO = {h.name for h in ALTO_RIESGO}
