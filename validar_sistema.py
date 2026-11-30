"""
Suite de validación integral del Sistema Basado en Conocimiento (INCO).

Verifica que la separación entre `base_hechos.py` (Base de Hechos) y `motor.py`
(Motor de Inferencia con reglas `@Rule`) funcione de extremo a extremo sin afectar
ninguna funcionalidad:
1. Separación limpia de módulos y registro completo de reglas en Experta.
2. Encadenamiento hacia adelante y resolución de conflictos (`salience`).
3. Detección automática de contingencia (A + B + G -> L).
4. Rama de clima cálido, restricciones alimentarias y aviso contextual.
5. Rotación de platos principales y reinicio automático del ciclo.
6. Aprendizaje continuo (alta, disparo en caliente, sincronización `@Rule` en
   `motor.py` y eliminación con limpieza de hechos huérfanos).
7. Contrato completo JSON y manejo seguro de entradas nulas / vacías para la API.
8. Servidor HTTP, archivos estáticos y endpoints REST.

Ejecución:
    python validar_sistema.py
"""

import inspect
import json
import os
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import base_hechos  # Aplica compatibilidad de Experta antes de importar `experta`
import motor
import app
from experta import Rule


def reiniciar_estado_servidor():
    app.ESTADO_SERVIDOR["menu_del_dia"] = None
    app.ESTADO_SERVIDOR["platos_usados"] = []


def validar_separacion_arquitectonica():
    """Comprueba que la Base de Hechos y el Motor estén separados y bien conectados."""
    assert base_hechos.Hecho.__module__ == "base_hechos"
    assert base_hechos.BaseDeHechos.__module__ == "base_hechos"
    assert base_hechos.construir_menu_recomendado.__module__ == "base_hechos"

    assert motor.AsesorVirtualGastronomico.__module__ == "motor"
    assert len(base_hechos.DESCRIPCION_HECHOS) == 39

    instancia_motor = motor.AsesorVirtualGastronomico()
    reglas_registradas = [
        miembro
        for _, miembro in inspect.getmembers(instancia_motor)
        if isinstance(miembro, Rule)
    ]
    esperadas = motor.TOTAL_REGLAS_OPERATIVAS + motor.TOTAL_REGLAS_PLATOS
    assert len(reglas_registradas) >= esperadas, (
        f"Se esperaban al menos {esperadas} reglas registradas en el motor, hay {len(reglas_registradas)}"
    )
    print("[OK] 1. Separación entre Base de Hechos (base_hechos.py) y Motor (motor.py) verificada.")


def validar_inferencia_frio_y_oferta():
    """Verifica encadenamiento completo para Lunes-Miércoles + Oferta carne + Frío."""
    reiniciar_estado_servidor()
    resultado = app.procesar_recomendacion(
        {
            "inicio_semana": True,
            "oferta_carne": True,
            "clima": "frio",
            "equipo": "normal",
            "restriccion": False,
        }
    )

    hechos_esperados = {
        "A", "B", "C", "D", "E", "F", "M", "N", "R",
        "AH", "AI", "AJ", "AD", "AO", "AE", "AK", "AL", "AM",
    }
    assert hechos_esperados.issubset(set(resultado["hechos_finales"]))
    assert resultado["contingencia_automatica"] is False
    assert resultado["platos"][0]["plato"] == "Puchero"
    assert resultado["platos"][0]["regla_origen"] == "R35"

    # Verificar orden de prioridad (salience) en conflicto C: R27 (30) -> R22 (20) -> R31 (10)
    indices_c = [
        next(i for i, paso in enumerate(resultado["traza"]) if paso.startswith(f"[{r}]"))
        for r in ("R27", "R22", "R31")
    ]
    assert indices_c == sorted(indices_c), f"Orden inesperado en conflicto C: {indices_c}"
    print("[OK] 2. Inferencia en clima frío, compras y prioridades (salience) verificada.")


def validar_contingencia_automatica():
    """Verifica la deducción automática de contingencia (F + I -> J -> K -> L)."""
    reiniciar_estado_servidor()
    resultado = app.procesar_recomendacion(
        {
            "inicio_semana": True,
            "oferta_carne": True,
            "clima": "frio",
            "equipo": "falta_ayudante",
            "restriccion": False,
        }
    )

    hechos_fin = set(resultado["hechos_finales"])
    for codigo in ("G", "H", "I", "J", "K", "L", "P", "Q", "O", "Z", "AA", "AB", "AC", "S"):
        assert codigo in hechos_fin, f"Falta el hecho deducido {codigo}"

    assert resultado["contingencia_automatica"] is True
    reglas_platos = [p["regla_origen"] for p in resultado["platos"]]
    assert "R33" in reglas_platos
    assert "R18 (Plato Z)" in reglas_platos
    assert any("Hecho K" in d for d in resultado["descartados"])
    print("[OK] 3. Convergencia a contingencia automática (R6 -> R7 -> R8) verificada.")


def validar_clima_calido_y_restricciones():
    """Verifica rama de verano (T -> U, V) combinada con restricciones alimentarias (W)."""
    reiniciar_estado_servidor()
    resultado = app.procesar_recomendacion(
        {
            "inicio_semana": False,
            "oferta_carne": True,  # Activa aviso contextual 'B sin A'
            "clima": "calido",
            "equipo": "normal",
            "restriccion": True,
        }
    )

    hechos_fin = set(resultado["hechos_finales"])
    assert {"T", "U", "V", "W", "Y", "AF", "AG"}.issubset(hechos_fin)

    reglas_platos = [p["regla_origen"] for p in resultado["platos"]]
    assert reglas_platos == ["R39", "R42"]

    insumos = resultado["recomendaciones_experta"]["insumos_y_cortes"]
    assert any(item["hecho"] == "B sin A" for item in insumos)
    assert any("Hecho U" in d for d in resultado["descartados"])
    print("[OK] 4. Clima cálido, restricciones alimentarias y aviso contextual verificados.")


def validar_rotacion_completa_y_reinicio():
    """Verifica que los platos principales roten sin repetirse y reinicien al agotarse."""
    reiniciar_estado_servidor()
    contexto_frio_con_restriccion = {
        "inicio_semana": False,
        "oferta_carne": False,
        "clima": "frio",
        "equipo": "normal",
        "restriccion": True,
    }

    platos_principales = []
    for _ in range(4):
        res = app.procesar_recomendacion(contexto_frio_con_restriccion)
        principal = next(p["plato"] for p in res["platos"] if p["es_principal"])
        platos_principales.append(principal)

    # En frío sin D (sin oferta de carne): R35 (Puchero) -> R37 (Locro) -> R38 (Albóndigas) -> reinicio R35 (Puchero)
    assert platos_principales == [
        "Puchero",
        "Locro",
        "Albóndigas o Pastas a la boloñesa",
        "Puchero",
    ], f"Secuencia de rotación inesperada: {platos_principales}"
    print("[OK] 5. Rotación de platos principales y reinicio de ciclo verificados.")


def validar_aprendizaje_continuo_sin_efectos_residuales():
    """Prueba crear, disparar y eliminar una regla aprendida restaurando los archivos al final."""
    ruta_json = base_hechos.ARCHIVO_APRENDIZAJE
    ruta_motor = os.path.abspath(motor.__file__)

    respaldo_json = open(ruta_json, "r", encoding="utf-8").read() if os.path.exists(ruta_json) else None
    respaldo_motor = open(ruta_motor, "r", encoding="utf-8").read()

    try:
        nueva = motor.guardar_nuevo_aprendizaje(
            condicion_codigo="VP_TEST",
            condicion_descripcion="Viernes de pescado fresco",
            es_hecho_nuevo=True,
            nombre_plato="Merluza al horno",
            categoria="Plato Principal",
            descripcion_plato="Puré de calabaza",
            tiempo_estimado=None,  # Valida tolerancia ante valores nulos
            consejo_cocina=None,
        )
        regla_id = nueva["id"]
        assert nueva["tiempo_estimado"] == "25 min"

        codigo_actualizado = open(ruta_motor, "r", encoding="utf-8").read()
        assert f"def {regla_id.lower()}_plato_aprendido(self):" in codigo_actualizado

        reiniciar_estado_servidor()
        res = app.procesar_recomendacion(
            {
                "inicio_semana": False,
                "oferta_carne": False,
                "clima": "templado",
                "equipo": "normal",
                "restriccion": False,
                "hechos_extra": ["VP_TEST"],
            }
        )
        assert any(p["regla_origen"] == regla_id for p in res["platos"])

        motor.eliminar_regla_aprendida(regla_id)
        datos_tras_borrar = base_hechos.cargar_conocimiento_aprendido()
        assert "VP_TEST" not in datos_tras_borrar.get("hechos_personalizados", {})
        assert all(r["id"] != regla_id for r in datos_tras_borrar.get("reglas_platos", []))
    finally:
        if respaldo_json is not None:
            with open(ruta_json, "w", encoding="utf-8") as f:
                f.write(respaldo_json)
        with open(ruta_motor, "w", encoding="utf-8") as f:
            f.write(respaldo_motor)

    print("[OK] 6. Aprendizaje continuo en motor.py y limpieza verificados.")


def validar_contrato_frontend():
    """Verifica que el JSON devuelto contenga exactamente las claves que usa script.js."""
    reiniciar_estado_servidor()
    res = app.procesar_recomendacion({"clima": "templado", "hechos_extra": None})
    claves_requeridas = {
        "respuestas",
        "hechos_iniciales",
        "hechos_finales",
        "traza",
        "recomendaciones",
        "platos",
        "descartados",
        "tips_operativos",
        "recomendaciones_experta",
        "contingencia_automatica",
        "platos_usados_rotacion",
    }
    assert claves_requeridas.issubset(set(res.keys()))
    assert res["platos"][0]["regla_origen"] == "R43"
    print("[OK] 7. Contrato JSON con el frontend (script.js) y tolerancia a nulos verificados.")


def validar_servidor_http_endpoints():
    """Levanta un servidor HTTP temporal y verifica todos los endpoints REST y estáticos."""
    reiniciar_estado_servidor()
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), app.ChatbotHTTPHandler)
    puerto = servidor.server_address[1]
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()

    base_url = f"http://127.0.0.1:{puerto}"
    try:
        with urllib.request.urlopen(f"{base_url}/") as resp:
            assert resp.status == 200
            html = resp.read().decode("utf-8")
            assert "Asesor Gastronómico" in html

        with urllib.request.urlopen(f"{base_url}/api/estado") as resp:
            assert resp.status == 200
            estado = json.loads(resp.read().decode("utf-8"))
            assert estado["total_reglas_operativas"] == 31
            assert estado["total_reglas_platos"] == 12

        req_rec = urllib.request.Request(
            f"{base_url}/api/recomendar",
            data=json.dumps({"clima": "frio", "inicio_semana": True, "oferta_carne": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_rec) as resp:
            assert resp.status == 200
            menu = json.loads(resp.read().decode("utf-8"))
            assert len(menu["platos"]) >= 1

        req_del = urllib.request.Request(f"{base_url}/api/menu", method="DELETE")
        with urllib.request.urlopen(req_del) as resp:
            assert resp.status == 200
            assert json.loads(resp.read().decode("utf-8"))["ok"] is True

        req_bad = urllib.request.Request(
            f"{base_url}/api/aprender",
            data=json.dumps({"nombre_plato": ""}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req_bad)
            raise AssertionError("Se esperaba error HTTP 400 cuando faltan campos")
        except urllib.error.HTTPError as err:
            assert err.code == 400
    finally:
        servidor.shutdown()
        servidor.server_close()
        reiniciar_estado_servidor()

    print("[OK] 8. Servidor HTTP, archivos estáticos y endpoints REST verificados.")


if __name__ == "__main__":
    print("====================================================")
    print(" VALIDACIÓN INTEGRAL DEL SISTEMA EXPERTO (INCO)")
    print("====================================================")
    validar_separacion_arquitectonica()
    validar_inferencia_frio_y_oferta()
    validar_contingencia_automatica()
    validar_clima_calido_y_restricciones()
    validar_rotacion_completa_y_reinicio()
    validar_aprendizaje_continuo_sin_efectos_residuales()
    validar_contrato_frontend()
    validar_servidor_http_endpoints()
    print("====================================================")
    print(" TODAS LAS PRUEBAS PASARON EXITOSAMENTE (8/8)")
    print("====================================================")
