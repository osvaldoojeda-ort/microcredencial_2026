"""
Los modelos de chat de LangChain que usan el RAG y el agente, con REINTENTOS y PLAN B.

    Gemini ──falla 2 veces──▶ Groq ──falla──▶ OpenAI ──falla──▶ (plan final)

Es lo que pasó en clase: un modelo deja de existir o se queda sin cuota, y la demo se corta.
Con `with_retry` y `with_fallbacks` (dos métodos que tiene CUALQUIER pieza de LangChain)
la cadena sigue siendo `plantilla | modelo | parser`: solo cambia qué hay adentro de `modelo`.

Solo entran los proveedores que tienen key en el .env. Si no hay ninguno, el que llama
decide qué simulación usar (el RAG y el agente simulan cosas distintas).
"""

from typing import Optional

from .config import nombre_modelo, proveedores_disponibles

TIMEOUT_SEGUNDOS = 60


def _crear_chat(proveedor: str, key: str, temperatura: float):
    """Un modelo de chat de LangChain para un proveedor. Devuelve None si falta la librería."""
    try:
        if proveedor == "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI
            return ChatGoogleGenerativeAI(model=nombre_modelo("gemini"), temperature=temperatura,
                                          google_api_key=key, timeout=TIMEOUT_SEGUNDOS, max_retries=0)
        from langchain_openai import ChatOpenAI  # OpenAI y Groq usan el mismo formato
        extra = {"base_url": "https://api.groq.com/openai/v1"} if proveedor == "groq" else {}
        return ChatOpenAI(model=nombre_modelo(proveedor), temperature=temperatura, api_key=key,
                          timeout=TIMEOUT_SEGUNDOS, max_retries=0, **extra)
    except ImportError:
        return None


def modelos_reales(temperatura: float = 0) -> list[tuple[str, object]]:
    """[(etiqueta, modelo), ...] de cada proveedor con key y librería instalada, en orden de preferencia."""
    modelos = []
    for proveedor, key in proveedores_disponibles():
        chat = _crear_chat(proveedor, key, temperatura)
        if chat is not None:
            modelos.append((f"{proveedor} · {nombre_modelo(proveedor)}", chat))
    return modelos


def con_plan_b(modelos: list, plan_final: Optional[object] = None):
    """
    Encadena los modelos: cada uno con 2 intentos (`with_retry`) y, si falla, el siguiente
    (`with_fallbacks`). `plan_final` es lo último que se prueba (por ejemplo, una simulación).
    """
    piezas = [m.with_retry(stop_after_attempt=2, wait_exponential_jitter=True) for m in modelos]
    if plan_final is not None:
        piezas.append(plan_final)
    if not piezas:
        raise ValueError("No hay ningún modelo para encadenar")
    principal, *respaldos = piezas
    return principal.with_fallbacks(respaldos) if respaldos else principal


def describir(etiquetas: list[str], plan_final: Optional[str] = None) -> str:
    """Texto para la traza: 'LLM (gemini · gemini-2.5-flash → groq · llama...)'."""
    cadena = etiquetas + ([plan_final] if plan_final else [])
    return f"LLM ({' → '.join(cadena)})"
