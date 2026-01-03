import json
import sys
import os
import math
# Accedemos a la carpeta raíz para importar rutas.py
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from rutas import RUTAS

def cargar_json(ruta_archivo: str) -> dict:
    if not os.path.exists(ruta_archivo):
        print(f"⚠️ Archivo no encontrado: {ruta_archivo}. Se devuelve diccionario vacío.")
        return {}
    try:
        with open(ruta_archivo, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError:
        print(f"⚠️ Archivo JSON con errores: {ruta_archivo}. Se devuelve diccionario vacío.")
        return {}

def guardar_json(datos: dict, ruta_archivo: str) -> None:
    with open(ruta_archivo, "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)
    print(f"✅ Datos guardados en {ruta_archivo}")

def generar_nombre_encadenado(nivel: str, existentes: list) -> str:
    mapa_nivel = {"PB": 0, "1P": 1, "2P": 2}
    nivel_num = mapa_nivel.get(nivel)
    if nivel_num is None:
        raise ValueError(f"Nivel desconocido: {nivel}")
    
    prefijo = f"E{nivel_num}-"
    indices = [int(k.split("-")[1]) for k in existentes if k.startswith(prefijo) and "-" in k]
    siguiente_num = max(indices, default=0) + 1
    return f"{prefijo}{siguiente_num}"

def cargar_datos_encadenado_simple():
    """
    Pide al usuario las dimensiones del encadenado simple y retorna un dict con los datos.
    """
    while True:
        try:
            ancho = float(input("Ancho del encadenado (m): "))
            alto = float(input("Alto del encadenado (m): "))
            carga_extra = float(input("Carga distribuida extra (kN/m), si no hay ingrese 0: "))
            if ancho <= 0 or alto <= 0 or carga_extra < 0:
                print("⚠️ Valores deben ser positivos.")
                continue
            return {
                "ancho_m": ancho,
                "alto_m": alto,
                "carga_extra_knm": carga_extra
            }
        except ValueError:
            print("⚠️ Entrada inválida, ingrese números válidos.")

def peso_propio_encadenado(ancho_m: float, alto_m: float) -> float:
    densidad_hormigon = 2400  # kg/m3 fijo
    gravedad = 10  # m/s2 aproximado

    volumen = ancho_m * alto_m * 1  # m3 por metro lineal
    peso_kg = volumen * densidad_hormigon
    carga_kn = (peso_kg * gravedad) / 1000  # kg·m/s² a kN

    return round(carga_kn, 3)

def calcular_encadenado_simple(ancho_m: float, alto_m: float, carga_extra_knm: float):
    """
    Calcula carga lineal total del encadenado simple: peso propio + carga extra.
    Devuelve dict con carga propia, carga total, volumen.
    """
    carga_propia = peso_propio_encadenado(ancho_m, alto_m)
    carga_total = round(carga_propia + carga_extra_knm, 3)
    volumen = round(ancho_m * alto_m, 3)  # m3 por metro lineal

    return {
        "carga_propia_knm": carga_propia,
        "carga_total_knm": carga_total,
        "volumen_m3_m": volumen
    }

def calcular_hierro_simple(ancho_m: float, alto_m: float, longitud_m: float):
    """
    Calcula peso de acero para encadenado simple con:
    - 4 barras longitudinales Ø8 mm
    - estribos Ø6 mm cada 20 cm
    
    Parámetros:
    - ancho_m, alto_m: dimensiones sección (m)
    - longitud_m: longitud total del encadenado (m)
    
    Retorna dict con pesos (kg), cantidad y descripción.
    """

    densidad_acero = 7850  # kg/m3
    num_barras_longitudinales = 4
    diam_long = 8  # mm
    diam_estribo = 6  # mm
    separacion_estribo_cm = 20  # cm

    # Área barra (m2)
    area_barra_long = math.pi * (diam_long / 1000 / 2) ** 2
    area_barra_estribo = math.pi * (diam_estribo / 1000 / 2) ** 2

    # Peso barras longitudinales
    volumen_acero_long = area_barra_long * longitud_m * num_barras_longitudinales
    peso_acero_long = volumen_acero_long * densidad_acero

    # Estribos
    num_estribos = math.ceil(longitud_m / (separacion_estribo_cm / 100))
    perimetro_seccion = 2 * (ancho_m + alto_m)
    longitud_estribos = perimetro_seccion * num_estribos
    volumen_acero_estribos = area_barra_estribo * longitud_estribos
    peso_acero_estribos = volumen_acero_estribos * densidad_acero

    peso_total_acero = peso_acero_long + peso_acero_estribos

    descripcion = (
        f"{num_barras_longitudinales} barras Ø{diam_long} mm longitudinales, "
        f"estribos Ø{diam_estribo} mm cada {separacion_estribo_cm} cm"
    )

    return {
        "peso_acero_longitudinal_kg": round(peso_acero_long, 2),
        "cantidad_barras_longitudinales": num_barras_longitudinales,
        "peso_estribos_kg": round(peso_acero_estribos, 2),
        "peso_total_acero_kg": round(peso_total_acero, 2),
        "descripcion_hierros": descripcion,
        "numero_estribos": num_estribos,
        "perimetro_seccion_m": round(perimetro_seccion, 3),
    }

def cargar_cargas_encadenado_b(reacciones_nivel, sumar_valores=False):
    cargas = []

    for categoria, items in reacciones_nivel.items():
        for nombre, data in items.items():
            tipo = data.get("tipo_carga")
            if tipo == "distribuida" and "reacciones" in data:
                reacs = data["reacciones"]
                if "valor" in reacs:
                    valor = reacs["valor"]
                    if isinstance(valor, dict):
                        valor = valor.get("valor", 0)
                else:
                    valor_A = reacs.get("valor_A")
                    valor_B = reacs.get("valor_B")
                    if isinstance(valor_A, dict):
                        valor_A = valor_A.get("valor", 0)
                    if isinstance(valor_B, dict):
                        valor_B = valor_B.get("valor", 0)
                    if sumar_valores:
                        valor = (valor_A or 0) + (valor_B or 0)
                    else:
                        # Si no suma, usa sólo valor_A si existe, sino valor_B
                        valor = valor_A if valor_A is not None else (valor_B or 0)

                cargas.append({
                    "nombre": nombre,
                    "tipo": "distribuida",
                    "valor": valor
                })

            elif tipo == "puntual" and "reacciones" in data:
                cargas.append({
                    "nombre": nombre,
                    "tipo": "puntual",
                    "frecuencia": data.get("frecuencia_carga", 1),
                    "reacciones": {k: v["valor"] if isinstance(v, dict) else v for k, v in data["reacciones"].items()}
                })

    return cargas

def seleccionar_cargas_distribuidas(cargas_distribuidas):
    print("Cargas distribuidas disponibles:")
    for i, carga in enumerate(cargas_distribuidas, 1):
        print(f"{i}: {carga['nombre']} - {carga['valor']:.2f} kN/m")
    seleccion = input("Ingrese números separados por coma para usar (ej: 1,2) o Enter para todas: ")
    if seleccion.strip() == "":
        return cargas_distribuidas
    else:
        indices = [int(x.strip())-1 for x in seleccion.split(",") if x.strip().isdigit()]
        return [cargas_distribuidas[i] for i in indices if 0 <= i < len(cargas_distribuidas)]

def seleccionar_reaccion_puntual(carga_puntual):
    print(f"\nReacciones para carga puntual {carga_puntual['nombre']} (frecuencia {carga_puntual['frecuencia']}):")
    reacciones = carga_puntual['reacciones']
    keys = list(reacciones.keys())
    for i, key in enumerate(keys, 1):
        print(f"{i}: {key} - {reacciones[key]:.2f} kN")
    print("Presioná Enter o 0 para NO seleccionar ninguna reacción.")
    
    while True:
        seleccion = input("Seleccione reacción puntual por número: ").strip()
        if seleccion == '' or seleccion == '0':
            print("No se seleccionó ninguna reacción puntual.")
            return 0.0
        if seleccion.isdigit():
            idx = int(seleccion) - 1
            if 0 <= idx < len(keys):
                key_sel = keys[idx]
                valor_efectivo = reacciones[key_sel] / carga_puntual['frecuencia']
                print(f"Carga puntual seleccionada: {key_sel} = {valor_efectivo:.2f} kN (ajustada por frecuencia)")
                return valor_efectivo
        print("Selección inválida, intente de nuevo.")

def calcular_carga_total(cargas_disponibles):
    distribuidas = [c for c in cargas_disponibles if c["tipo"] == "distribuida"]
    puntuales = [c for c in cargas_disponibles if c["tipo"] == "puntual"]

    suma_distribuidas = sum(c['valor'] for c in seleccionar_cargas_distribuidas(distribuidas)) if distribuidas else 0
    suma_puntuales = 0
    for carga in puntuales:
        suma_puntuales += seleccionar_reaccion_puntual(carga)

    carga_total = suma_distribuidas + suma_puntuales
    carga_total = round(carga_total, 2)
    print(f"\nCarga total calculada: {carga_total:.2f} kN o kN/m según unidades")
    return carga_total

def guardar_carga_encadenado(reacciones, nivel, nombre_encadenado, carga_total, unidad="kN/m"):
    if nivel not in reacciones:
        reacciones[nivel] = {}
    if "encadenados_refuerzos" not in reacciones[nivel]:
        reacciones[nivel]["encadenados_refuerzos"] = {}
    
    reacciones[nivel]["encadenados_refuerzos"][nombre_encadenado] = {
        "tipo_carga": "distribuida",
        "reacciones": {
            "valor": round(carga_total, 3),
            "unidad": unidad
        }
    }

def pedir_guardar_dimensiones_encadenado():
    largo = float(input("Ingrese largo del encadenado (m): "))
    ancho = float(input("Ingrese ancho de la sección (m): "))
    altura = float(input("Ingrese altura total del encadenado (m): "))
    
    return largo, ancho, altura

def calcular_armadura_encadenado(carga_total, largo, ancho, altura):
    # Pesos por metro para cada diámetro (kg/m)
    peso_por_metro = {
        12: 0.888,  # Ø12 mm
        10: 0.617,  # Ø10 mm (ejemplo)
        8: 0.395,   # Ø8 mm
        6: 0.222    # Ø6 mm
    }

    # Validar carga y elegir hierro longitudinal
    # Selección de hierro longitudinal
    if carga_total <= 20:
        hierro_long = 8
    elif carga_total <= 40:
        hierro_long = 10
    else:
        hierro_long = 12
    
    barras_long = 4  # 2 sup + 2 inf

    # Calcular peso total hierro longitudinal
    peso_long_total = barras_long * peso_por_metro[hierro_long] * largo

    # Estribos siempre Ø6
    hierro_estribo = 6

    # Separación estribos según carga y sección (máximo 20 cm)
    if carga_total <= 20:
        sep_estribo = 0.20  # 20 cm
    else:
        # Para cargas >20 ajustamos separación a menor si sección es chica
        if ancho < 0.20 or altura < 0.25:
            sep_estribo = 0.15  # 10 cm para reforzar
        else:
            sep_estribo = 0.18  # 15 cm

    # Perímetro para estribos en metros
    perimetro_estribo = 2 * (ancho + altura)

    cantidad_estribos = int(largo / sep_estribo)

    # Peso total estribos
    peso_estribo_unit = peso_por_metro[hierro_estribo]
    peso_estribo_total = cantidad_estribos * peso_estribo_unit * perimetro_estribo

    # Alambre (1 kg/m2)
    peso_alambre = largo * ancho * 1

    # Total hierro
    total_hierro = peso_long_total + peso_estribo_total + peso_alambre

    return {
        "tipo": "estructural",
        "seccion": f"{ancho:.2f}x{altura:.2f}",
        "longitud_m": largo,
        "acero_kg": round(total_hierro, 2),
        "armado": f"{barras_long} Ø{hierro_long} mm + estribos Ø{hierro_estribo} mm cada {int(sep_estribo*100)} cm",
        f"Ø{hierro_long}_kg": round(peso_long_total, 2),
        f"Ø{hierro_estribo}_kg": round(peso_estribo_total, 2),
        "peso_alambre_kg": round(peso_alambre, 2),
        "nro_estribos": cantidad_estribos
    }

def guardar_informativos_encadenado(informativos, nombre_encadenado, nivel, resultado_armadura, volumen_m3):
    if "3" not in informativos:
        informativos["3"] = {}
    if "subcategorias" not in informativos["3"]:
        informativos["3"]["subcategorias"] = {}
    if "3.16" not in informativos["3"]["subcategorias"]:
        informativos["3"]["subcategorias"]["3.16"] = {
            "nombre": "encadenados/refuerzos hºa (m3)",
            "unidad": "m3",
            "computo": {}
        }
    if "computo" not in informativos["3"]["subcategorias"]["3.16"]:
        informativos["3"]["subcategorias"]["3.16"]["computo"] = {}

    informativos["3"]["subcategorias"]["3.16"]["computo"][nombre_encadenado] = {
        "tipo": resultado_armadura["tipo"],
        "seccion": resultado_armadura["seccion"],
        "longitud_m": round(resultado_armadura["longitud_m"], 2),
        "volumen_m3": round(volumen_m3, 3),
        "acero_kg": round(resultado_armadura["acero_kg"], 2),
        "armado": resultado_armadura["armado"],
        f"Ø{resultado_armadura['armado'].split('Ø')[1].split(' ')[0]}_kg": round(resultado_armadura[f"Ø{resultado_armadura['armado'].split('Ø')[1].split(' ')[0]}_kg"], 2),
        f"Ø{resultado_armadura['armado'].split('estribos Ø')[1].split(' ')[0]}_kg": round(resultado_armadura[f"Ø{resultado_armadura['armado'].split('estribos Ø')[1].split(' ')[0]}_kg"], 2),
        "peso_alambre_kg": round(resultado_armadura["peso_alambre_kg"], 2),
        "nro_estribos": resultado_armadura["nro_estribos"]
    }


def main():
    reacciones = cargar_json(RUTAS["reacciones"])
    informativos = cargar_json(RUTAS["informacion"])

    # Validar niveles disponibles desde reacciones
    niveles_validos = set(reacciones.keys())
    nivel = input(f"📌 ¿En qué nivel querés crear el encadenado? {sorted(niveles_validos)}: ").strip()
    if nivel not in niveles_validos:
        print("⚠️ Nivel inválido. Se asignará `PB` por defecto.")
        nivel = "PB"

    # Buscar existentes para evitar duplicados
    existentes = list(informativos["3"]["subcategorias"]["3.16"]["computo"].keys())
    nombre_encadenado = generar_nombre_encadenado(nivel, existentes)

    print(f"🔧 Encadenado generado: {nombre_encadenado}")

    # Agregar entrada vacía en reacciones
    if "encadenados_refuerzos" not in reacciones[nivel]:
        reacciones[nivel]["encadenados_refuerzos"] = {}
    reacciones[nivel]["encadenados_refuerzos"][nombre_encadenado] = {}

    guardar_json(reacciones, RUTAS["reacciones"])

    # Agregar entrada vacía en informativos
    informativos["3"]["subcategorias"]["3.16"]["computo"][nombre_encadenado] = {}

    guardar_json(informativos, RUTAS["informacion"])

    print(f"✅ Encadenado {nombre_encadenado} agregado en nivel {nivel} (reacciones + informativos)")

    tipo = ""
    while tipo not in ["A", "B"]:
        tipo = input("¿Qué tipo de encadenado querés crear? (A) Simple, (B) Estructural: ").strip().upper()
        if tipo not in ["A", "B"]:
            print("⚠️ Opción inválida, ingresa 'A' o 'B'.")

    if tipo == "A":
        print("Creando encadenado SIMPLE...")
        datos_simple = cargar_datos_encadenado_simple()

        # Cálculo cargas
        resultado_cargas = calcular_encadenado_simple(**datos_simple)
        print(f"Carga propia (kN/m): {resultado_cargas['carga_propia_knm']}")
        print(f"Carga total (kN/m): {resultado_cargas['carga_total_knm']}")
        print(f"Volumen por metro lineal (m3/m): {resultado_cargas['volumen_m3_m']}")

        # Guardar cargas en reacciones sí o sí
        if nivel not in reacciones:
            reacciones[nivel] = {}
        if "encadenados_refuerzos" not in reacciones[nivel]:
            reacciones[nivel]["encadenados_refuerzos"] = {}

        reacciones[nivel]["encadenados_refuerzos"][nombre_encadenado] = {
            "tipo_carga": "distribuida",
            "reaccion": {
                "valor": resultado_cargas["carga_total_knm"],
                "unidad": "kN/m"
            }
        }
        guardar_json(reacciones, RUTAS["reacciones"])
        print(f"✅ Datos guardados en reacciones para {nombre_encadenado} en nivel {nivel}")

        # Pedimos longitud para materiales, pero si es inválida, no rompemos el script
        try:
            longitud_m = float(input("Ingrese longitud del encadenado (m) para cómputo de materiales: "))
            if longitud_m <= 0:
                raise ValueError
        except ValueError:
            print("⚠️ Longitud inválida. No se hará cómputo de materiales.")
            longitud_m = None

        if longitud_m:
            resultado_hierro = calcular_hierro_simple(datos_simple['ancho_m'], datos_simple['alto_m'], longitud_m)

            print(f"Peso acero longitudinal total: {resultado_hierro['peso_acero_longitudinal_kg']} kg")
            print(f"Peso estribos total: {resultado_hierro['peso_estribos_kg']} kg")
            print(f"Peso total acero: {resultado_hierro['peso_total_acero_kg']} kg")
            print(f"Hierros: {resultado_hierro['descripcion_hierros']}")

            if "3" not in informativos:
                informativos["3"] = {}
            if "subcategorias" not in informativos["3"]:
                informativos["3"]["subcategorias"] = {}
            if "3.16" not in informativos["3"]["subcategorias"]:
                informativos["3"]["subcategorias"]["3.16"] = {"nombre": "encadenados/refuerzos hºa (m3)", "unidad": "m3", "computo": {}}
            if "computo" not in informativos["3"]["subcategorias"]["3.16"]:
                informativos["3"]["subcategorias"]["3.16"]["computo"] = {}

            informativos["3"]["subcategorias"]["3.16"]["computo"][nombre_encadenado] = {
                "tipo": "simple",
                "seccion": f'{datos_simple["ancho_m"]:.2f}x{datos_simple["alto_m"]:.2f}',
                "longitud_m": round(longitud_m, 2),
                "volumen_m3": round(resultado_cargas["volumen_m3_m"] * longitud_m, 3),
                "acero_kg": round(resultado_hierro["peso_total_acero_kg"], 2),
                "armado": resultado_hierro["descripcion_hierros"].replace("barras ", "").replace(" longitudinales", "").replace(", ", " + "),
                "Ø8_kg": round(resultado_hierro["peso_acero_longitudinal_kg"], 2),
                "Ø6_kg": round(resultado_hierro["peso_estribos_kg"], 2),
                "nro_estribos": resultado_hierro["numero_estribos"]
            }
            guardar_json(informativos, RUTAS["informacion"])
            print(f"📦 Cómputo de materiales guardado en nivel {nivel} como '{nombre_encadenado}'")
        else:
            print("⚠️ No se realizó el cálculo ni guardado del cómputo de materiales por longitud inválida.")

    elif tipo == "B":
        print("Creando encadenado ESTRUCTURAL...")
        reacciones_nivel = reacciones.get(nivel, {})
        cargas_disponibles = cargar_cargas_encadenado_b(reacciones_nivel)

        if not cargas_disponibles:
            print("⚠️ No hay cargas disponibles para este nivel.")
            return

        print("Cargas disponibles para usar:")
        for i, carga in enumerate(cargas_disponibles, 1):
            if carga["tipo"] == "distribuida":
                print(f"{i}: {carga['nombre']} (Distribuida, {carga['valor']} kN/m)")
            else:
                print(f"{i}: {carga['nombre']} (Puntual, frecuencia {carga.get('frecuencia',1)})")

        # Acá ya no seleccionás manualmente: usás las funciones anteriores
        carga_total = calcular_carga_total(cargas_disponibles)

        # Guardado o uso posterior del valor
        print(f">>> Usarás {carga_total:.2f} kN/m o equivalente para calcular el encadenado estructural.")
       
        if nivel not in reacciones:
            reacciones[nivel] = {}
        if "encadenados_refuerzos" not in reacciones[nivel]:
            reacciones[nivel]["encadenados_refuerzos"] = {}
        reacciones[nivel]["encadenados_refuerzos"][nombre_encadenado] = {
            "tipo_carga": "distribuida",
            "reacciones": {
                "valor": carga_total,
                "unidad": "kN/m"
            }
        }
        guardar_json(reacciones, RUTAS["reacciones"])
        print(f"✅ Datos guardados en reacciones para {nombre_encadenado} en nivel {nivel}")

        # 1. Pedís o ya tenés la carga total (kN/m)
        carga_total = 39.38  # por ejemplo

        # 2. Pedís las dimensiones al usuario (o las tenés)
        largo, ancho, altura = pedir_guardar_dimensiones_encadenado()

        # 3. Calculás la armadura con esos datos
        resultado_armadura = calcular_armadura_encadenado(carga_total, largo, ancho, altura)
        volumen_m3 = largo * ancho * altura

        # 4. llamas a guardar en informativos
        guardar_informativos_encadenado(informativos, nombre_encadenado, nivel, resultado_armadura, volumen_m3)

        # 5. Guardás JSON (ajustá según tu método y ruta)
        guardar_json(informativos, RUTAS["informacion"])

        print(f"📦 Cómputo de materiales guardado en nivel {nivel} como '{nombre_encadenado}'")

if __name__ == "__main__":
    main()