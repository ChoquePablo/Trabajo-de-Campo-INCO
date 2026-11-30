"""
Servidor HTTP local y API REST del Asesor Virtual Gastronómico.

Conecta la interfaz web (`frontend/`) con la **Base de Hechos** (`base_hechos.py`)
y el **Motor de Inferencia Experta** (`motor.py`).
"""

import json
import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from base_hechos import (
    BaseDeHechos,
    cargar_conocimiento_aprendido,
    construir_menu_recomendado,
)
from motor import (
    TOTAL_REGLAS_OPERATIVAS,
    TOTAL_REGLAS_PLATOS,
    AsesorVirtualGastronomico,
    eliminar_regla_aprendida,
    guardar_nuevo_aprendizaje,
)

FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "frontend")
PORT = 8000
CODIGOS_CON_ROTACION = ("C", "T", "G", "L", "A", "B")

_LOCK_ESTADO = threading.Lock()

# Estado en memoria del menú del día activo y rotación de platos principales usados
ESTADO_SERVIDOR = {
    "menu_del_dia": None,
    "platos_usados": [],
}


def _cayo_en_comodin_por_rotacion(motor, base_hechos, platos_usados):
    """
    Detecta si el motor cayó en el plato comodín (R43) únicamente porque ya se
    habían agotado todos los platos principales disponibles en la rotación actual.
    """
    if not platos_usados:
        return False

    hay_condicion_especifica = any(
        cod in base_hechos.hechos_iniciales for cod in CODIGOS_CON_ROTACION
    )
    if not hay_condicion_especifica:
        return False

    menus_principales = [
        menu for menu in motor.menus_sugeridos if menu.get("es_principal")
    ]
    return len(menus_principales) == 1 and menus_principales[0].get("regla") == "R43"


def _registrar_platos_principales_usados(menus_sugeridos):
    """Agrega el plato principal recomendado hoy a la lista de rotación."""
    for menu in menus_sugeridos:
        plato = menu["plato"]
        if menu.get("es_principal") and plato not in ESTADO_SERVIDOR["platos_usados"]:
            ESTADO_SERVIDOR["platos_usados"].append(plato)


def procesar_recomendacion(datos):
    """
    Construye la Base de Hechos desde la entrevista, ejecuta el Motor de Inferencia
    y devuelve el menú recomendado junto con su trazabilidad (XAI).
    """
    with _LOCK_ESTADO:
        platos_usados = list(ESTADO_SERVIDOR["platos_usados"])
        base_hechos = BaseDeHechos.desde_entrevista(datos, platos_usados=platos_usados)

        motor = AsesorVirtualGastronomico()
        motor.cargar_base_hechos(base_hechos)
        motor.run()

        # Si se agotó el ciclo de platos para esta condición, reiniciar rotación y reevaluar
        if _cayo_en_comodin_por_rotacion(motor, base_hechos, platos_usados):
            ESTADO_SERVIDOR["platos_usados"] = []
            base_hechos.reiniciar_rotacion_platos()
            motor.cargar_base_hechos(base_hechos)
            motor.run()

        _registrar_platos_principales_usados(motor.menus_sugeridos)
        hechos_finales = base_hechos.registrar_hechos_finales(motor.facts)

        propuesta = construir_menu_recomendado(
            hechos_finales,
            motor.platos_aprendidos_disparados,
            hechos_iniciales=base_hechos.hechos_iniciales,
            menus_reglas=motor.menus_sugeridos,
        )

        resultado = {
            "respuestas": {
                "inicio_semana": bool(datos.get("inicio_semana")),
                "clima": datos.get("clima", "templado"),
                "oferta_carne": bool(datos.get("oferta_carne")),
                "equipo": datos.get("equipo", "normal"),
                "restriccion": bool(datos.get("restriccion")),
                "hechos_extra": list(datos.get("hechos_extra") or []),
            },
            "hechos_iniciales": list(base_hechos.hechos_iniciales),
            "hechos_finales": hechos_finales,
            "traza": list(motor.traza),
            "recomendaciones": list(motor.recomendaciones),
            "platos": propuesta["platos"],
            "descartados": propuesta["descartados"],
            "tips_operativos": propuesta["tips_operativos"],
            "recomendaciones_experta": propuesta["recomendaciones_experta"],
            "contingencia_automatica": base_hechos.hubo_contingencia_automatica(),
            "platos_usados_rotacion": list(ESTADO_SERVIDOR["platos_usados"]),
        }
        ESTADO_SERVIDOR["menu_del_dia"] = resultado
        return resultado


class ChatbotHTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Silenciar logs repetitivos en consola
        pass

    def _enviar_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _servir_archivo(self, nombre_archivo, content_type):
        ruta = os.path.join(FRONTEND_DIR, nombre_archivo)
        if not os.path.exists(ruta):
            self.send_error(404, "Archivo no encontrado")
            return
        with open(ruta, "rb") as archivo:
            contenido = archivo.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(contenido)))
        self.send_header(
            "Cache-Control",
            "no-store, no-cache, must-revalidate, max-age=0",
        )
        self.end_headers()
        self.wfile.write(contenido)

    def do_GET(self):
        ruta_limpia = self.path.split("?")[0]
        if ruta_limpia in ("/", "/index.html"):
            self._servir_archivo("index.html", "text/html; charset=utf-8")
        elif ruta_limpia == "/styles.css":
            self._servir_archivo("styles.css", "text/css; charset=utf-8")
        elif ruta_limpia == "/script.js":
            self._servir_archivo("script.js", "application/javascript; charset=utf-8")
        elif ruta_limpia == "/api/estado":
            aprendido = cargar_conocimiento_aprendido()
            with _LOCK_ESTADO:
                menu_actual = ESTADO_SERVIDOR["menu_del_dia"]
            self._enviar_json(
                {
                    "hechos_personalizados": aprendido.get("hechos_personalizados", {}),
                    "reglas_platos": aprendido.get("reglas_platos", []),
                    "menu_del_dia": menu_actual,
                    "total_reglas_operativas": TOTAL_REGLAS_OPERATIVAS,
                    "total_reglas_platos": TOTAL_REGLAS_PLATOS,
                }
            )
        else:
            self.send_error(404, "Ruta no encontrada")

    def do_POST(self):
        ruta_limpia = self.path.split("?")[0]
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        try:
            datos = json.loads(raw)
        except json.JSONDecodeError:
            self._enviar_json({"ok": False, "error": "JSON inválido"}, status=400)
            return

        if not isinstance(datos, dict):
            self._enviar_json({"ok": False, "error": "Se esperaba un objeto JSON"}, status=400)
            return

        if ruta_limpia == "/api/recomendar":
            menu = procesar_recomendacion(datos)
            self._enviar_json(menu)
        elif ruta_limpia == "/api/aprender":
            nombre_plato = (datos.get("nombre_plato") or "").strip()
            descripcion_plato = (datos.get("descripcion_plato") or "").strip()
            if not nombre_plato or not descripcion_plato:
                self._enviar_json(
                    {"ok": False, "error": "Faltan datos obligatorios del plato"},
                    status=400,
                )
                return
            nueva_regla = guardar_nuevo_aprendizaje(
                condicion_codigo=datos.get("condicion_codigo", "C"),
                condicion_descripcion=datos.get("condicion_descripcion", ""),
                es_hecho_nuevo=bool(datos.get("es_hecho_nuevo", False)),
                nombre_plato=nombre_plato,
                categoria=datos.get("categoria", "Plato Principal"),
                descripcion_plato=descripcion_plato,
                tiempo_estimado=datos.get("tiempo_estimado", "25 min"),
                consejo_cocina=datos.get("consejo_cocina", ""),
            )
            self._enviar_json({"ok": True, "regla": nueva_regla})
        elif ruta_limpia == "/api/aprender/eliminar":
            regla_id = (datos.get("id") or "").strip()
            if regla_id:
                eliminar_regla_aprendida(regla_id)
            self._enviar_json({"ok": True, "eliminada": regla_id})
        else:
            self.send_error(404, "Endpoint no encontrado")

    def do_DELETE(self):
        ruta_limpia = self.path.split("?")[0]
        if ruta_limpia == "/api/menu":
            with _LOCK_ESTADO:
                ESTADO_SERVIDOR["menu_del_dia"] = None
            self._enviar_json({"ok": True})
        elif ruta_limpia.startswith("/api/aprender/"):
            regla_id = ruta_limpia.split("/api/aprender/")[1].strip()
            if regla_id:
                eliminar_regla_aprendida(regla_id)
            self._enviar_json({"ok": True, "eliminada": regla_id})
        else:
            self.send_error(404, "Endpoint no encontrado")


if __name__ == "__main__":
    url = f"http://localhost:{PORT}"
    try:
        servidor = ThreadingHTTPServer(("127.0.0.1", PORT), ChatbotHTTPHandler)
    except OSError as error:
        print(f"No se pudo iniciar el servidor en el puerto {PORT}: {error}")
        raise SystemExit(1)

    print("====================================================")
    print(" 🍲 CHEFBOT - ASESOR VIRTUAL GASTRONÓMICO (HTML/CSS)")
    print(f" 🚀 Servidor corriendo en: {url}")
    print(" (Presioná Ctrl + C en la terminal para detenerlo)")
    print("====================================================")
    try:
        webbrowser.open(url)
    except Exception:
        pass

    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
        servidor.server_close()
