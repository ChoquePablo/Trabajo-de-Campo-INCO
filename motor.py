"""
Módulo del Motor de Inferencia del Sistema Experto Gastronómico.

Contiene la lógica de inferencia con encadenamiento hacia adelante (`Experta`),
las reglas de producción (`R1`–`R31`, `R33`–`R43` y `RA1+`) y la sincronización
de reglas aprendidas. La Base de Hechos y la Memoria de Trabajo están separadas
en `base_hechos.py`.
"""

import json
import os
import threading

from base_hechos import (
    ARCHIVO_APRENDIZAJE,
    DESCRIPCION_HECHOS,
    HECHOS_BASE_ORIGINALES,
    BaseDeHechos,
    Hecho,
    MenuPrincipalDefinido,
    MenuSugerido,
    PlatoUsado,
    aplicar_parche_compatibilidad_experta,
    cargar_conocimiento_aprendido,
    construir_menu_recomendado,
    extraer_codigos_hechos_validos,
    guardar_conocimiento_aprendido,
    limpiar_hechos_personalizados_huerfanos,
    obtener_catalogo_hechos_completo,
    registrar_hecho_personalizado,
)

# Parche de compatibilidad para Experta en Python 3.10+
aplicar_parche_compatibilidad_experta()

from experta import AND, NOT, OR, KnowledgeEngine, Rule  # noqa: E402

TOTAL_REGLAS_OPERATIVAS = 31
TOTAL_REGLAS_PLATOS = 12

_LOCK_APRENDIZAJE = threading.Lock()


# ========================================================
# PERSISTENCIA DE APRENDIZAJE CONTINUO
# ========================================================
def _generar_codigo_regla_aprendida(regla):
    """Construye las líneas Python del método `@Rule` para una regla aprendida."""
    rid = regla["id"]
    fn_name = f"{rid.lower()}_plato_aprendido"
    cond = regla["condicion_codigo"]
    plato = regla["nombre_plato"]
    guarnicion = regla["descripcion_plato"]
    cat = f"{regla['categoria']} (Aprendido)"
    motivo = f"Condición [{cond}] ({regla['condicion_descripcion']})"
    tiempo = regla.get("tiempo_estimado", "25 min")
    tip = regla.get("consejo_cocina") or motivo

    return [
        "",
        f"    @Rule(Hecho(codigo={json.dumps(cond, ensure_ascii=False)}), salience=-25)",
        f"    def {fn_name}(self):",
        "        self._recomendar_menu(",
        f"            {json.dumps(rid, ensure_ascii=False)},",
        f"            plato={json.dumps(plato, ensure_ascii=False)},",
        f"            guarnicion={json.dumps(guarnicion, ensure_ascii=False)},",
        f"            categoria={json.dumps(cat, ensure_ascii=False)},",
        f"            motivo={json.dumps(motivo, ensure_ascii=False)},",
        "            es_principal=False,",
        '            icono="sparkle",',
        f"            tiempo={json.dumps(tiempo, ensure_ascii=False)},",
        '            rendimiento="Personalizado por Lucía",',
        f"            tip={json.dumps(tip, ensure_ascii=False)},",
        "            prioridad=-25,",
        "        )",
    ]


def sincronizar_reglas_aprendidas_en_codigo(data):
    """
    Escribe o actualiza físicamente las reglas @Rule de los platos aprendidos
    dentro del código fuente de motor.py (entre los marcadores de bloque),
    para que cada plato agregado quede establecido como una regla real en el código.
    """
    ruta_motor = os.path.abspath(__file__)
    if not os.path.exists(ruta_motor):
        return

    with open(ruta_motor, "r", encoding="utf-8") as f:
        codigo = f.read()

    marcador_ini = "    # [" + "INICIO_REGLAS_APRENDIDAS_CODIGO]"
    marcador_fin = "    # [" + "FIN_REGLAS_APRENDIDAS_CODIGO]"
    if marcador_ini not in codigo or marcador_fin not in codigo:
        return

    lineas_bloque = [marcador_ini]
    reglas = data.get("reglas_platos", [])
    if not reglas:
        lineas_bloque.append(
            "    # (Cuando agregues un plato en la Opción 5, su regla @Rule se escribirá aquí automáticamente)"
        )
    else:
        for r in reglas:
            lineas_bloque.extend(_generar_codigo_regla_aprendida(r))

    lineas_bloque.append(marcador_fin)
    nuevo_bloque = "\n".join(lineas_bloque)

    idx_ini = codigo.rindex(marcador_ini)
    idx_fin = codigo.rindex(marcador_fin) + len(marcador_fin)
    nuevo_codigo = codigo[:idx_ini] + nuevo_bloque + codigo[idx_fin:]

    with open(ruta_motor, "w", encoding="utf-8") as f:
        f.write(nuevo_codigo)


def _calcular_siguiente_id_regla(data):
    """Calcula un ID incremental único que nunca se reutiliza aunque se borren reglas."""
    max_num = int(data.get("ultimo_id_num", 0))
    for r in data.get("reglas_platos", []):
        rid = r.get("id", "")
        if rid.startswith("RA") and rid[2:].isdigit():
            max_num = max(max_num, int(rid[2:]))
    nuevo_idx = max_num + 1
    data["ultimo_id_num"] = nuevo_idx
    return f"RA{nuevo_idx}"


def guardar_nuevo_aprendizaje(
    condicion_codigo,
    condicion_descripcion,
    es_hecho_nuevo,
    nombre_plato,
    categoria,
    descripcion_plato,
    tiempo_estimado,
    consejo_cocina,
):
    """Guarda un nuevo hecho y/o regla de recomendación de plato en la base aprendida y escribe la @Rule en motor.py."""
    with _LOCK_APRENDIZAJE:
        data = cargar_conocimiento_aprendido()
        codigo_cond = (condicion_codigo or "C").strip().upper()
        cond_desc_limpia = (condicion_descripcion or "").strip()

        # Proteger los hechos base A-AO para que nunca sean sobreescritos como personalizados
        if es_hecho_nuevo:
            registrar_hecho_personalizado(data, codigo_cond, cond_desc_limpia)

        regla_id = _calcular_siguiente_id_regla(data)
        catalogo = obtener_catalogo_hechos_completo()
        desc_final = (
            catalogo.get(codigo_cond)
            or data["hechos_personalizados"].get(codigo_cond)
            or cond_desc_limpia
            or f"Condición {codigo_cond}"
        )

        nueva_regla = {
            "id": regla_id,
            "condicion_codigo": codigo_cond,
            "condicion_descripcion": desc_final,
            "nombre_plato": (nombre_plato or "").strip(),
            "categoria": (categoria or "Plato Principal").strip(),
            "descripcion_plato": (descripcion_plato or "").strip(),
            "tiempo_estimado": (tiempo_estimado or "").strip() or "25 min",
            "consejo_cocina": (consejo_cocina or "").strip(),
        }
        data["reglas_platos"].append(nueva_regla)

        guardar_conocimiento_aprendido(data)
        sincronizar_reglas_aprendidas_en_codigo(data)
        return nueva_regla


def eliminar_regla_aprendida(regla_id):
    """Elimina una regla aprendida por su ID (o todas si regla_id == 'TODAS'), limpia hechos huérfanos y actualiza motor.py."""
    with _LOCK_APRENDIZAJE:
        data = cargar_conocimiento_aprendido()
        if regla_id == "TODAS":
            data["reglas_platos"] = []
            data["hechos_personalizados"] = {}
        else:
            data["reglas_platos"] = [
                r for r in data["reglas_platos"] if r.get("id") != regla_id
            ]
            limpiar_hechos_personalizados_huerfanos(data)

        guardar_conocimiento_aprendido(data)
        sincronizar_reglas_aprendidas_en_codigo(data)


# ========================================================
# MOTOR DE INFERENCIA (KNOWLEDGE ENGINE + REGLAS @Rule)
# ========================================================
class AsesorVirtualGastronomico(KnowledgeEngine):
    def __init__(self):
        super().__init__()
        self.traza = []            # Explicabilidad (XAI): cadena de reglas disparadas
        self.recomendaciones = []  # Acciones concretas para mostrar a Lucía
        self.menus_sugeridos = []  # Platos recomendados formalmente por reglas R33-R43
        self.platos_aprendidos_disparados = []

    def reset(self, **kwargs):
        """Limpia las listas cada vez que se reinicia el motor."""
        super().reset(**kwargs)
        self.traza = []
        self.recomendaciones = []
        self.menus_sugeridos = []
        self.platos_aprendidos_disparados = []

    def cargar_base_hechos(self, base_hechos: BaseDeHechos):
        """Reinicia el motor y declara en la memoria de trabajo los hechos de BaseDeHechos."""
        self.reset()
        for instancia_fact in base_hechos.obtener_instancias_experta():
            self.declare(instancia_fact)

    def cargar_platos_usados(self, platos):
        """Declara en la memoria de trabajo los platos ya usados para que las reglas R33-R43 roten el menú."""
        for plato in (platos or []):
            self.declare(PlatoUsado(plato=plato))

    def _recomendar_menu(
        self,
        regla_id,
        plato,
        guarnicion,
        categoria,
        motivo,
        es_principal=True,
        icono="utensils",
        tiempo="25 min",
        rendimiento="35 a 45 viandas",
        tip="",
        prioridad=0,
    ):
        """Declara formalmente el hecho MenuSugerido en el motor Experta y lo registra en la traza XAI."""
        self.declare(MenuSugerido(plato=plato, guarnicion=guarnicion, categoria=categoria))
        if es_principal:
            self.declare(MenuPrincipalDefinido())

        tipo_label = "MENÚ PRINCIPAL" if es_principal else "MENÚ COMPLEMENTARIO / PARALELO"
        prio_txt = f" (salience={prioridad})" if prioridad != 0 else ""
        self.registrar_paso(
            regla=f"{regla_id}{prio_txt}",
            explicacion=f"{motivo} -> Decide [{tipo_label}]: '{plato}' con {guarnicion}.",
            recomendacion=f"[{tipo_label} - {regla_id}] Preparar {plato} acompañado de {guarnicion}.",
        )

        self.menus_sugeridos.append(
            {
                "regla": regla_id,
                "plato": plato,
                "guarnicion": guarnicion,
                "categoria": categoria,
                "motivo": motivo,
                "es_principal": es_principal,
                "nombre": f"{plato} — {guarnicion}" if guarnicion else plato,
                "icono": icono,
                "tiempo": tiempo,
                "rendimiento": rendimiento,
                "descripcion": f"Plato: {plato}. Guarnición: {guarnicion}. ({motivo})",
                "tip": tip or motivo,
                "regla_origen": regla_id,
            }
        )

    def registrar_paso(self, regla, explicacion, recomendacion):
        """Método auxiliar para registrar la traza XAI y la recomendación."""
        self.traza.append(f"[{regla}] {explicacion}")
        self.recomendaciones.append(recomendacion)

    def obtener_hechos_finales(self):
        """Devuelve la lista limpia de códigos de hechos en la memoria de trabajo (sin códigos PL_X artificiales)."""
        return extraer_codigos_hechos_validos(self.facts)

    def _evaluar_reglas_aprendidas_en_caliente(self):
        """Evalúa reglas aprendidas en sesión que aún no se hayan disparado como @Rule compiladas."""
        aprendido = cargar_conocimiento_aprendido()
        hechos_actuales = set(self.obtener_hechos_finales())
        reglas_ya_disparadas = {m["regla"] for m in self.menus_sugeridos}

        for regla in aprendido.get("reglas_platos", []):
            rid = regla["id"]
            cond = regla["condicion_codigo"]
            if cond in hechos_actuales and rid not in reglas_ya_disparadas:
                motivo = f"Condición [{cond}] ({regla['condicion_descripcion']})"
                self._recomendar_menu(
                    rid,
                    plato=regla["nombre_plato"],
                    guarnicion=regla["descripcion_plato"],
                    categoria=f"{regla['categoria']} (Aprendido)",
                    motivo=motivo,
                    es_principal=False,
                    icono="sparkle",
                    tiempo=regla.get("tiempo_estimado", "25 min"),
                    rendimiento="Personalizado por Lucía",
                    tip=regla.get("consejo_cocina") or motivo,
                    prioridad=-25,
                )
                self.platos_aprendidos_disparados.append(rid)
                reglas_ya_disparadas.add(rid)

    def run(self, steps=None):
        """Ejecuta el motor Experta y las reglas aprendidas (sin crear hechos PL_X fantasma en la memoria de trabajo)."""
        if steps is None:
            super().run()
        else:
            super().run(steps)
        self._evaluar_reglas_aprendidas_en_caliente()

    # ========================================================
    # RAMA 1: INICIO DE SEMANA Y OFERTA DE CARNE (A + B -> D)
    # ========================================================

    @Rule(Hecho(codigo="A"), Hecho(codigo="B"))
    def r1_comprar_pieza_entera(self):
        self.registrar_paso(
            regla="R1",
            explicacion="Hechos A (Lun-Mié) + B (Oferta carne) -> Genera Hecho D (Comprar pieza entera).",
            recomendacion="Comprar la pieza de carne entera aprovechando la oferta del frigorífico.",
        )
        self.declare(Hecho(codigo="D"))

    @Rule(Hecho(codigo="D"), salience=20)
    def r2_clasificar_versatil(self):
        self.registrar_paso(
            regla="R2",
            explicacion="Hecho D (Pieza entera) -> Genera Hecho E (Ingrediente versátil).",
            recomendacion="Clasificar la pieza comprada como ingrediente versátil para múltiples preparaciones.",
        )
        self.declare(Hecho(codigo="E"))

    @Rule(Hecho(codigo="D"), salience=10)
    def r9_congelar_para_filetear(self):
        self.registrar_paso(
            regla="R9",
            explicacion="Hecho D (Pieza entera) -> Genera Hecho M (Congelar ligeramente para filetear).",
            recomendacion="Congelar un poco la carne antes de cortarla para facilitar el fileteado y reducir desperdicios.",
        )
        self.declare(Hecho(codigo="M"))

    @Rule(Hecho(codigo="M"))
    def r10_filetear_carne(self):
        self.registrar_paso(
            regla="R10",
            explicacion="Hecho M (Carne semicongelada) -> Genera Hecho N (Filetear en cocina).",
            recomendacion="Filetear la pieza de carne directamente en la cocina.",
        )
        self.declare(Hecho(codigo="N"))

    @Rule(Hecho(codigo="N"))
    def r14_aumentar_margen(self):
        self.registrar_paso(
            regla="R14",
            explicacion="Hecho N (Fileteado propio) -> Genera Hecho R (Aumenta margen de ganancia).",
            recomendacion="Aprovechar el rinde del fileteado propio: el margen de ganancia del día aumenta.",
        )
        self.declare(Hecho(codigo="R"))

    # ========================================================
    # CONFLICTO: E (Ingrediente versátil)
    # Orden de ejecución: R3 -> R26
    # ========================================================

    @Rule(Hecho(codigo="E"), salience=20)
    def r3_planificar_dos_platos(self):
        self.registrar_paso(
            regla="R3",
            explicacion="Hecho E (Ingrediente versátil) -> Genera Hecho F (Planificar al menos 2 platos).",
            recomendacion="Planificar al menos dos platos diferentes con la misma pieza (ej. guiso y bifes).",
        )
        self.declare(Hecho(codigo="F"))

    @Rule(Hecho(codigo="E"), salience=10)
    def r26_fraccionar_pieza(self):
        self.registrar_paso(
            regla="R26",
            explicacion="Hecho E (Ingrediente versátil) -> Genera Hechos AH (Parte menú actual) + AI (Guardar parte día siguiente).",
            recomendacion="Deshuesar/preparar una parte para el menú actual (ej. pechuga para suprema) y guardar otra parte para el día siguiente (ej. cuartos traseros).",
        )
        self.declare(Hecho(codigo="AH"))
        self.declare(Hecho(codigo="AI"))

    # ========================================================
    # RAMA 2: AUSENCIA DE AYUDANTE Y RETRASO (G -> H -> I)
    # ========================================================

    @Rule(Hecho(codigo="G"))
    def r4_cocina_no_limpia(self):
        self.registrar_paso(
            regla="R4",
            explicacion="Hecho G (Falta ayudante) -> Genera Hecho H (Cocina y ollas sin limpiar a primera hora).",
            recomendacion="Verificar y acondicionar la cocina, mesadas y ollas antes de comenzar (no están listas a primera hora).",
        )
        self.declare(Hecho(codigo="H"))

    @Rule(Hecho(codigo="H"))
    def r5_retraso_elaboracion(self):
        self.registrar_paso(
            regla="R5",
            explicacion="Hecho H (Cocina sin limpiar) -> Genera Hecho I (Retraso en inicio de elaboración).",
            recomendacion="Reorganizar tiempos: se retrasa el inicio de la elaboración porque Lucía debe limpiar sola.",
        )
        self.declare(Hecho(codigo="I"))

    # ========================================================
    # CONVERGENCIA A CONTINGENCIA: F + I -> J -> K -> L
    # ========================================================

    @Rule(Hecho(codigo="F"), Hecho(codigo="I"))
    def r6_tiempo_insuficiente(self):
        self.registrar_paso(
            regla="R6",
            explicacion="Hechos F (2+ platos) + I (Retraso) -> Genera Hecho J (Menú requiere demasiado tiempo).",
            recomendacion="Evaluar tiempos críticos: el menú planificado requiere demasiado tiempo frente al retraso acumulado.",
        )
        self.declare(Hecho(codigo="J"))

    @Rule(Hecho(codigo="J"))
    def r7_descartar_menu_estandar(self):
        self.registrar_paso(
            regla="R7",
            explicacion="Hecho J (Tiempo excesivo) -> Genera Hecho K (Descartar menú diario estándar).",
            recomendacion="Descartar el menú diario estándar de cocción larga (ej. el guiso).",
        )
        self.declare(Hecho(codigo="K"))

    @Rule(Hecho(codigo="K"))
    def r8_activar_contingencia(self):
        self.registrar_paso(
            regla="R8",
            explicacion="Hecho K (Menú descartado) -> Genera Hecho L (Activar protocolo de contingencia).",
            recomendacion="Activar el protocolo de contingencia por imprevisto/demora.",
        )
        self.declare(Hecho(codigo="L"))

    # ========================================================
    # CONFLICTO: L (Contingencia por demora)
    # Orden de ejecución: R12 -> R11 -> R18 -> R19
    # ========================================================

    @Rule(Hecho(codigo="L"), salience=40)
    def r12_preparar_arroz(self):
        self.registrar_paso(
            regla="R12",
            explicacion="Hecho L (Contingencia por demora) -> Genera Hecho P (Preparar arroz de reserva).",
            recomendacion="Preparar arroz blanco de reserva para tener disponible en la heladera.",
        )
        self.declare(Hecho(codigo="P"))

    @Rule(Hecho(codigo="L"), salience=30)
    def r11_preparar_minutas(self):
        self.registrar_paso(
            regla="R11",
            explicacion="Hecho L (Contingencia por demora) -> Genera Hecho O (Minutas rápidas).",
            recomendacion="Activar preparación de minutas de cocción rápida (milanesas, bifes, costeletas).",
        )
        self.declare(Hecho(codigo="O"))

    @Rule(Hecho(codigo="L"), salience=20)
    def r18_ofrecer_sopa(self):
        self.registrar_paso(
            regla="R18",
            explicacion="Hecho L (Contingencia por demora) -> Genera Hecho Z (Plato de entrada rápido).",
            recomendacion="Ofrecer un plato de entrada rápido (sopa) mientras sale el plato principal.",
        )
        self.declare(Hecho(codigo="Z"))

    @Rule(Hecho(codigo="L"), salience=10)
    def r19_sugerir_reservas(self):
        self.registrar_paso(
            regla="R19",
            explicacion="Hecho L (Contingencia por demora) -> Genera Hecho AA (Reservas por mensaje).",
            recomendacion="Sugerir al cliente agendar el número para reservar su vianda por mensaje en el futuro.",
        )
        self.declare(Hecho(codigo="AA"))

    # ========================================================
    # ENCADENAMIENTO DEL ARROZ (P -> Q)
    # ========================================================

    @Rule(Hecho(codigo="P"))
    def r13_arroz_sin_verduras(self):
        self.registrar_paso(
            regla="R13",
            explicacion="Hecho P (Arroz de reserva) -> Genera Hecho Q (Sin cebolla ni verduras frescas).",
            recomendacion="Cocinar el arroz sin cebolla ni verduras frescas para que se conserve sin echarse a perder.",
        )
        self.declare(Hecho(codigo="Q"))

    # ========================================================
    # CONFLICTO: O (Minutas de cocción rápida)
    # Orden de ejecución: R20 -> R15
    # ========================================================

    @Rule(Hecho(codigo="O"), salience=20)
    def r20_encender_plancha(self):
        self.registrar_paso(
            regla="R20",
            explicacion="Hecho O (Minutas en marcha) -> Genera Hecho AB (Encender plancha/freidora).",
            recomendacion="Encender la plancha o freidora de forma anticipada.",
        )
        self.declare(Hecho(codigo="AB"))

    @Rule(Hecho(codigo="O"), Hecho(codigo="Q"), salience=10)
    def r15_entrega_menu_rapido(self):
        self.registrar_paso(
            regla="R15",
            explicacion="Hechos O + Q (Minutas + Arroz listo) -> Genera Hecho S (Entrega exitosa).",
            recomendacion="Entregar el menú rápido con su guarnición lista al cliente sin riesgo de que se eche a perder.",
        )
        self.declare(Hecho(codigo="S"))

    # ========================================================
    # ENCADENAMIENTO DE LA PLANCHA (AB -> AC)
    # ========================================================

    @Rule(Hecho(codigo="AB"))
    def r21_charla_cliente(self):
        self.registrar_paso(
            regla="R21",
            explicacion="Hecho AB (Plancha encendida) -> Genera Hecho AC (Charla con el cliente).",
            recomendacion="Iniciar una charla con el cliente para distraerlo y ganar tiempo mientras se cocina.",
        )
        self.declare(Hecho(codigo="AC"))

    # ========================================================
    # RAMA 3: CLIMA CÁLIDO / VERANO (T -> U + V)
    # ========================================================

    @Rule(Hecho(codigo="T"))
    def r16_clima_calido(self):
        self.registrar_paso(
            regla="R16",
            explicacion="Hecho T (Clima cálido/verano) -> Genera Hechos U (Descartar menús calientes) + V (Sugerir comidas frescas).",
            recomendacion="Descartar menús calientes pesados y sugerir comidas frescas acordes al verano.",
        )
        self.declare(Hecho(codigo="U"))
        self.declare(Hecho(codigo="V"))

    # ========================================================
    # RAMA 4: CLIMA FRÍO (C)
    # Conflicto en C -> Orden: R27 -> R22 -> R31
    # ========================================================

    @Rule(Hecho(codigo="C"), salience=30)
    def r27_demanda_platos_olla(self):
        self.registrar_paso(
            regla="R27",
            explicacion="Hecho C (Clima frío) -> Genera Hecho AJ (Aumenta demanda de platos de olla).",
            recomendacion="Anticipar mayor demanda de platos de olla (guisos, lentejas, locro).",
        )
        self.declare(Hecho(codigo="AJ"))

    @Rule(Hecho(codigo="C"), salience=20)
    def r22_planificar_plato_masivo(self):
        self.registrar_paso(
            regla="R22",
            explicacion="Hecho C (Clima frío) -> Genera Hecho AD (Planificar plato de olla masivo).",
            recomendacion="Planificar un plato de olla de alto volumen (ej. Locro).",
        )
        self.declare(Hecho(codigo="AD"))

    @Rule(Hecho(codigo="C"), salience=10)
    def r31_comprar_cortes_caldo(self):
        self.registrar_paso(
            regla="R31",
            explicacion="Hecho C (Clima frío) -> Genera Hecho AO (Aprovechar cortes con hueso en oferta).",
            recomendacion="Aprovechar cortes de oferta con hueso específicos para caldos y sopas (ej. osobuco o puchero).",
        )
        self.declare(Hecho(codigo="AO"))

    @Rule(Hecho(codigo="AD"))
    def r23_ocupar_hornallas(self):
        self.registrar_paso(
            regla="R23",
            explicacion="Hecho AD (Plato de olla masivo) -> Genera Hecho AE (Ocupar todas las hornallas).",
            recomendacion="Organizar la cocina previendo que se ocuparán todas las hornallas simultáneamente.",
        )
        self.declare(Hecho(codigo="AE"))

    # ========================================================
    # CONFLICTO: AJ (Aumenta demanda de platos de olla)
    # Orden de ejecución: R28 -> R29
    # ========================================================

    @Rule(Hecho(codigo="AJ"), salience=20)
    def r28_descartar_frias_milanesa(self):
        self.registrar_paso(
            regla="R28",
            explicacion="Hecho AJ (Alta demanda de olla) -> Genera Hecho AK (Descartar frías y milanesa estándar).",
            recomendacion="Descartar las comidas frías o la milanesa estándar como menú principal del día.",
        )
        self.declare(Hecho(codigo="AK"))

    @Rule(Hecho(codigo="AJ"), salience=10)
    def r29_usar_ollas_grandes(self):
        self.registrar_paso(
            regla="R29",
            explicacion="Hecho AJ (Alta demanda de olla) -> Genera Hecho AL (Equipamiento de gran volumen).",
            recomendacion="Preparar y utilizar equipamiento de gran volumen (ollas grandes).",
        )
        self.declare(Hecho(codigo="AL"))

    @Rule(Hecho(codigo="AL"))
    def r30_rendimiento_masivo(self):
        self.registrar_paso(
            regla="R30",
            explicacion="Hecho AL (Ollas grandes) -> Genera Hecho AM (Rendimiento de 50 a 70 platos).",
            recomendacion="Calcular un rendimiento masivo estimado de entre 50 y 70 platos por preparación.",
        )
        self.declare(Hecho(codigo="AM"))

    # ========================================================
    # RAMA 5: CLIENTE CON RESTRICCIONES ALIMENTARIAS (W)
    # ========================================================

    @Rule(Hecho(codigo="W"), salience=20)
    def r17_menu_paralelo(self):
        self.registrar_paso(
            regla="R17",
            explicacion="Hecho W (Restricciones alimentarias) -> Genera Hecho Y (Menú paralelo básico).",
            recomendacion="Preparar un menú paralelo básico adaptado a las restricciones del cliente.",
        )
        self.declare(Hecho(codigo="Y"))

    @Rule(Hecho(codigo="W"), salience=10)
    def r24_observar_precio_vegetales(self):
        self.registrar_paso(
            regla="R24",
            explicacion="Hecho W (Restricciones alimentarias) -> Genera Hecho AF (Observar precio de vegetales).",
            recomendacion="Monitorear el precio de vegetales clave (ej. espinaca) en el mercado.",
        )
        self.declare(Hecho(codigo="AF"))

    @Rule(Hecho(codigo="AF"))
    def r25_comprar_verdura_economica(self):
        self.registrar_paso(
            regla="R25",
            explicacion="Hecho AF (Monitoreo de mercado) -> Genera Hecho AG (Comprar y reservar si el precio es bajo).",
            recomendacion="Comprar y reservar la verdura si el precio es bajo para asegurar la vianda especial.",
        )
        self.declare(Hecho(codigo="AG"))

    # ========================================================
    # CAPA DE REGLAS DE RECOMENDACIÓN DE PLATOS (R33 - R43)
    # Adaptadas de ramaAriel (salience < 0): se evalúan al finalizar
    # la inferencia operativa para decidir los platos del menú.
    # ========================================================

    # --- 1. Contingencia / Minutas rápidas (si hubo demora L o falta de ayudante G/I -> O y Q) ---

    @Rule(
        OR(
            AND(Hecho(codigo="O"), Hecho(codigo="Q")),
            AND(Hecho(codigo="I"), NOT(Hecho(codigo="O"))),
        ),
        NOT(MenuPrincipalDefinido()),
        NOT(PlatoUsado(plato="Milanesas (carne/pollo)")),
        salience=-10,
    )
    def r33_menu_contingencia_milanesas(self):
        self._recomendar_menu(
            "R33",
            plato="Milanesas (carne/pollo)",
            guarnicion="Arroz blanco de reserva (sin verduras)",
            categoria="Minuta / Contingencia",
            motivo="Contingencia o retraso en cocina [L/O/I] y arroz de reserva disponible [Q].",
            es_principal=True,
            icono="utensils",
            tiempo="12 - 15 min",
            rendimiento="Al instante / A demanda",
            tip="Encender plancha/freidora anticipadamente (R20) y usar arroz sin verduras (R13) para que no fermente.",
            prioridad=-10,
        )

    @Rule(
        OR(
            AND(Hecho(codigo="O"), Hecho(codigo="Q")),
            AND(Hecho(codigo="I"), NOT(Hecho(codigo="O"))),
        ),
        NOT(MenuPrincipalDefinido()),
        NOT(PlatoUsado(plato="Bifes a la plancha o Costeletas")),
        salience=-11,
    )
    def r34_menu_contingencia_bifes(self):
        self._recomendar_menu(
            "R34",
            plato="Bifes a la plancha o Costeletas",
            guarnicion="Arroz blanco de reserva (sin verduras)",
            categoria="Minuta / Contingencia",
            motivo="Contingencia activa [L/O/I] rotando plato rápido para no repetir.",
            es_principal=True,
            icono="utensils",
            tiempo="15 min",
            rendimiento="Salida inmediata",
            tip="Ideal para despachar rápido mientras se conversa con el cliente en mostrador (R21).",
            prioridad=-11,
        )

    # --- 2. Clima frío sin contingencia ni retraso (platos de olla) ---

    @Rule(
        Hecho(codigo="C"),
        Hecho(codigo="AO"),
        NOT(Hecho(codigo="L")),
        NOT(Hecho(codigo="I")),
        NOT(MenuPrincipalDefinido()),
        NOT(PlatoUsado(plato="Puchero")),
        salience=-10,
    )
    def r35_menu_frio_puchero(self):
        self._recomendar_menu(
            "R35",
            plato="Puchero",
            guarnicion="Caldo y verduras de olla",
            categoria="Clima Frío (Olla)",
            motivo="Clima frío [C] y cortes con hueso en oferta [AO] sin demoras.",
            es_principal=True,
            icono="soup",
            tiempo="70 min",
            rendimiento="50 a 70 porciones (Olla grande)",
            tip="Excelente margen de ganancia aprovechando ofertas de cortes con hueso para días fríos (R31).",
            prioridad=-10,
        )

    @Rule(
        Hecho(codigo="AD"),
        Hecho(codigo="D"),
        NOT(Hecho(codigo="L")),
        NOT(Hecho(codigo="I")),
        NOT(MenuPrincipalDefinido()),
        NOT(PlatoUsado(plato="Guiso de lentejas o carne")),
        salience=-11,
    )
    def r36_menu_frio_guiso(self):
        self._recomendar_menu(
            "R36",
            plato="Guiso de lentejas o carne",
            guarnicion="Plato único de olla (rendimiento masivo)",
            categoria="Clima Frío (Olla)",
            motivo="Clima frío [AD] aprovechando pieza entera de carne [D].",
            es_principal=True,
            icono="flame",
            tiempo="60 - 75 min",
            rendimiento="50 a 70 porciones (Olla grande)",
            tip="Alta demanda asegurada en días fríos; priorizar por sobre minutas o platos fríos (R27 + R28).",
            prioridad=-11,
        )

    @Rule(
        Hecho(codigo="AD"),
        NOT(Hecho(codigo="L")),
        NOT(Hecho(codigo="I")),
        NOT(MenuPrincipalDefinido()),
        NOT(PlatoUsado(plato="Locro")),
        salience=-12,
    )
    def r37_menu_frio_locro(self):
        self._recomendar_menu(
            "R37",
            plato="Locro",
            guarnicion="Plato único de olla grande",
            categoria="Clima Frío (Olla)",
            motivo="Clima frío [AD] con rotación de menú de alto rendimiento.",
            es_principal=True,
            icono="flame",
            tiempo="90 - 120 min",
            rendimiento="50 a 70 porciones (Olla grande)",
            tip="Usar equipamiento de gran volumen (R29) y prever la ocupación de todas las hornallas simultáneamente (R23).",
            prioridad=-12,
        )

    @Rule(
        Hecho(codigo="AJ"),
        NOT(Hecho(codigo="L")),
        NOT(Hecho(codigo="I")),
        NOT(MenuPrincipalDefinido()),
        NOT(PlatoUsado(plato="Albóndigas o Pastas a la boloñesa")),
        salience=-13,
    )
    def r38_menu_frio_albondigas(self):
        self._recomendar_menu(
            "R38",
            plato="Albóndigas o Pastas a la boloñesa",
            guarnicion="Puré o fideos",
            categoria="Clima Frío",
            motivo="Alta demanda de platos calientes [AJ] rotando opción sin repetir.",
            es_principal=True,
            icono="flame",
            tiempo="45 min",
            rendimiento="40 a 50 porciones",
            tip="Alternativa caliente de alto rendimiento cuando ya se rotaron Puchero, Guiso y Locro.",
            prioridad=-13,
        )

    # --- 3. Clima cálido sin contingencia ---

    @Rule(
        Hecho(codigo="V"),
        NOT(Hecho(codigo="L")),
        NOT(Hecho(codigo="I")),
        NOT(MenuPrincipalDefinido()),
        NOT(PlatoUsado(plato="Milanesas con ensalada")),
        salience=-10,
    )
    def r39_menu_calido_milanesas(self):
        self._recomendar_menu(
            "R39",
            plato="Milanesas con ensalada",
            guarnicion="Ensalada de espinaca y huevo / frescas",
            categoria="Clima Cálido",
            motivo="Clima cálido [T/V]: se descartan guisos y se sugieren platos frescos.",
            es_principal=True,
            icono="leaf",
            tiempo="20 min",
            rendimiento="25 a 35 viandas",
            tip="Reemplaza los guisos calientes en jornadas de calor (R16).",
            prioridad=-10,
        )

    @Rule(
        Hecho(codigo="V"),
        NOT(Hecho(codigo="L")),
        NOT(Hecho(codigo="I")),
        NOT(MenuPrincipalDefinido()),
        NOT(PlatoUsado(plato="Bifes a la plancha con ensaladas varias")),
        salience=-11,
    )
    def r40_menu_calido_bifes(self):
        self._recomendar_menu(
            "R40",
            plato="Bifes a la plancha con ensaladas varias",
            guarnicion="Ensaladas varias o arroz frío",
            categoria="Clima Cálido",
            motivo="Clima cálido [T/V] rotando menú liviano para evitar repetición.",
            es_principal=True,
            icono="leaf",
            tiempo="20 min",
            rendimiento="25 a 35 viandas",
            tip="Se sirve acompañado de guarniciones frescas, ideal para viandas en días cálidos (R16).",
            prioridad=-11,
        )

    # --- 4. Ingrediente versátil sin clima extremo ni demora ---

    @Rule(
        Hecho(codigo="AH"),
        NOT(Hecho(codigo="L")),
        NOT(Hecho(codigo="I")),
        NOT(MenuPrincipalDefinido()),
        NOT(PlatoUsado(plato="Suprema de pollo")),
        salience=-14,
    )
    def r41_menu_versatil_suprema(self):
        self._recomendar_menu(
            "R41",
            plato="Suprema de pollo",
            guarnicion="Puré o papas fritas (se reservan cuartos traseros para mañana)",
            categoria="Ingrediente Versátil",
            motivo="Despiece de ingrediente versátil [E/AH] maximizando rendimiento.",
            es_principal=True,
            icono="utensils",
            tiempo="25 min",
            rendimiento="Rinde extendido (2 días)",
            tip="Permite resolver dos días de menú con una sola compra mayorista (R26).",
            prioridad=-14,
        )

    # --- 5. Menú paralelo para clientes con restricciones (no bloquea el principal) ---

    @Rule(Hecho(codigo="Y"), salience=-20)
    def r42_menu_paralelo_restricciones(self):
        self._recomendar_menu(
            "R42",
            plato="Menú paralelo básico (bife o pollo a la plancha)",
            guarnicion="Ensalada fresca o arroz blanco sin condimentos",
            categoria="Menú Paralelo (Restricciones)",
            motivo="Cliente con restricciones alimentarias [W/Y].",
            es_principal=False,
            icono="leaf",
            tiempo="20 min",
            rendimiento="Viandas personalizadas",
            tip="Monitorear precio de vegetales en el mercado y comprar para reservar cuando esté económico (R17 + R24 + R25).",
            prioridad=-20,
        )

    # --- 6. Entrada rápida de cortesía en contingencia (no bloquea el principal) ---

    @Rule(Hecho(codigo="Z"), salience=-21)
    def r42b_entrada_sopa_contingencia(self):
        self._recomendar_menu(
            "R18 (Plato Z)",
            plato="Sopa Casera Caliente de Entrada",
            guarnicion="Caldo reconfortante de cortesía",
            categoria="Entrada Rápida (Contingencia)",
            motivo="Se ofrece un plato de entrada rápido (sopa) ante la demora [L -> Z].",
            es_principal=False,
            icono="soup",
            tiempo="3 min (servido inmediato)",
            rendimiento="1 taza por cliente en espera",
            tip="Calma la espera del cliente y mejora la experiencia ante el retraso en cocina (R18).",
            prioridad=-21,
        )

    # --- 7. Comodín si ya se agotaron las rotaciones o no se indicó clima ---

    @Rule(NOT(MenuPrincipalDefinido()), salience=-30)
    def r43_menu_comodin(self):
        self._recomendar_menu(
            "R43",
            plato="Hamburguesas o Napolitanas",
            guarnicion="Papas fritas o puré",
            categoria="Menú Estándar / Comodín",
            motivo="Opción estándar de rotación rápida fuera de restricciones críticas.",
            es_principal=True,
            icono="utensils",
            tiempo="25 min",
            rendimiento="35 viandas estándar",
            tip="Jornada estándar o rotación completada: opción versátil de alta aceptación.",
            prioridad=-30,
        )

    # ========================================================
    # 8. REGLAS DE PLATOS AGREGADOS POR EL USUARIO (OPCIÓN 5)
    # ========================================================
    # [INICIO_REGLAS_APRENDIDAS_CODIGO]
    # (Cuando agregues un plato en la Opción 5, su regla @Rule se escribirá aquí automáticamente)
    # [FIN_REGLAS_APRENDIDAS_CODIGO]
