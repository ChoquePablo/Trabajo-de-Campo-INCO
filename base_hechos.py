"""
Módulo de Base de Hechos y Memoria de Trabajo del Sistema Experto Gastronómico.

Concentra en un único lugar:
1. Las estructuras de hechos (`Fact`) que utiliza la librería Experta.
2. El catálogo declarativo de hechos observables y deducibles del dominio (A - AO).
3. La gestión de hechos personalizados aprendidos en `conocimiento_aprendido.json`.
4. La clase `BaseDeHechos` para organizar los hechos iniciales, la rotación de platos
   y los hechos finales deducidos en cada consulta.
5. La traducción de los hechos inferidos en explicaciones y recomendaciones operativas.
"""

import collections
import collections.abc
import inspect
import json
import os


def aplicar_parche_compatibilidad_experta():
    """
    Asegura que `experta` y sus dependencias (`frozendict`, `schema`) funcionen
    en Python 3.10 a 3.15 restaurando alias removidos de `collections` e `inspect`.
    """
    atributos_abc = (
        "Mapping",
        "MutableMapping",
        "Iterable",
        "Iterator",
        "MutableSet",
        "Set",
        "Sequence",
        "MutableSequence",
        "Callable",
        "Hashable",
        "Container",
        "Sized",
    )
    for nombre in atributos_abc:
        if not hasattr(collections, nombre) and hasattr(collections.abc, nombre):
            setattr(collections, nombre, getattr(collections.abc, nombre))

    # `inspect.getargspec` fue eliminado en Python 3.11+
    if not hasattr(inspect, "getargspec"):
        arg_spec_cls = collections.namedtuple(
            "ArgSpec", ["args", "varargs", "keywords", "defaults"]
        )

        def _getargspec_compat(func):
            spec = inspect.getfullargspec(func)
            return arg_spec_cls(spec.args, spec.varargs, spec.varkw, spec.defaults)

        inspect.getargspec = _getargspec_compat


aplicar_parche_compatibilidad_experta()

from experta import Fact  # noqa: E402


ARCHIVO_APRENDIZAJE = os.path.join(
    os.path.dirname(__file__),
    "conocimiento_aprendido.json",
)


# ========================================================
# 1. CLASES DE HECHOS PARA LA MEMORIA DE TRABAJO (EXPERTA)
# ========================================================
class Hecho(Fact):
    """Representa un hecho observable o deducido del dominio gastronómico."""
    pass


class MenuSugerido(Fact):
    """Representa un plato concreto recomendado por una regla del sistema."""
    pass


class PlatoUsado(Fact):
    """Registra un plato ya servido previamente para evitar repetir el menú principal."""
    pass


class MenuPrincipalDefinido(Fact):
    """Marca de control que indica que ya se seleccionó el plato principal del día."""
    pass


# ========================================================
# 2. CATÁLOGO DE HECHOS ORIGINALES DEL DOMINIO (A - AO)
# ========================================================
DESCRIPCION_HECHOS = {
    "A": "Es Lunes, Martes o Miércoles",
    "B": "Hay oferta de cortes de carne (pieza entera) en el frigorífico",
    "C": "El clima es frío",
    "D": "Se compra la pieza de carne entera",
    "E": "Se clasifica como un ingrediente versátil",
    "F": "Se planifican al menos dos platos diferentes (ej. guiso y bifes)",
    "G": "La ayudante de cocina avisa que no asiste",
    "H": "La cocina, espacios y ollas NO están limpios a primera hora",
    "I": "Se retrasa el inicio de la elaboración (Lucía debe limpiar sola)",
    "J": "El menú planificado requiere demasiado tiempo de elaboración relativo",
    "K": "Se descarta el menú diario estándar (ej. el guiso)",
    "L": "Se activa el protocolo de contingencia por imprevisto/demora",
    "M": "Se congela la carne un poco para filetear y reducir desperdicios",
    "N": "Se filetea la carne en la cocina",
    "O": "Se preparan minutas de cocción rápida",
    "P": "Se necesita preparar arroz para tener de reserva en la heladera",
    "Q": "No se le agrega cebolla ni verduras frescas al arroz",
    "R": "El margen de ganancia aumenta",
    "S": "El cliente recibe el menú rápido y no se echa a perder la guarnición",
    "T": "El clima es cálido / verano",
    "U": "Se descartan menús calientes",
    "V": "Se sugieren comidas frescas",
    "W": "El cliente tiene restricciones alimentarias",
    "Y": "Se prepara menú paralelo básico",
    "Z": "Se ofrece un plato de entrada rápido (sopa)",
    "AA": "Se sugiere al cliente agendar el número para reservar por mensaje",
    "AB": "Se enciende la plancha o freidora de forma anticipada",
    "AC": "Se inicia una charla con el cliente para distraerlo mientras se cocina",
    "AD": "Se planifica un plato de olla de alto volumen (ej. Locro)",
    "AE": "Se ocupan todas las hornallas de la cocina simultáneamente",
    "AF": "Se observa el precio de los vegetales en el mercado",
    "AG": "Se compra y reserva esa verdura si el precio es bajo",
    "AH": "Se deshuesa/prepara una parte para el menú actual (ej. pechuga para suprema)",
    "AI": "Se guarda otra parte de la pieza para el menú del día siguiente (ej. cuartos traseros)",
    "AJ": "Aumenta la demanda de platos de olla (guisos, lentejas, locro)",
    "AK": "Se descartan las comidas frías o la milanesa estándar como menú principal",
    "AL": "Se utiliza equipamiento de gran volumen (ollas grandes)",
    "AM": "Se calcula un rendimiento masivo (entre 50 y 70 platos por preparación)",
    "AO": "Se aprovechan cortes de oferta con hueso específicos para caldos (ej. osobuco/puchero)",
}

HECHOS_BASE_ORIGINALES = frozenset(DESCRIPCION_HECHOS.keys())

CODIGOS_FALTA_DE_TIEMPO = frozenset({"G", "H", "I", "J", "K", "L"})


# ========================================================
# 3. PERSISTENCIA Y CATÁLOGO DE HECHOS APRENDIDOS
# ========================================================
def _estructura_aprendizaje_vacia():
    return {"hechos_personalizados": {}, "reglas_platos": []}


def cargar_conocimiento_aprendido():
    """Lee desde disco los hechos personalizados y reglas aprendidas."""
    if not os.path.exists(ARCHIVO_APRENDIZAJE):
        return _estructura_aprendizaje_vacia()
    try:
        with open(ARCHIVO_APRENDIZAJE, "r", encoding="utf-8") as archivo:
            data = json.load(archivo)
        if "hechos_personalizados" not in data:
            data["hechos_personalizados"] = {}
        if "reglas_platos" not in data:
            data["reglas_platos"] = []
        return data
    except Exception:
        return _estructura_aprendizaje_vacia()


def guardar_conocimiento_aprendido(data):
    """Guarda en formato JSON los hechos personalizados y reglas aprendidas."""
    with open(ARCHIVO_APRENDIZAJE, "w", encoding="utf-8") as archivo:
        json.dump(data, archivo, ensure_ascii=False, indent=2)


def obtener_catalogo_hechos_completo():
    """Combina los hechos originales (A - AO) con los hechos personalizados aprendidos."""
    catalogo = dict(DESCRIPCION_HECHOS)
    aprendido = cargar_conocimiento_aprendido()
    catalogo.update(aprendido.get("hechos_personalizados", {}))
    return catalogo


def registrar_hecho_personalizado(data, codigo, descripcion):
    """
    Registra un nuevo hecho personalizado en el diccionario `data`,
    protegiendo siempre los códigos base originales (A - AO).
    """
    if codigo and codigo not in HECHOS_BASE_ORIGINALES:
        descripcion_limpia = descripcion.strip() or f"Condición personalizada {codigo}"
        data["hechos_personalizados"][codigo] = descripcion_limpia


def limpiar_hechos_personalizados_huerfanos(data):
    """Elimina hechos personalizados que ya no estén asociados a ninguna regla aprendida."""
    codigos_en_uso = {regla.get("condicion_codigo") for regla in data.get("reglas_platos", [])}
    data["hechos_personalizados"] = {
        codigo: desc
        for codigo, desc in data.get("hechos_personalizados", {}).items()
        if codigo in codigos_en_uso
    }


# ========================================================
# 4. GESTIÓN DE LA BASE DE HECHOS DE UNA CONSULTA
# ========================================================
def traducir_respuestas_a_hechos(datos):
    """
    Convierte las respuestas de la entrevista del usuario en una lista ordenada
    de códigos de hechos iniciales del dominio.
    """
    hechos = []

    if datos.get("inicio_semana"):
        hechos.append("A")

    if datos.get("oferta_carne"):
        hechos.append("B")

    clima = datos.get("clima")
    if clima == "frio":
        hechos.append("C")
    elif clima == "calido":
        hechos.append("T")

    equipo = datos.get("equipo")
    if equipo == "falta_ayudante":
        hechos.append("G")
    elif equipo == "demora_urgente":
        hechos.append("L")

    if datos.get("restriccion"):
        hechos.append("W")

    for hecho_extra in datos.get("hechos_extra") or []:
        if hecho_extra not in hechos:
            hechos.append(hecho_extra)

    return hechos


def extraer_codigos_hechos_validos(facts_experta):
    """Filtra la memoria de trabajo de Experta devolviendo solo códigos de hechos válidos."""
    catalogo_valido = obtener_catalogo_hechos_completo()
    return [
        fact["codigo"]
        for fact in facts_experta.values()
        if "codigo" in fact and fact["codigo"] in catalogo_valido
    ]


class BaseDeHechos:
    """
    Encapsula el estado de la Base de Hechos para una sesión de consulta:
    - Hechos iniciales observados.
    - Platos ya utilizados en la rotación.
    - Hechos finales presentes en la Memoria de Trabajo tras la inferencia.
    """

    def __init__(self, hechos_iniciales=None, platos_usados=None):
        self.hechos_iniciales = list(dict.fromkeys(hechos_iniciales or []))
        self.platos_usados = list(platos_usados or [])
        self.hechos_finales = []

    @classmethod
    def desde_entrevista(cls, datos, platos_usados=None):
        """Crea una BaseDeHechos directamente a partir de las respuestas del formulario."""
        codigos = traducir_respuestas_a_hechos(datos)
        return cls(hechos_iniciales=codigos, platos_usados=platos_usados)

    def agregar_hecho(self, codigo):
        """Incorpora un código de hecho inicial evitando duplicados."""
        if codigo and codigo not in self.hechos_iniciales:
            self.hechos_iniciales.append(codigo)

    def reiniciar_rotacion_platos(self):
        """Vacía el historial de platos usados en esta base de hechos."""
        self.platos_usados = []

    def obtener_instancias_experta(self):
        """Genera las instancias `Fact` listas para declararse en el motor Experta."""
        instancias = [Hecho(codigo=cod) for cod in self.hechos_iniciales]
        for plato in self.platos_usados:
            instancias.append(PlatoUsado(plato=plato))
        return instancias

    def registrar_hechos_finales(self, facts_experta):
        """Actualiza y devuelve la lista limpia de hechos deducidos tras correr el motor."""
        self.hechos_finales = extraer_codigos_hechos_validos(facts_experta)
        return list(self.hechos_finales)

    def hubo_contingencia_automatica(self):
        """Indica si el protocolo de contingencia (L) fue deducido sin haber sido ingresado."""
        return "L" in self.hechos_finales and "L" not in self.hechos_iniciales

    @staticmethod
    def describir_hecho(codigo):
        """Devuelve la descripción legible en español de un código de hecho."""
        catalogo = obtener_catalogo_hechos_completo()
        return catalogo.get(codigo, f"Hecho {codigo}")


# ========================================================
# 5. INTERPRETACIÓN DE HECHOS DEDUCIDOS PARA EL MENÚ
# ========================================================
# Cada tupla define: (regla, etiqueta_hecho, codigos_que_la_activan, explicacion_experta)
REGLAS_EXPLICACION_HECHOS = {
    "insumos_y_cortes": [
        (
            "R1",
            "D",
            ("D",),
            "Comprar la pieza de carne entera en el frigorífico aprovechando que es inicio de semana (Lun-Mié) y hay oferta.",
        ),
        (
            "R2",
            "E",
            ("E",),
            "Clasificar la pieza comprada como un 'ingrediente versátil' apto para múltiples preparaciones.",
        ),
        (
            "R3",
            "F",
            ("F",),
            "Planificar al menos dos platos diferentes a partir de la pieza (ej. guiso y bifes).",
        ),
        (
            "R9",
            "M",
            ("M",),
            "Congelar la carne un poco antes de cortarla para facilitar el fileteado y reducir desperdicios.",
        ),
        (
            "R10",
            "N",
            ("N",),
            "Filetear la carne directamente en la cocina.",
        ),
        (
            "R14",
            "R",
            ("R",),
            "Aprovechar el rendimiento del fileteado propio: el margen de ganancia aumenta.",
        ),
        (
            "R26",
            "AH + AI",
            ("AH", "AI"),
            "Deshuesar/preparar una parte para el menú actual (ej. pechuga para suprema) y guardar/freezar otra parte para el menú del día siguiente (ej. cuartos traseros).",
        ),
        (
            "R12",
            "P",
            ("P",),
            "Preparar arroz blanco para tener de reserva en la heladera.",
        ),
        (
            "R13",
            "Q",
            ("Q",),
            "NO agregar cebolla ni verduras frescas al arroz de reserva para que no fermente ni se eche a perder.",
        ),
        (
            "R31",
            "AO",
            ("AO",),
            "Aprovechar cortes de oferta con hueso específicos para caldos y sopas (ej. osobuco o puchero).",
        ),
        (
            "R24",
            "AF",
            ("AF",),
            "Observar y monitorear el precio de los vegetales en el mercado (ej. espinaca).",
        ),
        (
            "R25",
            "AG",
            ("AG",),
            "Comprar y reservar esa verdura si el precio es bajo para asegurar la vianda especial.",
        ),
    ],
    "cocina_y_equipamiento": [
        (
            "R4",
            "H",
            ("H",),
            "Atención: la cocina, espacios y ollas NO están limpios a primera hora por ausencia de la ayudante.",
        ),
        (
            "R5",
            "I",
            ("I",),
            "Reorganizar cronograma: se retrasa el inicio de la elaboración porque Lucía debe limpiar sola.",
        ),
        (
            "R6",
            "J",
            ("J",),
            "El menú planificado de varios platos requiere demasiado tiempo de elaboración relativo frente al retraso.",
        ),
        (
            "R8",
            "L",
            ("L",),
            "Activar el protocolo de contingencia por imprevisto/demora en la cocina.",
        ),
        (
            "R20",
            "AB",
            ("AB",),
            "Encender la plancha o freidora de forma anticipada para agilizar la salida de minutas.",
        ),
        (
            "R27",
            "AJ",
            ("AJ",),
            "Prever aumento en la demanda de platos de olla (guisos, lentejas, locro) por el frío.",
        ),
        (
            "R22",
            "AD",
            ("AD",),
            "Planificar un plato de olla de alto volumen (ej. Locro).",
        ),
        (
            "R29",
            "AL",
            ("AL",),
            "Utilizar equipamiento de gran volumen (ollas grandes).",
        ),
        (
            "R30",
            "AM",
            ("AM",),
            "Calcular un rendimiento masivo de entre 50 y 70 platos por preparación.",
        ),
        (
            "R23",
            "AE",
            ("AE",),
            "Organizar el espacio previendo que se ocuparán todas las hornallas de la cocina simultáneamente.",
        ),
    ],
    "clientes_y_servicio": [
        (
            "R18",
            "Z",
            ("Z",),
            "Ofrecer un plato de entrada rápido (sopa) al cliente mientras sale el plato principal.",
        ),
        (
            "R21",
            "AC",
            ("AC",),
            "Iniciar una charla con el cliente en mostrador para distraerlo mientras se termina de cocinar.",
        ),
        (
            "R15",
            "S",
            ("S",),
            "Entregar el menú rápido al cliente asegurando que no se eche a perder la guarnición.",
        ),
        (
            "R19",
            "AA",
            ("AA",),
            "Sugerir al cliente agendar el número de contacto para reservar por mensaje en el futuro.",
        ),
        (
            "R17",
            "Y",
            ("Y",),
            "Preparar un menú paralelo básico adaptado al cliente con restricciones alimentarias.",
        ),
        (
            "R16",
            "V",
            ("V",),
            "Sugerir activamente comidas frescas a los clientes durante la jornada de calor.",
        ),
    ],
}


def construir_menu_recomendado(hechos_fin, platos_aprendidos=None, hechos_iniciales=None, menus_reglas=None):
    """
    Traduce los hechos finales de la Base de Hechos y los menús sugeridos por el motor en:
    1. Tarjetas de platos recomendados para la jornada.
    2. Recomendaciones operativas agrupadas por área (insumos, cocina, servicio).
    3. Platos descartados junto con su justificación experta.
    """
    hechos_presentes = set(hechos_fin)
    hechos_entrada = set(hechos_iniciales or [])
    hay_falta_de_tiempo = bool(CODIGOS_FALTA_DE_TIEMPO & hechos_presentes)

    platos = []
    descartados = []
    tips_operativos = []
    recomendaciones_experta = {
        "insumos_y_cortes": [],
        "cocina_y_equipamiento": [],
        "clientes_y_servicio": [],
    }

    # A. Platillos decididos por las reglas del motor
    for menu in menus_reglas or []:
        descripcion_defecto = (
            f"Plato: {menu['plato']}. Guarnición: {menu['guarnicion']}. ({menu['motivo']})"
        )
        platos.append(
            {
                "nombre": menu.get("nombre") or f"{menu['plato']} — {menu['guarnicion']}",
                "plato": menu["plato"],
                "guarnicion": menu["guarnicion"],
                "es_principal": menu.get("es_principal", True),
                "icono": menu.get("icono", "utensils"),
                "categoria": menu["categoria"],
                "tiempo": menu.get("tiempo", "25 min"),
                "rendimiento": menu.get("rendimiento", "35 a 45 viandas"),
                "descripcion": menu.get("descripcion") or descripcion_defecto,
                "tip": menu.get("tip") or menu["motivo"],
                "regla_origen": menu["regla"],
            }
        )

    if ("AD" in hechos_presentes or "AJ" in hechos_presentes) and hay_falta_de_tiempo:
        descartados.append(
            "<b>Platos de olla de larga cocción (Puchero R35, Guiso R36, Locro R37) descartados hoy por demora:</b> "
            "aunque hace frío (C), el retraso en cocina / falta de ayudante activa las reglas de contingencia (R33/R34) "
            "priorizando minutas rápidas con arroz de reserva y sopa caliente de entrada."
        )

    # B. Recomendaciones operativas según los hechos deducidos
    for grupo, definiciones in REGLAS_EXPLICACION_HECHOS.items():
        for regla_id, etiqueta_hecho, codigos_requeridos, texto in definiciones:
            if any(codigo in hechos_presentes for codigo in codigos_requeridos):
                recomendaciones_experta[grupo].append(
                    {"regla": regla_id, "hecho": etiqueta_hecho, "texto": texto}
                )

        # Aviso contextual cuando hay oferta de carne (B) fuera de Lunes-Miércoles (no A)
        if grupo == "insumos_y_cortes" and "B" in hechos_entrada and "A" not in hechos_entrada:
            recomendaciones_experta["insumos_y_cortes"].append(
                {
                    "regla": "R1 (Condición A+B)",
                    "hecho": "B sin A",
                    "texto": (
                        "Hay oferta de pieza entera (B), pero hoy es Jueves a Domingo (no se cumple A). "
                        "Según R1, la pieza entera se compra de Lunes a Miércoles para poder usar una parte "
                        "hoy y guardar el resto para el día siguiente."
                    ),
                }
            )

    # C. Platos descartados según los hechos deducidos
    if "K" in hechos_presentes:
        descartados.append(
            "<b>Se descarta el menú diario estándar de cocción larga (ej. el guiso):</b> "
            "no dan los tiempos por la limpieza inicial sin ayudante (Regla R7 - Hecho K)."
        )
    if "U" in hechos_presentes:
        descartados.append(
            "<b>Se descartan los menús calientes:</b> "
            "jornada de clima cálido / verano (Regla R16 - Hecho U)."
        )
    if "AK" in hechos_presentes and not hay_falta_de_tiempo:
        descartados.append(
            "<b>Se descartan las comidas frías o la milanesa estándar como menú principal:</b> "
            "alta demanda de platos de olla por el frío (Regla R28 - Hecho AK)."
        )

    for grupo in recomendaciones_experta.values():
        for item in grupo:
            tips_operativos.append(f"<b>[{item['regla']}]</b> {item['texto']}")

    return {
        "platos": platos,
        "descartados": descartados,
        "tips_operativos": tips_operativos,
        "recomendaciones_experta": recomendaciones_experta,
    }
