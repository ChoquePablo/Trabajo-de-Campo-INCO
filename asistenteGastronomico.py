"""
Script de prueba en consola del Asesor Virtual Gastronómico.

Demuestra el funcionamiento separado de la Base de Hechos (`base_hechos.py`)
y el Motor de Inferencia (`motor.py`).
"""

from base_hechos import BaseDeHechos
from motor import AsesorVirtualGastronomico


if __name__ == "__main__":
    print("--- INICIANDO ASESOR VIRTUAL GASTRONÓMICO (MODO CONSOLA) ---")

    # 1. Definir los hechos iniciales en la Base de Hechos
    base_hechos = BaseDeHechos(hechos_iniciales=["L"])
    print(
        f">> Ingresando Hecho Inicial: L ({BaseDeHechos.describir_hecho('L')})\n"
    )

    # 2. Cargar la Base de Hechos en el Motor de Inferencia y ejecutar
    motor = AsesorVirtualGastronomico()
    motor.cargar_base_hechos(base_hechos)
    motor.run()

    # 3. Mostrar la traza de inferencia y el estado final de la Memoria de Trabajo
    for paso in motor.traza:
        print(paso)

    hechos_finales = base_hechos.registrar_hechos_finales(motor.facts)

    print("\n--- EJECUCIÓN FINALIZADA ---")
    print("Hechos guardados en la memoria de trabajo:")
    print(hechos_finales)
