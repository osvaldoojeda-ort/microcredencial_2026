"""
Herramientas (tools): funciones de código que el sistema EJECUTA para hacer algo real.

    consultar_sistema_gestion  → SENSOR: solo lee. La usa el workflow (paso 7) y el agente.
    registrar_excepcion        → ACTUADOR (Clase 6): ESCRIBE en el sistema. Riesgo alto: solo se
                                 ejecuta si una persona lo aprueba (ver agente.py, nodo revision_humana).

    ¿Quién decide cuándo se llaman?
        En el workflow → EL DESARROLLADOR (pasos fijos).
        En el agente   → EL MODELO, leyendo el docstring de herramientas_agente.py.

El sistema de gestión real sería una base de datos o una API del ERP. Para la práctica
lo simulamos con un archivo JSON (datos/sistema_gestion.json): la función se usa igual.
"""

import json
from datetime import datetime

from .config import RAIZ_PROYECTO

ARCHIVO_SISTEMA_GESTION = RAIZ_PROYECTO / "datos" / "sistema_gestion.json"


def consultar_sistema_gestion(cuit: str) -> dict:
    """
    Busca un distribuidor por CUIT en el sistema de gestión de Ortelana.
    Devuelve si ya es cliente, su antigüedad en meses y los días de deuda vencida.

    Tipo: SENSOR (solo lee, no modifica nada) → riesgo bajo.
    La base de datos es la AUTORIDAD: el LLM no puede "saber" si alguien debe plata.
    """
    base = json.loads(ARCHIVO_SISTEMA_GESTION.read_text(encoding="utf-8"))
    registro = base.get(cuit)
    if registro is None:
        return {"es_cliente": False, "antiguedad_meses": 0, "dias_deuda_vencida": 0}
    return {"es_cliente": True, **registro}


# El "ERP" donde quedarían escritas las excepciones. En memoria: se pierde al reiniciar.
# En la vida real sería una tabla del sistema de gestión con auditoría.
EXCEPCIONES_REGISTRADAS: list[dict] = []


def registrar_excepcion(cuit: str, pedido: str, aprobador: str) -> dict:
    """
    Registra una excepción comercial aprobada (por ejemplo, plazo o límite fuera de la norma).
    Tipo: ACTUADOR (escribe y compromete plata) → riesgo ALTO. NOR-APROB: solo con aprobación humana.
    """
    registro = {"cuit": cuit, "pedido": pedido, "aprobador": aprobador,
                "fecha": datetime.now().isoformat(timespec="seconds"), "numero": len(EXCEPCIONES_REGISTRADAS) + 1}
    EXCEPCIONES_REGISTRADAS.append(registro)
    return registro
