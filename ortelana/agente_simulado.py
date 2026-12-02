"""
Un "LLM" de mentira para el agente, para poder correr la clase y los tests SIN API key.

⚠️ ESTO NO ES INTELIGENCIA. Son reglas fijas (palabras clave) que imitan lo que haría un modelo
real con function calling: mirar la consulta, pedir UNA herramienta por vuelta, leer el resultado y,
cuando ya no necesita más, responder. Sirve para ver el CICLO del agente (ReAct) funcionando.

Con API key, este archivo no se usa (salvo como último plan B si todos los proveedores fallan).
Con un modelo real, el orden y la elección de herramientas los decide el modelo, y pueden variar.
"""

import json
import re
import uuid

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from .redactor import formatear_pesos

SIN_INFORMACION = "No tengo información oficial sobre esa consulta."

PALABRAS_TELAS = ("tela", "stock", "denim", "rollo", "vestido", "catálogo", "catalogo", "lino", "camperas")
PALABRAS_NORMATIVA = ("flete", "cuota", "papeles", "document", "requisit", "normativa", "pago", "cripto",
                      "financ", "plazo", "categor", "envío", "transporte", "aprueba", "crédito")
PALABRAS_EXCEPCION = ("excepción", "excepcion", "aunque tengamos", "aunque tenga", "ampliar", "subir el límite")


def _texto_de(mensaje) -> str:
    return mensaje.content if isinstance(mensaje.content, str) else str(mensaje.content)


def _facturacion(texto: str):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(millones|palos)", texto)
    return float(m.group(1).replace(",", ".")) * 1_000_000 if m else None


def planificar(consulta: str) -> list[tuple[str, dict]]:
    """Qué herramientas usaría, en orden. Es la "decisión" del agente simulado."""
    t = consulta.lower()
    cuit = re.search(r"\d{2}-\d{8}-\d", consulta)
    facturacion = _facturacion(t)
    plan = []
    if any(p in t for p in PALABRAS_TELAS):
        plan.append(("buscar_telas", {"consulta": consulta}))
    if cuit and facturacion:
        plan.append(("calcular_condiciones", {"cuit": cuit.group(), "facturacion_anual": facturacion}))
    elif cuit:
        plan.append(("consultar_distribuidor", {"cuit": cuit.group()}))
    if cuit and any(p in t for p in PALABRAS_EXCEPCION):
        plan.append(("solicitar_excepcion_comercial", {"cuit": cuit.group(), "pedido": consulta}))
    elif any(p in t for p in PALABRAS_NORMATIVA) or not plan:
        plan.append(("buscar_normativa", {"consulta": consulta}))
    return plan


def _redactar(resultados: dict[str, str]) -> str:
    """La respuesta final, armada con lo que devolvieron las herramientas (sin redactar de verdad)."""
    partes = []
    if "buscar_telas" in resultados:
        telas = json.loads(resultados["buscar_telas"])
        if isinstance(telas, list):
            nombres = ", ".join(t["tela"] for t in telas)
            partes.append(f"Del catálogo, con stock: {nombres}. Las cantidades las confirma el área de ventas.")
        else:
            partes.append(telas["resultado"])
    for nombre in ("calcular_condiciones", "consultar_distribuidor"):
        if nombre in resultados:
            d = json.loads(resultados[nombre])
            if "error" in d:
                partes.append(d["error"])
            elif nombre == "calcular_condiciones":
                partes.append(f"Según tu situación te corresponde categoría {d['categoria']}, "
                              f"{d['plazo_dias']} días de plazo y un límite de {formatear_pesos(d['limite_credito'])} "
                              f"({', '.join(d['reglas_aplicadas'])}).")
            else:
                partes.append(f"En el sistema figurás como {'cliente' if d['es_cliente'] else 'distribuidor nuevo'}"
                              f" con {d['dias_deuda_vencida']} días de deuda vencida.")
    if "solicitar_excepcion_comercial" in resultados:
        d = json.loads(resultados["solicitar_excepcion_comercial"])
        if d.get("estado") == "APROBADA":
            partes.append(f"El Jefe de Administración aprobó la excepción (registro N° {d['numero']}).")
        else:
            partes.append(f"La excepción no fue aprobada: {d.get('motivo', 'sin motivo')}.")
    if "buscar_normativa" in resultados:
        n = json.loads(resultados["buscar_normativa"])
        if isinstance(n, list):
            partes.append(f"Según la normativa vigente ({n[0]['codigo']}): {n[0]['texto']}")
        elif not partes:
            return SIN_INFORMACION
    return " ".join(partes) or SIN_INFORMACION


class AgenteSimulado(BaseChatModel):
    """Imita a un chat model con herramientas: en cada vuelta pide UNA herramienta o responde."""

    @property
    def _llm_type(self) -> str:
        return "agente-simulado"

    def bind_tools(self, tools, **kwargs):
        return self  # las herramientas ya las "conoce" por nombre en planificar()

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        # Solo cuenta lo que pasó DESPUÉS de la última consulta (el turno actual)
        ultimo_humano = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
        consulta = _texto_de(messages[ultimo_humano])
        resultados = {m.name: _texto_de(m) for m in messages[ultimo_humano:] if isinstance(m, ToolMessage)}

        pendientes = [(nombre, args) for nombre, args in planificar(consulta) if nombre not in resultados]
        if pendientes:
            nombre, args = pendientes[0]
            mensaje = AIMessage(content="", tool_calls=[{"name": nombre, "args": args,
                                                         "id": f"sim_{uuid.uuid4().hex[:8]}"}])
        else:
            mensaje = AIMessage(content=_redactar(resultados))
        mensaje.response_metadata["model_name"] = "simulación"   # firma: así la traza sabe quién respondió
        return ChatResult(generations=[ChatGeneration(message=mensaje)])
