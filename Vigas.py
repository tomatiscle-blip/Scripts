import json
import sys
import os
import math
import numpy as np
import matplotlib.pyplot as plt
from collections import defaultdict
from salidas.generar_dxf_vigas import exportar_dxf
from salidas.generar_pdf_vigas import generar_pdf_esquema
from salidas.generar_memoria_vigas import guardar_memoria_pdf
from salidas.planillas_vigas import guardar_planilla_excel, estructura_columnas


# 👇 Ajuste para importar módulos desde el directorio raíz del proyecto
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)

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

def generar_nombre_viga(nivel: str, existentes: list) -> str:
    mapa_nivel = {"PB": 0, "1P": 1, "2P": 2}
    nivel_num = mapa_nivel.get(nivel)
    if nivel_num is None:
        raise ValueError(f"Nivel desconocido: {nivel}")
    
    prefijo = f"V{nivel_num}-"
    indices = [int(k.split("-")[1]) for k in existentes if k.startswith(prefijo) and "-" in k]
    siguiente_num = max(indices, default=0) + 1
    return f"{prefijo}{siguiente_num}"

def preguntar_tramos_viga_v2(nombre_viga: str, nivel: str):
    tramos = []

    # Cantidad de tramos principales sin contar voladizos
    while True:
        try:
            n_tramos = int(input(f"¿Cuántos tramos principales (sin contar voladizos) tiene la viga {nombre_viga} en nivel {nivel}? "))
            if n_tramos < 1:
                print("Debe ingresar al menos un tramo.")
                continue
            break
        except ValueError:
            print("Por favor, ingrese un número válido.")

    # Voladizos inicio y final
    voladizo_inicio = input("¿Tiene voladizo al inicio? (s/n): ").strip().lower() == "s"
    voladizo_final = input("¿Tiene voladizo al final? (s/n): ").strip().lower() == "s"

    # Si hay voladizo inicio
    if voladizo_inicio:
        while True:
            try:
                l = float(input("Longitud del voladizo inicial (m): "))
                if l <= 0:
                    print("Debe ser un número positivo.")
                    continue
                tramos.append({"id": f"T{len(tramos)+1}", "tipo": "voladizo", "longitud": l})
                break
            except ValueError:
                print("Ingrese un número válido.")

    # Tramos principales
    for i in range(n_tramos):
        while True:
            try:
                l = float(input(f"Longitud del tramo principal {i+1} (m): "))
                if l <= 0:
                    print("Debe ser positivo.")
                    continue
                tramos.append({"id": f"T{len(tramos)+1}", "tipo": "tramo", "longitud": l})
                break
            except ValueError:
                print("Ingrese un número válido.")

    # Voladizo final
    if voladizo_final:
        while True:
            try:
                l = float(input("Longitud del voladizo final (m): "))
                if l <= 0:
                    print("Debe ser un número positivo.")
                    continue
                tramos.append({"id": f"T{len(tramos)+1}", "tipo": "voladizo", "longitud": l})
                break
            except ValueError:
                print("Ingrese un número válido.")

    return tramos
    
def construir_apoyos_simplificados(tramos):
    letras = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    apoyos = {}
    idx = 0

    # Apoyo inicial
    primer_tramo = tramos[0]
    if primer_tramo["tipo"] == "voladizo" and len(tramos) > 1:
        segundo_tramo = tramos[1]
        apoyos[letras[idx]] = {
            "tipo_apoyo": "intermedio",
            "conecta_tramo_izq": primer_tramo["id"],
            "conecta_tramo_der": segundo_tramo["id"]
        }
    else:
        apoyos[letras[idx]] = {
            "tipo_apoyo": "extremo",
            "conecta_tramo_izq": None,
            "conecta_tramo_der": primer_tramo["id"]
        }
    idx += 1

    # Tramos principales sin los voladizos al inicio y final para los intermedios
    tramos_principales = tramos[:]
    if tramos_principales[0]["tipo"] == "voladizo":
        tramos_principales = tramos_principales[1:]
    if tramos_principales and tramos_principales[-1]["tipo"] == "voladizo":
        tramos_principales = tramos_principales[:-1]

    # Apoyos intermedios
    for i in range(1, len(tramos_principales)):
        tramo_izq = tramos_principales[i - 1]
        tramo_der = tramos_principales[i]

        apoyos[letras[idx]] = {
            "tipo_apoyo": "intermedio",
            "conecta_tramo_izq": tramo_izq["id"],
            "conecta_tramo_der": tramo_der["id"]
        }
        idx += 1

    # Apoyo final
    ultimo_tramo = tramos[-1]
    penultimo_tramo = tramos[-2] if len(tramos) > 1 else None

    if ultimo_tramo["tipo"] == "voladizo" and penultimo_tramo:
        # El apoyo final conecta penúltimo y voladizo → intermedio
        apoyos[letras[idx]] = {
            "tipo_apoyo": "intermedio",
            "conecta_tramo_izq": penultimo_tramo["id"],
            "conecta_tramo_der": ultimo_tramo["id"]
        }
    else:
        # Apoyo final conecta solo el último tramo → extremo
        apoyos[letras[idx]] = {
            "tipo_apoyo": "extremo",
            "conecta_tramo_izq": ultimo_tramo["id"],
            "conecta_tramo_der": None
        }

    return apoyos

def sumar_longitudes(tramos):
    return sum(tramo.get("longitud", 0) for tramo in tramos)

def listar_cargas_repartidas(nivel_viga, niveles_datos):
    """
    Lista las cargas repartidas disponibles para una viga en 'nivel_viga'.
    - Losas del mismo nivel que la viga.
    - Todas las cargas repartidas del nivel superior, si existe.
    
    Retorna un dict con grupos separados:
    {
        "losas": { idx: (nombre_losa, (valor_A, valor_B, momento), unidad), ... },
        "otros": { idx: (nombre_elem, valor, unidad), ... }
    }
    """
    cargas = {"losas": {}, "otros": {}}
    idx = 1
    
    # Orden lógico explícito para niveles
    orden_niveles = ["SS", "PB", "1P", "2P", "3P", "4P"]  # Agregá más si necesitás

    # Filtrar solo los niveles que están realmente en el proyecto
    niveles = [n for n in orden_niveles if n in niveles_datos]

    try:
        nivel_idx = niveles.index(nivel_viga)
        nivel_sup = niveles[nivel_idx + 1] if nivel_idx + 1 < len(niveles) else nivel_viga
    except ValueError:
        nivel_sup = nivel_viga 

    # Cargar losas del mismo nivel
    losas = niveles_datos.get(nivel_viga, {}).get("losas", {})
    for nombre_losa, info in losas.items():
        reac = info.get("reacciones", {})
        valor_A = reac.get("valor_A", {}).get("valor", 0)
        unidad_A = reac.get("valor_A", {}).get("unidad", "kN/m")

        valor_B = reac.get("valor_B", {}).get("valor", 0)  # Si no existe, cero
        unidad_B = reac.get("valor_B", {}).get("unidad", unidad_A)

        momento = reac.get("momento_voladizo", {}).get("valor", 0)
        unidad_momento = reac.get("momento_voladizo", {}).get("unidad", "kNm")

        # Guardar las cargas de losas como un solo ítem con todos los valores y unidades
        cargas["losas"][idx] = (nombre_losa, (valor_A, valor_B, momento), (unidad_A, unidad_B, unidad_momento))
        idx += 1

    # Cargas repartidas del nivel superior
    otros = niveles_datos.get(nivel_sup, {})
    tipos_permitidos = {"mamposterias", "encadenados_refuerzos", "tabiques"}

    for tipo_elem, elems in otros.items():
        if tipo_elem not in tipos_permitidos:
            continue
        for nombre_elem, info in elems.items():
            if info.get("tipo_carga") == "distribuida":
                reac = info.get("reacciones", {})
                valor = None
                unidad = "kN/m"
                if isinstance(reac, dict):
                    if "valor" in reac:
                        valor = reac.get("valor")
                        unidad = reac.get("unidad", unidad)
                    elif "valor_A" in reac and "valor_B" in reac:
                        vA = reac.get("valor_A", {}).get("valor", 0)
                        vB = reac.get("valor_B", {}).get("valor", 0)
                        valor = (vA + vB) / 2
                        unidad = reac.get("valor_A", {}).get("unidad", unidad)
                if valor and valor > 0:
                    cargas["otros"][idx] = (nombre_elem, valor, unidad)
                    idx += 1

    return cargas

def mostrar_resumen_cargas(cargas):
    print("\nResumen de cargas seleccionadas:")
    for clave, carga in cargas.items():
        tipo = carga.get("tipo", "desconocido")
        componentes = ", ".join(carga.get("componentes", []))
        
        if tipo == "distribuida":
            distrib = carga.get("distribuida", {})
            valor = distrib.get("valor", 0)
            unidad = distrib.get("unidad", "u")

            if isinstance(valor, (list, tuple)):
                unidades = unidad if isinstance(unidad, (list, tuple)) else [unidad]*len(valor)
                valores_texto = ", ".join(f"{v:.2f} {u}" for v, u in zip(valor, unidades))
                print(f" {clave}: {valores_texto} distribuidos de {componentes}")
            else:
                print(f" {clave}: {valor:.2f} {unidad} distribuida de {componentes}")

        elif tipo == "momento":
            valor = carga.get("valor", 0)
            unidad = carga.get("unidad", "u")
            print(f" {clave}: {valor:.2f} {unidad} momento de {componentes}")
        else:
            print(f" {clave}: tipo {tipo} de {componentes}")

def sumar_cargas(cargas):
    total_distribuida = 0.0
    total_puntual = 0.0
    unidad = None
    for carga in cargas.values():
        if carga.get("tipo") in ["distribuida", "compuesta"]:
            val = carga.get("distribuida", {}).get("valor", 0)
            if unidad is None:
                unidad = carga.get("distribuida", {}).get("unidad", "u")
            total_distribuida += val
        elif carga.get("tipo") == "puntual":
            val = carga.get("valor", 0)  # Aquí corregido
            total_puntual += val
    return total_distribuida, total_puntual, unidad

def generar_cargas_viga_interactivo(nombre_viga, nivel_viga, niveles_datos, ruta_guardado):
    cargas = listar_cargas_repartidas(nivel_viga, niveles_datos)

    print(f"\n--- Cargas de losas del mismo nivel ---")
    contador = 1
    idx_a_indice = {}
    for idx, (nombre_losa, valores, unidades) in cargas["losas"].items():
        valor_A, valor_B, momento = valores
        unidad_A, unidad_B, unidad_momento = unidades
        print(f" {contador}. {nombre_losa} (reacción A): {valor_A} {unidad_A}")
        idx_a_indice[contador] = (idx, "A")
        contador += 1
        print(f" {contador}. {nombre_losa} (reacción B): {valor_B} {unidad_B}")
        idx_a_indice[contador] = (idx, "B")
        contador += 1
        print(f" {contador}. {nombre_losa} (momento): {momento} {unidad_momento}")
        idx_a_indice[contador] = (idx, "M")
        contador += 1

    print(f"\n--- Otros elementos del nivel superior ---")
    for idx_otro, (nombre_elem, valor, unidad) in cargas["otros"].items():
        print(f" {contador}. {nombre_elem}: {valor} {unidad}")
        idx_a_indice[contador] = (idx_otro, "O")
        contador += 1

    def procesar_seleccion(seleccion):
        total_carga = 0
        total_momento = 0
        componentes_carga = []
        componentes_momento = []
        for i in seleccion:
            if i not in idx_a_indice:
                continue
            idx_original, tipo = idx_a_indice[i]
            if tipo == "A":
                valor = cargas["losas"][idx_original][1][0]
                total_carga += valor
                componentes_carga.append(f"{cargas['losas'][idx_original][0]} (reacción A)")
            elif tipo == "B":
                valor = cargas["losas"][idx_original][1][1]
                total_carga += valor
                componentes_carga.append(f"{cargas['losas'][idx_original][0]} (reacción B)")
            elif tipo == "M":
                valor = cargas["losas"][idx_original][1][2]
                total_momento += valor
                componentes_momento.append(f"{cargas['losas'][idx_original][0]} (momento)")
            elif tipo == "O":
                valor = cargas["otros"][idx_original][1]
                total_carga += valor
                componentes_carga.append(cargas["otros"][idx_original][0])
        return total_carga, total_momento, componentes_carga, componentes_momento

    cargas_guardar = {}
    numero_Q = 1

    while True:
        seleccion = input(f"Elegí los números de carga para usar en Q{numero_Q} (separados por coma, ENTER para terminar): ").strip()
        if seleccion == "":
            break
        seleccion = [int(x) for x in seleccion.split(",") if x.strip().isdigit()]
        total_carga, momento, comp_carga, comp_momento = procesar_seleccion(seleccion)

        if total_carga > 0 or abs(momento) > 1e-6:
            cargas_guardar[f"Q{numero_Q}"] = {}
            if total_carga > 0:
                cargas_guardar[f"Q{numero_Q}"]["total"] = {
                    "tipo": "distribuida",
                    "distribuida": {
                        "valor": round(total_carga, 3),
                        "unidad": "kN/m"
                    },
                    "componentes": comp_carga
                }
            if abs(momento) > 1e-6:
                cargas_guardar[f"Q{numero_Q}"]["momento"] = {
                    "tipo": "momento",
                    "valor": round(momento, 3),
                    "unidad": "kNm",
                    "componentes": comp_momento
                }

            print(f"\nResumen de cargas seleccionadas para Q{numero_Q}:")
            print(f" total: {round(total_carga, 2)} kN/m")
            if abs(momento) > 1e-6:
                print(f" momento: {round(momento, 2)} kNm")

        numero_Q += 1

    # Cargas puntuales sin preguntar posición ni usar longitud
    while True:
        agregar_puntual = input("¿Querés agregar una carga puntual? (s/n): ").strip().lower()
        if agregar_puntual != "s":
            break
        try:
            valor = float(input("  - Valor de la carga puntual [kN]: "))
            key = f"P{len([k for k in cargas_guardar.keys() if k.startswith('P')]) + 1}"
            cargas_guardar[key] = {
                "tipo": "puntual",
                "valor": valor,
                # Sin posición, porque no preguntás ni usás longitud
            }
            print(f"✅ Carga puntual {key} agregada.")
        except ValueError:
            print("Entrada inválida. Probá de nuevo.")

    if os.path.exists(ruta_guardado):
        with open(ruta_guardado, "r", encoding="utf-8") as f:
            datos_guardados = json.load(f)
    else:
        datos_guardados = {}

    datos_guardados[nombre_viga] = cargas_guardar

    with open(ruta_guardado, "w", encoding="utf-8") as f:
        json.dump(datos_guardados, f, indent=2, ensure_ascii=False)

    print(f"\n✅ Cargas para la viga {nombre_viga} guardadas en {ruta_guardado}")

    return cargas_guardar

def obtener_propiedades_materiales_viga(datos_viga):
    propiedades_calc = datos_viga.setdefault('propiedades_calculo', {})

    fc = propiedades_calc.get('fc')
    if fc is None:
        fc = datos_viga.get("materiales", {}).get("fc")

    if fc is None:
        print("⚠️ No se definió fc en la viga. Elegí un valor:")
        opciones = [17, 20, 25, 30]
        for i, op in enumerate(opciones, 1):
            print(f"{i}. fc = {op} MPa")
        while True:
            try:
                eleccion = int(input("Elegí una opción (1-4): ")) - 1
                if 0 <= eleccion < len(opciones):
                    fc = opciones[eleccion]
                    break
                else:
                    print("❌ Opción inválida, intentá de nuevo.")
            except ValueError:
                print("❌ Por favor ingresá un número válido.")

        propiedades_calc['fc'] = fc

    Ec = 4700 * math.sqrt(fc)  # cálculo estándar de módulo de elasticidad
    propiedades_calc['Ec'] = round(Ec, 1)

    return {
        "fc": fc,
        "Ec": propiedades_calc['Ec']
    }

def predimensionar_viga_por_tramos(tramos, ancho_m=0.20):
    """
    Calcula una altura razonable de viga en base a los tramos.
    Todos los valores se trabajan en metros.
    """

    alturas_estimadas = []

    for tramo in tramos:
        lc = tramo.get("longitud", 0)  # en metros
        tipo = tramo.get("tipo", "").lower()

        if tipo == "t":
            tipo = "tramo"
        elif tipo == "v":
            tipo = "voladizo"

        if tipo == "voladizo":
            h = lc / 8
        else:
            h = lc / 12.5

        alturas_estimadas.append(h)

    altura_final = round(max(alturas_estimadas), 3)

    return {
        "b": ancho_m,        # ancho en metros
        "h": altura_final    # altura en metros
    }

def calcular_inercia_viga(datos_viga):
    """
    Calcula la inercia I en m⁴, asumiendo b y h en metros.
    """
    b = datos_viga['dimensiones']['b']
    h = datos_viga['dimensiones']['h']

    if b <= 0 or h <= 0:
        raise ValueError("Dimensiones de la viga deben ser mayores que cero")

    I = (b * h**3) / 12  # inercia en m⁴
    return I

def calcular_rigidez_viga(Ec, I):
    """
    Calcula la rigidez EI/L con Ec en MPa, I en m⁴, L en m.
    Devuelve rigidez en kN/m (o kN·m según contexto).
    """
    Ec_kN_m2 = Ec * 1000  # MPa a kN/m²
    EI = Ec_kN_m2 * I     # EI en kN·m²
    return EI

def asignar_cargas_a_tramos(tramos, cargas_viga):
    """
    Asigna cargas distribuidas, cargas puntuales y momentos a tramos según rango y posición.

    Args:
        tramos (list): Lista de dicts con tramos y sus longitudes y posiciones.
        cargas_viga (dict): Diccionario con cargas (ej: Q1: {valor, rango, tipo: 'distribuida'|'punta'|'momento', posicion?})

    Returns:
        dict: Diccionario con cargas asignadas por tramo, cada tramo con:
            - 'cargas_distribuidas': lista de dicts {intensidad, longitud}
            - 'cargas_puntuales': lista de dicts {valor, posicion_relativa}
            - 'momentos': lista de dicts {valor, posicion_relativa}
    """
    pos_actual = 0
    tramos_pos = []
    for tramo in tramos:
        inicio = pos_actual
        fin = inicio + tramo["longitud"]
        tramos_pos.append({
            "id": tramo["id"],
            "inicio": inicio,
            "fin": fin,
            "longitud": tramo["longitud"],
            "apoyos": tramo.get("apoyos", []),
        })
        pos_actual = fin

    cargas_por_tramo = {}

    for tramo in tramos_pos:
        cargas_por_tramo[tramo["id"]] = {
            "cargas_distribuidas": [],
            "cargas_puntuales": [],
            "momentos": []
        }

        for q_key, q_info in cargas_viga.items():
            tipo = q_info.get("tipo", "distribuida")  # default distribuidas
            x1, x2 = q_info["rango"]
            carga_inicio = max(x1, tramo["inicio"])
            carga_fin = min(x2, tramo["fin"])
            longitud_superposicion = carga_fin - carga_inicio

            if tipo == "distribuida":
                if longitud_superposicion > 0:
                    valor_carga = q_info.get("valor")
                    if valor_carga is None:
                        valor_carga = q_info.get("total", {}).get("distribuida", {}).get("valor", 0)

                    componentes_detalle = q_info.get("total", {}).get("componentes", [])

                    cargas_por_tramo[tramo["id"]]["cargas_distribuidas"].append({
                        "intensidad": round(valor_carga, 3),
                        "longitud": round(longitud_superposicion, 3),
                        "componentes": [q_key], # nombre
                        "detalle_componentes": componentes_detalle
                    })

            elif tipo == "puntual":
                # Posición relativa dentro del tramo si está dentro
                pos_punta = q_info.get("posicion")
                if pos_punta is not None and tramo["inicio"] <= pos_punta <= tramo["fin"]:
                    posicion_relativa = pos_punta - tramo["inicio"]
                    valor_carga = q_info.get("valor", 0)
                    cargas_por_tramo[tramo["id"]]["cargas_puntuales"].append({
                        "valor": round(valor_carga, 3),
                        "posicion": round(posicion_relativa, 3),
                        "componentes": [q_key]
                    })

            elif tipo == "momento":
                pos_momento = q_info.get("posicion")
                if pos_momento is not None and tramo["inicio"] <= pos_momento <= tramo["fin"]:
                    posicion_relativa = pos_momento - tramo["inicio"]
                    valor_momento = q_info.get("valor", 0)
                    cargas_por_tramo[tramo["id"]]["momentos"].append({
                        "valor": round(valor_momento, 3),
                        "posicion": round(posicion_relativa, 3)
                    })

    return cargas_por_tramo

def calcular_carga_equivalente_por_tramo(cargas_tramo):
    total_dist = 0
    momento_dist = 0

    for carga in cargas_tramo.get("cargas_distribuidas", []):
        intensidad = carga["intensidad"]
        longitud = carga["longitud"]
        carga_total = intensidad * longitud
        centroide = longitud / 2

        total_dist += carga_total
        momento_dist += carga_total * centroide

    total_punt = 0
    momento_punt = 0

    for carga in cargas_tramo.get("cargas_puntuales", []):
        valor = carga["valor"]
        posicion = carga["posicion"]
        total_punt += valor
        momento_punt += valor * posicion

    carga_total = total_dist + total_punt

    if carga_total == 0:
        posicion_equivalente = 0
    else:
        posicion_equivalente = (momento_dist + momento_punt) / carga_total

    return {
        "carga_equivalente": round(carga_total, 3),
        "posicion_equivalente": round(posicion_equivalente, 3)
    }

def clasificar_tipo_apoyo(apoyo_id, apoyo, tramos_dict):
    izq = apoyo.get("izq")
    der = apoyo.get("der")

    # Asegurarse de que existen en el diccionario y no sean None
    tipo_izq = tramos_dict.get(izq, {}).get("tipo") if izq else None
    tipo_der = tramos_dict.get(der, {}).get("tipo") if der else None

    if tipo_izq == "tramo" and tipo_der == "tramo":
        return "empotramiento"
    
    return "simple"

def etiquetar_apoyos(apoyos, tramos):
    tramos_dict = {t["id"]: t for t in tramos if "id" in t and "tipo" in t}
    for apoyo_id, apoyo in apoyos.items():
        # Cambiar a buscar claves nuevas "izq" y "der"
        if "izq" in apoyo or "der" in apoyo:
            apoyo["tipo_apoyo"] = clasificar_tipo_apoyo(apoyo_id, apoyo, tramos_dict)

def hay_voladizo_conectado(apoyo_id, tramos, tramo_actual_id):
    """Devuelve True si el apoyo tiene un voladizo conectado, excepto el tramo actual."""
    for tid, tramo in tramos.items():
        if tid == tramo_actual_id:
            continue
        if tramo["tipo"] == "voladizo":
            izq = tramo.get("apoyo_izq")
            der = tramo.get("apoyo_der")
            if apoyo_id == izq or apoyo_id == der:
                return True
    return False

def momento_empotramiento(
    tramo,
    q=None,
    tipo_apoyo_izq=None,
    tipo_apoyo_der=None,
    tipo_tramo=None,
    apoyo_izq_id=None,
    apoyo_der_id=None,
    tramos_all=None,
    tramo_id=None,
    cargas_puntuales=None,
    debug=False
):
    L = tramo["longitud"]
    
    if q is None:
        q = sum(c["intensidad"] for c in tramo.get("cargas_distribuidas", []))

    M_izq = M_der = 0
    momentos_puntuales_izq = 0
    momentos_puntuales_der = 0

    def momento_carga_puntual(P, a, L, tipo_apoyo_izq, tipo_apoyo_der):
        b = L - a
        if tipo_apoyo_izq == "empotramiento" and tipo_apoyo_der == "empotramiento":
            return (-P * a * b**2 / L**2, -P * a**2 * b / L**2)
        elif tipo_apoyo_izq == "empotramiento":
            return (-P * a * b / (2 * L) * (1 + a / L), 0)
        elif tipo_apoyo_der == "empotramiento":
            return (0, -P * a * b / (2 * L) * (1 + a / L))
        return (0, 0)

    # 🔍 Calcular momentos por carga puntual
    if cargas_puntuales:
        for carga in cargas_puntuales:
            P = carga["valor"]
            a = carga["posicion"]
            if debug:
                print(f"⚡ Carga puntual: valor={P}, posición={a} en tramo {tramo_id}")

            if tipo_tramo == "voladizo":
                if tipo_apoyo_izq == "simple":
                    momento = -P * a
                    momentos_puntuales_izq += momento
                    if debug:
                        print(f"  → Voladizo izq: M = {momento}")
                elif tipo_apoyo_der == "simple":
                    a_ = L - a
                    momento = -P * a_
                    momentos_puntuales_der += momento
                    if debug:
                        print(f"  → Voladizo der: M = {momento}")
            else:
                M_i, M_d = momento_carga_puntual(P, a, L, tipo_apoyo_izq, tipo_apoyo_der)
                momentos_puntuales_izq += M_i
                momentos_puntuales_der += M_d
                if debug:
                    print(f"  → Tramo clásico: M_izq = {M_i}, M_der = {M_d}")

    # 🔧 Cálculo del momento por carga distribuida
    if tipo_tramo == "voladizo":
        momento_q = -q * L**2 / 2
        if tipo_apoyo_izq == "simple":
            M_izq = momento_q + momentos_puntuales_izq
            M_der = 0
        elif tipo_apoyo_der == "simple":
            M_der = momento_q + momentos_puntuales_der
            M_izq = 0
    elif tipo_tramo == "tramo":
        if tipo_apoyo_izq == "empotramiento" and tipo_apoyo_der == "empotramiento":
            M_izq = M_der = -q * L**2 / 16
        elif tipo_apoyo_izq == "empotramiento" and tipo_apoyo_der == "simple":
            M_izq = -q * L**2 / 18
            M_der = 0 if hay_voladizo_conectado(apoyo_der_id, tramos_all, tramo_id) else -q * L**2 / 34
        elif tipo_apoyo_izq == "simple" and tipo_apoyo_der == "empotramiento":
            M_der = -q * L**2 / 18
            M_izq = 0 if hay_voladizo_conectado(apoyo_izq_id, tramos_all, tramo_id) else -q * L**2 / 34
        elif tipo_apoyo_izq == "simple" and tipo_apoyo_der == "simple":
            M_izq = 0 if hay_voladizo_conectado(apoyo_izq_id, tramos_all, tramo_id) else -q * L**2 / 40
            M_der = 0 if hay_voladizo_conectado(apoyo_der_id, tramos_all, tramo_id) else -q * L**2 / 40

        # 💥 Sumás recién acá los momentos de cargas puntuales
        M_izq += momentos_puntuales_izq
        M_der += momentos_puntuales_der

    return (M_izq, M_der)

def coeficientes_rigidez(W1, W2):
    suma = W1 + W2
    return W1/suma, W2/suma

def coef_transmision(I1, I2):
    return I1 / (I1 + I2) if (I1 + I2) != 0 else 0.5

def mapa_tramo_a_apoyos(apoyos):
    tramo_a_apoyos = {}
    for apoyo_id, apoyo in apoyos.items():
        # Si el apoyo conecta al tramo por su lado izquierdo, ese tramo tiene apoyo a la derecha
        tramo_izq = apoyo.get("izq")
        if tramo_izq:
            if tramo_izq not in tramo_a_apoyos:
                tramo_a_apoyos[tramo_izq] = [None, None]
            tramo_a_apoyos[tramo_izq][1] = apoyo_id  # Apoyo DERECHO del tramo

        # Si el apoyo conecta al tramo por su lado derecho, ese tramo tiene apoyo a la izquierda
        tramo_der = apoyo.get("der")
        if tramo_der:
            if tramo_der not in tramo_a_apoyos:
                tramo_a_apoyos[tramo_der] = [None, None]
            tramo_a_apoyos[tramo_der][0] = apoyo_id  # Apoyo IZQUIERDO del tramo

    return tramo_a_apoyos

def clasificar_apoyos_y_tramos(apoyos):
    tramo_a_apoyos = mapa_tramo_a_apoyos(apoyos)
    
    # Contar cuántos tramos conecta cada apoyo
    apoyo_a_tramos = {apoyo_id: 0 for apoyo_id in apoyos.keys()}
    for tramo, (ap_izq, ap_der) in tramo_a_apoyos.items():
        if ap_izq in apoyo_a_tramos:
            apoyo_a_tramos[ap_izq] += 1
        if ap_der in apoyo_a_tramos:
            apoyo_a_tramos[ap_der] += 1

    # Clasificar apoyos: extremo (1 tramo) o intermedio (2 o más tramos)
    tipo_apoyo = {}
    for apoyo_id, count in apoyo_a_tramos.items():
        tipo_apoyo[apoyo_id] = "intermedio" if count > 1 else "extremo"

    # Clasificar tramos por configuración de sus apoyos
    tipo_tramo = {}
    for tramo, (ap_izq, ap_der) in tramo_a_apoyos.items():
        izq_tipo = tipo_apoyo.get(ap_izq)
        der_tipo = tipo_apoyo.get(ap_der)
        
        if (izq_tipo == "extremo" and der_tipo == "intermedio") or \
           (der_tipo == "extremo" and izq_tipo == "intermedio") or \
           (izq_tipo == "extremo" and der_tipo == "extremo"):
            tipo_tramo[tramo] = "voladizo"
        else:
            tipo_tramo[tramo] = "continuo"

    # 👉 Excepción especial: si hay exactamente 2 tramos, se consideran continuos
    if len(tipo_tramo) == 2:
        for tramo_id in tipo_tramo:
            tipo_tramo[tramo_id] = "continuo"

    return tipo_apoyo, tipo_tramo

def asignar_apoyos_a_tramos(tramos, apoyos):
    # Crear un dict para acceso rápido a tramos por id
    tramos_dict = {tramo["id"]: tramo for tramo in tramos}

    # Inicializar apoyos en tramos
    for tramo in tramos:
        tramo["apoyo_izq"] = None
        tramo["apoyo_der"] = None

    for apoyo_id, apoyo in apoyos.items():
        t_izq = apoyo.get("izq")  # tramo a la izquierda del apoyo
        t_der = apoyo.get("der")  # tramo a la derecha del apoyo

        # El apoyo está al límite derecho del tramo izquierdo
        if t_izq:
            tramo_izq = tramos_dict.get(t_izq)
            if tramo_izq:
                tramo_izq["apoyo_der"] = apoyo_id
            else:
                print(f"⚠️ Apoyo {apoyo_id} refiere tramo izquierdo {t_izq} no existente.")

        # El apoyo está al límite izquierdo del tramo derecho
        if t_der:
            tramo_der = tramos_dict.get(t_der)
            if tramo_der:
                tramo_der["apoyo_izq"] = apoyo_id
            else:
                print(f"⚠️ Apoyo {apoyo_id} refiere tramo derecho {t_der} no existente.")

def validar_equilibrio_vertical(tramos, cargas, reacciones):
    carga_total = 0
    for tramo_id, tramo in tramos.items():
        L = tramo["longitud"]
        # Sumo cargas distribuidas (q * L)
        q_tramo = sum(c.get("intensidad", 0) for c in cargas.get(tramo_id, {}).get("cargas_distribuidas", []))
        carga_total += q_tramo * L
        
        # Si querés sumar cargas puntuales después, acá se puede agregar

    reacciones_total = sum(reacciones.values())

    print(f"\n🔍 Validación de equilibrio vertical:")
    print(f"  Suma de cargas aplicadas = {carga_total:.3f} kN")
    print(f"  Suma de reacciones calculadas = {reacciones_total:.3f} kN")

    diferencia = abs(carga_total - reacciones_total)
    if diferencia < 1e-3:
        print("✅ ¡Equilibrio vertical OK! Las reacciones suman las cargas.")
    else:
        print(f"⚠️ ¡Alerta! Desequilibrio detectado: diferencia = {diferencia:.3f} kN")

def lado_del_apoyo_para_tramo(apoyo_id, tramo_id, apoyos):
    if apoyo_id not in apoyos:
        return None
    apoyo = apoyos[apoyo_id]
    if apoyo.get("izq") == tramo_id:
        return "izq"
    elif apoyo.get("der") == tramo_id:
        return "der"
    return None

def calcular_momento_cargas_puntuales(cargas_puntuales, L):
    momento_total = 0.0
    for carga in cargas_puntuales:
        x_carga = carga.get("posicion", 0.0)
        P = carga.get("intensidad", 0.0)
        # Momento = P * distancia al apoyo (en este caso apoyo izquierdo = 0)
        # Distancia = x_carga (si apoyo es a la izquierda)
        # Si querés desde otro lado, se adapta, pero para ahora desde apoyo izq.
        momento_total += P * x_carga
    return momento_total

def construir_puntos_con_cargas(L, n, cargas_puntuales):
    dx = L / (n - 1)
    puntos = [i * dx for i in range(n)]
    
    epsilon = 1e-6
    for carga in cargas_puntuales:
        x_c = carga["posicion"]
        if 0 < x_c < L:
            punto_antes = x_c - epsilon
            punto_despues = x_c + epsilon
            if punto_antes > 0 and punto_antes not in puntos:
                puntos.append(punto_antes)
            if x_c not in puntos:
                puntos.append(x_c)
            if punto_despues < L and punto_despues not in puntos:
                puntos.append(punto_despues)
    
    puntos = sorted(puntos)
    return puntos

def calcular_momentos_tramo_simple(tramo, R_izq, q, M_izq=0.0, cargas_puntuales=None, n=10):
    if cargas_puntuales is None:
        cargas_puntuales = []
        
    L = tramo["longitud"]
    puntos_x = construir_puntos_con_cargas(L, n, cargas_puntuales)
    momentos_puntos = []
    cortante_puntos = []

    for x in puntos_x:

        # Momento y cortante por carga distribuida y reacción
        # Corte inicial por reacción y carga distribuida
        Vx = R_izq - q * x

        # Momento inicial por carga distribuida y reacción
        Mx = M_izq + R_izq * x - (q * x**2) / 2

        # Ajuste por cargas puntuales
        for carga in cargas_puntuales:
            x_c = carga["posicion"]
            P = carga["valor"]

            if x >= x_c:
                Mx -= P * (x - x_c)  # momento: efecto acumulado después de la carga
            if x > x_c:
                Vx -= P              # corte: salto brusco justo después de la carga

        momentos_puntos.append((x, Mx))
        cortante_puntos.append((x, Vx))

    # Encontrar el intervalo donde el cortante cambia de signo (corte = 0)
    x_corte = None
    momento_corte = None
    for i in range(1, len(cortante_puntos)):
        V1 = cortante_puntos[i-1][1]
        V2 = cortante_puntos[i][1]
        if V1 * V2 <= 0:  # cambio de signo o es cero
            x1 = cortante_puntos[i-1][0]
            x2 = cortante_puntos[i][0]
            # Interpolación lineal para x_corte
            if V2 != V1:
                x_corte = x1 - V1 * (x2 - x1) / (V2 - V1)
            else:
                x_corte = x1

            # Interpolación lineal para momento en x_corte
            M1 = momentos_puntos[i-1][1]
            M2 = momentos_puntos[i][1]
            if x2 != x1:
                momento_corte = M1 + (M2 - M1) * (x_corte - x1) / (x2 - x1)
            else:
                momento_corte = M1
            break

    # Si no encontró cambio de signo (corte), usar el momento en el apoyo izquierdo (x=0)
    if x_corte is None:
        x_corte = 0.0
        momento_corte = momentos_puntos[0][1]

    # Posiciones de momento cero (inflección) para info extra
    posiciones_cero = []
    for i in range(1, len(momentos_puntos)):
        M1 = momentos_puntos[i-1][1]
        M2 = momentos_puntos[i][1]
        if M1 * M2 < 0:
            x1 = momentos_puntos[i-1][0]
            x2 = momentos_puntos[i][0]
            x0 = x1 - M1 * (x2 - x1) / (M2 - M1)
            posiciones_cero.append(x0)

    return {
        "momento_tramo": momento_corte,
        "x_momento_tramo": x_corte,
        "posiciones_cero": posiciones_cero,
        "datos_graficos": {
            "x": [p[0] for p in momentos_puntos],
            "momentos": [p[1] for p in momentos_puntos],
            "corte_x": [p[0] for p in cortante_puntos],
            "corte": [p[1] for p in cortante_puntos],
            "cargas_puntuales": [
                {"x": carga.get("posicion", 0.0), "P": carga.get("valor", 0.0)}
                for carga in cargas_puntuales
            ]
        }
    }

def metodo_cross(viga_info, tramo_a_apoyos, tipo_apoyo, tipo_tramo):
    tramos = {t["id"]: t for t in viga_info["tramos"]}
    apoyos = viga_info["apoyos"]
    cargas = viga_info["cargas_por_tramo"]
    I = viga_info["dimensiones"]["inercia"]
    E_mpa = viga_info["propiedades_calculo"]["Ec"]
    E = E_mpa * 1e6 

    # 0. Asignar apoyos a tramos (muy importante)
    #asignar_apoyos_a_tramos(list(tramos.values()), apoyos)

    # --- Aquí va el bloque de momentos empotrados ---
    momentos_empotrados = {}
    print("🔍 Calculando momentos empotrados por tramo:")
    for tramo_id, tramo in tramos.items():
        apoyo_izq_id = tramo.get("apoyo_izq")
        apoyo_der_id = tramo.get("apoyo_der")
    
        tipo_apoyo_izq = apoyos[apoyo_izq_id]["tipo_apoyo"] if apoyo_izq_id else None
        tipo_apoyo_der = apoyos[apoyo_der_id]["tipo_apoyo"] if apoyo_der_id else None

        q_tramo = sum(c.get("intensidad", 0) for c in cargas.get(tramo_id, {}).get("cargas_distribuidas", []))

        cargas_puntuales_tramo = cargas.get(tramo_id, {}).get("cargas_puntuales", [])
        
        momentos_empotrados[tramo_id] = momento_empotramiento(
            tramo,
            q=q_tramo,
            tipo_apoyo_izq=tipo_apoyo_izq,
            tipo_apoyo_der=tipo_apoyo_der,
            tipo_tramo=tramo["tipo"],
            apoyo_izq_id=apoyo_izq_id,
            apoyo_der_id=apoyo_der_id,
            tramos_all=tramos,
            tramo_id=tramo_id,
            cargas_puntuales=cargas_puntuales_tramo,# <-- PASAR las cargas puntuales aquí
            debug=True  
        )

        print(f"  Tramo {tramo_id}: Momentos empotrados = {momentos_empotrados[tramo_id]}")


    rigideces = {}
    for t_id, tramo in tramos.items():
        L = tramo["longitud"]
        K = 0.70 if tramo["tipo"] == "tramo" else 0.50
        EI = E * I
        rigidez = (EI / L) * K
        rigideces[t_id] = rigidez
        print(f"Tramo {t_id}: Rigidez = {rigidez}")

    momentos_nodos = {}

    for apoyo_id, apoyo in apoyos.items():
        if apoyo["tipo_apoyo"] == "empotramiento":
            t_izq = apoyo["izq"]
            t_der = apoyo["der"]

            W1 = rigideces[t_izq]
            W2 = rigideces[t_der]
            C1, C2 = coeficientes_rigidez(W1, W2)

            M1_izq, M1_der = momentos_empotrados[t_izq]
            M2_izq, M2_der = momentos_empotrados[t_der]

            dM = -M1_der + M2_izq

            M1_der_corregido = M1_der + C1 * dM
            M2_izq_corregido = M2_izq - C2 * dM

            # Guardamos con signos opuestos para izq y der
            momentos_nodos[apoyo_id] = {
                "izq": -M1_der_corregido,
                "der": M2_izq_corregido
            }
            print(f"Apoyo empotramiento {apoyo_id}: momento nodo corregido = {momentos_nodos[apoyo_id]}")

        elif apoyo["tipo_apoyo"] == "simple":
            t_izq = apoyo.get("izq")
            t_der = apoyo.get("der")
            momento_nodo = 0.0

            if t_izq:
                M_izq, M_der = momentos_empotrados.get(t_izq, (0, 0))
                print(f"Apoyo simple {apoyo_id} - tramo izq {t_izq}: M_izq={M_izq}, M_der={M_der}")
                if tramos[t_izq]["tipo"] == "voladizo" and abs(M_der) > 1e-9:
                    momento_nodo = M_der
                elif abs(M_der) > 1e-9:
                    momento_nodo = M_der

            if t_der:
                M_izq, M_der = momentos_empotrados.get(t_der, (0, 0))
                print(f"Apoyo simple {apoyo_id} - tramo der {t_der}: M_izq={M_izq}, M_der={M_der}")
                if tramos[t_der]["tipo"] == "voladizo" and abs(M_izq) > 1e-9:
                    momento_nodo = M_izq
                elif abs(M_izq) > 1e-9:
                    momento_nodo = M_izq

            momentos_nodos[apoyo_id] = {
                "izq": +abs(momento_nodo),
                "der": -abs(momento_nodo)
            }
            print(f"Apoyo simple {apoyo_id}: momento nodo = izq {momentos_nodos[apoyo_id]['izq']}, der {momentos_nodos[apoyo_id]['der']}")


    # Inicializamos diccionario de reacciones
    reacciones = {}

    # Primero calculamos voladizos
    for tramo_id, tramo in tramos.items():
        tipo = tramo.get("tipo", "tramo")
        if tipo == "voladizo":
            L = tramo["longitud"]
            apoyo_izq_id = tramo.get("apoyo_izq")
            apoyo_der_id = tramo.get("apoyo_der")

            q_tramo = sum(c.get("intensidad", 0) for c in cargas.get(tramo_id, {}).get("cargas_distribuidas", []))
            cargas_puntuales_tramo = cargas.get(tramo_id, {}).get("cargas_puntuales", [])

            def momento_apoyo(apoyo_id, lado):
                if not apoyo_id:
                    return 0.0
                momento = momentos_nodos.get(apoyo_id, {"izq": 0.0, "der": 0.0})
                if isinstance(momento, dict):
                    return momento.get(lado, 0.0)
                # Si es un valor directo (float/int), lo devuelve tal cual
                return momento

            momento_entrante_extremo_izq = momento_apoyo(apoyo_izq_id, "der")
            momento_entrante_extremo_der = momento_apoyo(apoyo_der_id, "izq")

            R_izq = 0.0
            R_der = 0.0

            if apoyo_izq_id is None and apoyo_der_id is not None:
                R_der = q_tramo * L
            elif apoyo_der_id is None and apoyo_izq_id is not None:
                R_izq = q_tramo * L

            for carga in cargas_puntuales_tramo:
                P = carga["valor"]
                a = carga["posicion"]
                b = L - a
                if apoyo_izq_id is None and apoyo_der_id is not None:
                    R_der += P
                    # No tocar momento nodal
                    # moment_extra = P * b
                    # Si querés acumular momentos, tenés que hacerlo con cuidado y solo si no existe
                    if apoyo_der_id not in momentos_nodos:
                        momentos_nodos[apoyo_der_id] = {"izq": 0.0, "der": 0.0}
                    # NO modificar momentos_nodos[apoyo_der_id]["izq"]
                    # momentos_nodos[apoyo_der_id]["izq"] += moment_extra
                elif apoyo_der_id is None and apoyo_izq_id is not None:
                    R_izq += P
                    if apoyo_izq_id not in momentos_nodos:
                        momentos_nodos[apoyo_izq_id] = {"izq": 0.0, "der": 0.0}
                    # NO modificar momentos_nodos[apoyo_izq_id]["der"]
                    # momentos_nodos[apoyo_izq_id]["der"] += -P * a

            # Guardar solo reacciones, no tocar momentos
            if apoyo_izq_id:
                if apoyo_izq_id not in reacciones:
                    reacciones[apoyo_izq_id] = {"izq": 0.0, "der": 0.0}
                lado = lado_del_apoyo_para_tramo(apoyo_izq_id, tramo_id, apoyos)
                if lado == "izq":
                    reacciones[apoyo_izq_id]["izq"] += R_izq
                else:
                    reacciones[apoyo_izq_id]["der"] += R_izq

            if apoyo_der_id:
                if apoyo_der_id not in reacciones:
                    reacciones[apoyo_der_id] = {"izq": 0.0, "der": 0.0}
                lado = lado_del_apoyo_para_tramo(apoyo_der_id, tramo_id, apoyos)
                if lado == "izq":
                    reacciones[apoyo_der_id]["izq"] += R_der
                else:
                    reacciones[apoyo_der_id]["der"] += R_der

            print(f"Voladizo {tramo_id}: R_izq = {R_izq:.3f}, R_der = {R_der:.3f}")

    # Ahora calculamos los tramos normales
    for tramo_id, tramo in tramos.items():
        tipo = tramo.get("tipo", "tramo")
        if tipo != "voladizo":
            L = tramo["longitud"]
            apoyo_izq_id = tramo.get("apoyo_izq")
            apoyo_der_id = tramo.get("apoyo_der")

            q_tramo = sum(c.get("intensidad", 0) for c in cargas.get(tramo_id, {}).get("cargas_distribuidas", []))
            cargas_puntuales_tramo = cargas.get(tramo_id, {}).get("cargas_puntuales", [])

            def momento_apoyo(apoyo_id, lado):
                if not apoyo_id:
                    return 0.0
                momento = momentos_nodos.get(apoyo_id, 0.0)
                if isinstance(momento, dict):
                    return momento.get(lado, 0.0)
                return momento

            momento_entrante_extremo_izq = momento_apoyo(apoyo_izq_id, "der")
            momento_entrante_extremo_der = momento_apoyo(apoyo_der_id, "izq")

            R_izq_puntual = 0.0
            R_der_puntual = 0.0

            for carga in cargas_puntuales_tramo:
                P = carga["valor"]
                a = carga["posicion"]
                b = L - a
                R_izq_puntual += P * b / L
                R_der_puntual += P * a / L

            R_izq = (q_tramo * L / 2) - (momento_entrante_extremo_der + momento_entrante_extremo_izq) / L + R_izq_puntual
            R_der = (q_tramo * L / 2) + (momento_entrante_extremo_der + momento_entrante_extremo_izq) / L + R_der_puntual

            if apoyo_izq_id:
                if apoyo_izq_id not in reacciones:
                    reacciones[apoyo_izq_id] = {"izq": 0.0, "der": 0.0}
                lado = lado_del_apoyo_para_tramo(apoyo_izq_id, tramo_id, apoyos)
                if lado == "izq":
                    reacciones[apoyo_izq_id]["izq"] += R_izq
                else:
                    reacciones[apoyo_izq_id]["der"] += R_izq

            if apoyo_der_id:
                if apoyo_der_id not in reacciones:
                    reacciones[apoyo_der_id] = {"izq": 0.0, "der": 0.0}
                lado = lado_del_apoyo_para_tramo(apoyo_der_id, tramo_id, apoyos)
                if lado == "izq":
                    reacciones[apoyo_der_id]["izq"] += R_der
                else:
                    reacciones[apoyo_der_id]["der"] += R_der

            print(f"Tramo {tramo_id}: R_izq = {R_izq:.3f}, R_der = {R_der:.3f}")
            
    # Calcular suma real de cargas aplicadas (distribuidas + puntuales) en cada tramo
    suma_cargas_aplicadas = 0.0
    unidad = "kN"  # Asumimos esta unidad por convención

    for tramo_id, tramo in tramos.items():
        L = tramo["longitud"]
        distribuidas = cargas.get(tramo_id, {}).get("cargas_distribuidas", [])
        puntuales = cargas.get(tramo_id, {}).get("cargas_puntuales", [])

        carga_dist = sum(c.get("intensidad", 0) * L for c in distribuidas)
        carga_punt = sum(c.get("valor", 0) for c in puntuales)

        suma_cargas_aplicadas += carga_dist + carga_punt

    # Sumar reacciones por apoyo
    reacciones_totales = {k: v["izq"] + v["der"] for k, v in reacciones.items()}
    suma_reacciones = sum(reacciones_totales.values())

    # Validar equilibrio con la suma total de reacciones:
    print(f"Suma cargas aplicadas (calculada): {suma_cargas_aplicadas:.3f} {unidad}")
    print(f"Suma reacciones calculadas: {suma_reacciones:.3f} {unidad}")

    resultados_calculo = {}
    for apoyo_id in set(list(momentos_nodos.keys()) + list(reacciones.keys())):
        momento = momentos_nodos.get(apoyo_id, 0.0)
        reacs = reacciones.get(apoyo_id, {"izq": 0.0, "der": 0.0})
        resultados_calculo[apoyo_id] = {
            "momento": momento,
            "reacciones": reacs
        }   

    momentos_tramos = {}
    print("\n📐 Calculando momentos internos por tramo:")

    def obtener_momento(apoyo_id, lado):
        if apoyo_id is None:
            return 0.0
        momento = momentos_nodos.get(apoyo_id, 0.0)
        if isinstance(momento, dict):
            return momento.get(lado, 0.0)
        return momento

    def obtener_reaccion(apoyo_id, lado):
        if apoyo_id is None:
            return 0.0
        reaccion = reacciones.get(apoyo_id, {"izq": 0.0, "der": 0.0})
        return reaccion.get(lado, 0.0)

    for tramo_id, tramo in tramos.items():
        apoyo_izq_id = tramo.get("apoyo_izq")
        apoyo_der_id = tramo.get("apoyo_der")
        L = tramo["longitud"]

        q = sum(c["intensidad"] for c in cargas.get(tramo_id, {}).get("cargas_distribuidas", []))
        cargas_puntuales = cargas.get(tramo_id, {}).get("cargas_puntuales", [])

        M_izq = obtener_momento(apoyo_izq_id, "der")
        M_der = obtener_momento(apoyo_der_id, "izq")
        R_izq = obtener_reaccion(apoyo_izq_id, "der")
        R_der = obtener_reaccion(apoyo_der_id, "izq")

        if isinstance(M_izq, dict):
            M_izq = M_izq.get("der", 0.0)
        if isinstance(M_der, dict):
            M_der = M_der.get("izq", 0.0)

        print(f"\n🛠 Tramo {tramo_id}: L={L}, q={q}")
        print(f"  Momentos nodales: M_izq={M_izq}, M_der={M_der}")
        print(f"  Reacciones nodales: R_izq={R_izq}, R_der={R_der}")
        print(f"  Cargas puntuales: {cargas_puntuales}")

        # 👇👇👇 ESTO FALTABA: meter tus bloques dentro de los if correctos
        if apoyo_izq_id is None and apoyo_der_id is not None:
            # Voladizo izquierdo libre
            momentos_puntos = []
            cortante_puntos = []

            cortante_actual = 0.0
            pos_anterior = 0.0

            momentos_puntos.append((0.0, 0.0))

            if any(abs(c["posicion"]) < 1e-8 for c in cargas_puntuales):
                P0 = sum(c["valor"] for c in cargas_puntuales if abs(c["posicion"]) < 1e-8)
                cortante_actual -= P0
            cortante_puntos.append((0.0, cortante_actual))  # ✅ SIEMPRE SE INCLUYE


            for carga in sorted(cargas_puntuales, key=lambda c: c["posicion"]):
                x_c = carga["posicion"]
                if abs(x_c) < 1e-8:
                    continue
                P = carga["valor"]
                momento_puntual = -P * x_c
                momentos_puntos.append((x_c, momento_puntual))

                cortante_actual -= q * (x_c - pos_anterior)
                cortante_puntos.append((x_c - 1e-6, cortante_actual))
                cortante_actual -= P
                cortante_puntos.append((x_c, cortante_actual))
                pos_anterior = x_c

            cortante_actual -= q * (L - pos_anterior)
            cortante_puntos.append((L, cortante_actual))

            momentos_puntos.append((L, -abs(M_der)))

            momento_info = {
                "momento_tramo": -abs(M_der),
                "x_momento_tramo": L,
                "posiciones_cero": [],
                "datos_graficos": {
                    "x": [x for x, _ in sorted(momentos_puntos)],
                    "momentos": [m for _, m in sorted(momentos_puntos)],
                    "corte_x": [x for x, _ in sorted(cortante_puntos)],
                    "corte": [v for _, v in sorted(cortante_puntos)],
                    "cargas_puntuales": [{"x": c["posicion"], "P": c["valor"]} for c in cargas_puntuales]
                }
            }

        elif apoyo_der_id is None and apoyo_izq_id is not None:
            # Voladizo derecho libre
            momentos_puntos = []
            cortante_puntos = []

            cortante_actual = R_izq
            pos_anterior = 0.0

            momentos_puntos.append((L, 0.0))  # extremo libre

            # Insertar corte inicial (empotramiento)
            cortante_puntos.append((0.0, cortante_actual))

            # Cargas puntuales intermedias
            for carga in sorted(cargas_puntuales, key=lambda c: c["posicion"]):
                x_c = carga["posicion"]
                if abs(x_c - L) < 1e-8:
                    continue  # se procesan aparte
                P = carga["valor"]
                momento_en_carga = -P * x_c
                momentos_puntos.append((x_c, momento_en_carga))

                cortante_actual -= q * (x_c - pos_anterior)
                cortante_puntos.append((x_c, cortante_actual))  # antes del salto
                cortante_actual -= P
                cortante_puntos.append((x_c + 1e-6, cortante_actual))  # después del salto
                pos_anterior = x_c

            # Degradación por carga distribuida hasta el extremo
            cortante_actual -= q * (L - pos_anterior)
            cortante_puntos.append((L, cortante_actual))  # antes del salto si hay carga puntual

            # Carga puntual en el extremo derecho
            cargas_en_extremo_der = [c for c in cargas_puntuales if abs(c["posicion"] - L) < 1e-8]
            if cargas_en_extremo_der:
                for carga in cargas_en_extremo_der:
                    P = carga["valor"]
                    cortante_actual -= P
                    cortante_puntos.append((L + 1e-6, cortante_actual))  # después del salto

            # Momento fijo en empotramiento
            momentos_puntos.append((0.0, -abs(M_izq)))

            momento_info = {
                "momento_tramo": -abs(M_izq),
                "x_momento_tramo": 0.0,
                "posiciones_cero": [],
                "datos_graficos": {
                    "x": [x for x, _ in sorted(momentos_puntos)],
                    "momentos": [m for _, m in sorted(momentos_puntos)],
                    "corte_x": [x for x, _ in sorted(cortante_puntos)],
                    "corte": [v for _, v in sorted(cortante_puntos)],
                    "cargas_puntuales": [{"x": c["posicion"], "P": c["valor"]} for c in cargas_puntuales]
                }
        }

        elif apoyo_izq_id is not None and apoyo_der_id is not None:
            # Tramo común con dos apoyos
            momento_info = calcular_momentos_tramo_simple(
                tramo,
                R_izq,
                q,
                M_izq=M_izq,
                cargas_puntuales=cargas_puntuales,
                n=10  # cantidad de puntos para discretización
            )
            print(f"  Momento tramo simple calculado: {momento_info['momento_tramo']}")

        momentos_tramos[tramo_id] = momento_info

    # Impresión resultados
    for tramo_id, momento_info in momentos_tramos.items():
        print(f"\n🧩 Tramo {tramo_id}")
        if momento_info.get("momento_tramo") is not None:
            pos_momento = momento_info.get("x_momento_tramo")
            if pos_momento is not None:
                print(f"  Momento del tramo: {momento_info['momento_tramo']:.3f} kNm en x = {pos_momento:.3f} m")
            else:
                print(f"  Momento del tramo: {momento_info['momento_tramo']:.3f} kNm (sin posición específica)")
        else:
            print("  Momento del tramo: No disponible (falta info)")

        print(f"  Momentos nulos (inflección): {[round(x, 3) for x in momento_info.get('posiciones_cero', [])]}")


    return momentos_nodos, reacciones, momentos_tramos

def metodo_directo(viga):
    momentos_nodos = {}
    reacciones_calc = {}
    momentos_tramos = {}

    tramo = viga["tramos"][0]
    tramo_id = tramo["id"]
    L = tramo["longitud"]

    cargas = viga["cargas_por_tramo"].get(tramo_id, {})
    q = sum(c["intensidad"] for c in cargas.get("cargas_distribuidas", []))
    cargas_puntuales = cargas.get("cargas_puntuales", [])

    a_puntuales = [c["posicion"] for c in cargas_puntuales]
    P_puntuales = [c["valor"] for c in cargas_puntuales]

    coef_empotrado = 0.03

    abs_mqizq = coef_empotrado * q * L**2
    abs_mqder = coef_empotrado * q * L**2

    abs_mpizq = 0
    abs_mpder = 0

    for P, a in zip(P_puntuales, a_puntuales):
        b = L - a
        abs_mpizq += (P * a * b**2) / (L**2)
        abs_mpder += (P * a**2 * b) / (L**2)

    mizq = - (abs_mqizq + abs_mpizq)
    mder = + (abs_mqder + abs_mpder)

    momentos_nodos[tramo["apoyo_izq"]] = mizq
    momentos_nodos[tramo["apoyo_der"]] = mder

    sum_P = sum(P_puntuales)
    sum_Pa = sum(P * a for P, a in zip(P_puntuales, a_puntuales))

    Rb = (mizq + mder + q * L * (L / 2) + sum_Pa) / L
    Ra = q * L + sum_P - Rb

    reacciones_calc[tramo["apoyo_izq"]] = Ra
    reacciones_calc[tramo["apoyo_der"]] = Rb

    pasos = 20
    dx = L / pasos
    x_base = [round(i * dx, 5) for i in range(pasos + 1)]

    epsilon = 1e-6
    puntos_extra = []
    for c in cargas_puntuales:
        xp = c["posicion"]
        if 0 < xp - epsilon < L:
            puntos_extra.append(round(xp - epsilon, 6))
        if 0 <= xp <= L:
            puntos_extra.append(round(xp, 6))

    x_vals_original = sorted(set(x_base + puntos_extra))

    x_graf = []
    momentos_vals = []
    corte_vals = []

    for x in x_vals_original:
        Mx = mizq + Ra * x - (q * x**2) / 2
        Vx = Ra - q * x

        for carga in cargas_puntuales:
            P = carga["valor"]
            xp = carga["posicion"]

            if abs(x - xp) < 1e-7:
                x_graf.append(x)
                momentos_vals.append(Mx)
                corte_vals.append(Vx)

                Vx -= P
                x_graf.append(x)
                momentos_vals.append(Mx)
                corte_vals.append(Vx)
                break

            elif x > xp:
                Vx -= P
                Mx -= P * (x - xp)
        else:
            x_graf.append(x)
            momentos_vals.append(Mx)
            corte_vals.append(Vx)

    posiciones_cero = []
    for i in range(1, len(momentos_vals)):
        if momentos_vals[i - 1] * momentos_vals[i] < 0:
            x0 = x_graf[i - 1]
            x1 = x_graf[i]
            m0 = momentos_vals[i - 1]
            m1 = momentos_vals[i]
            x_inflex = x0 - m0 * (x1 - x0) / (m1 - m0)
            posiciones_cero.append(round(x_inflex, 5))

    momento_max = max(momentos_vals, key=abs)
    x_max = x_graf[momentos_vals.index(momento_max)]

    momentos_tramos[tramo_id] = {
        "momento_tramo": momento_max,
        "x_momento_tramo": x_max,
        "posiciones_cero": posiciones_cero,
        "datos_graficos": {
            "x": x_graf,
            "momentos": momentos_vals,
            "corte_x": x_graf.copy(),  # igual a 'x' pero separado con nombre correcto
            "corte": corte_vals,
            "cargas_puntuales": [
                {"x": c["posicion"], "P": c["valor"]}
                for c in cargas_puntuales
            ]
        }
    }

    return momentos_nodos, reacciones_calc, momentos_tramos

def calcular_areas_armadura(b, h_util, fc, fy=420):
    """
    b, h: dimensiones de la sección en metros
    fc: resistencia del concreto en MPa
    fy: tensión de fluencia del acero en MPa (default 420)
    
    Retorna:
    As_min: área mínima de acero en cm2
    As_bal: área de acero para cuantía balanceada en cm2
    As_max: área máxima de acero permitida en cm2
    """

    # 🧠 Convertimos altura útil a altura total estimada
    # Asumimos recubrimiento + ½ diámetro de barra ≈ 3 cm
    h_total_cm = h_util * 100 + 3
    bcm = b * 100
      
    # Área de concreto en cm2
    Ac = bcm * h_total_cm
    
    # Área mínima (ejemplo según fórmula típica)
    As_min = (fc ** 0.5) / (4 * fy) * Ac
    
    # Cuantía balanceada ρ_bal (usamos fórmula express del express que armamos antes)
    rho_bal = 0.00101 * fc  # suponiendo fy=420, beta1 y factor constante
    
    # Área de acero balanceada
    As_bal = rho_bal * Ac
    
    # Cuantía máxima (75% de la balanceada, según CIRSOC)
    rho_max = 0.75 * rho_bal
    As_max = rho_max * Ac
    
    return As_min, As_bal, As_max

def validar_cuantia(b, h_util, fc, As_mm2, fy=420):
    As_min, _, As_max = calcular_areas_armadura(b, h_util, fc, fy)

    As_min_mm2 = As_min * 100
    As_max_mm2 = As_max * 100

    if As_mm2 < As_min_mm2:
        return As_min_mm2, f"⚙️ Área ajustada al mínimo {As_min_mm2:.1f} mm² (viga subarmada)"
    elif As_mm2 > As_max_mm2:
        return As_max_mm2, f"⚠️ Área corregida a máxima permitida {As_max_mm2:.1f} mm² para evitar falla frágil"
    else:
        return As_mm2, f"✅ Área de acero {As_mm2:.1f} mm² dentro de rango seguro ({As_min_mm2:.1f} - {As_max_mm2:.1f} mm²)."

def obtener_valores_nilson(fc, fy, Mn, b, h_util, materiales):

    kd = h_util / ((Mn / b) ** 0.5)

    print(f"📏 DEBUG → Mu = {Mn:.5f} MN·m, b = {b:.3f} m, d = {h_util:.3f} m, kd = {kd:.4f}")

    # Tabla por f'c
    clave_tabla = f"fc_{fc}"
    tabla = materiales["coeficientes_flexion"][clave_tabla]

    # Claves reales del JSON
    claves = [(float(k), k) for k in tabla.keys()]
    claves.sort(key=lambda x: x[0])

    # Buscar límites de interpolación
    kd_bajo_val, kd_bajo_key = max(
        (c for c in claves if c[0] <= kd),
        default=claves[0]
    )

    kd_alto_val, kd_alto_key = min(
        (c for c in claves if c[0] >= kd),
        default=claves[-1]
    )

    # Si coincide
    if kd_bajo_key == kd_alto_key:
        datos = tabla[kd_bajo_key]
    else:
        datos_bajo = tabla[kd_bajo_key]
        datos_alto = tabla[kd_alto_key]

        def interp(campo):
            return (
                datos_bajo[campo]
                + (kd - kd_bajo_val)
                * (datos_alto[campo] - datos_bajo[campo])
                / (kd_alto_val - kd_bajo_val)
            )

        datos = {
            "Ke": interp("Ke"),
            "Kc": interp("Kc"),
            "Kz": interp("Kz")
        }

    print(f"📊 Nilson interpolado → {datos}")
    return datos

def calcular_As_y_Mn_corregido(fc, fy, M_kNm, b, h_util, materiales):
    """
    Calcula área de acero As corregido y momento resistente Mn en kN·m.
    Retorna As final, Mn corregido, mensaje descriptivo y As teórico.
    """

    phi = 0.90
    Mn_MNm = abs(M_kNm) / phi / 1000  # M solicitado → MN·m

    # Obtención de coeficientes Nilson
    datos_nilson = obtener_valores_nilson(fc, fy, Mn_MNm, b, h_util, materiales)
    Ke = datos_nilson['Ke']
    Kz = datos_nilson['Kz']

    # Cálculo de As teórico
    As_cm2 = Ke * (Mn_MNm / h_util)
    As_mm2 = As_cm2 * 100
    As_teorico = As_mm2

    print(f"\n📊 DEBUG → M_kNm = {M_kNm:.2f} kN·m | Mn = {Mn_MNm:.4f} MN·m")
    print(f"📏 Geometría: b = {b:.3f} m | d = {h_util:.3f} m")
    print(f"🧮 As teórico = {As_teorico:.2f} mm²")
    print(f"🔗 Coeficientes Nilson → Ke = {Ke:.3f} | Kz = {Kz:.3f}")

    # Validación reglamentaria
    As_val, mensaje = validar_cuantia(b, h_util, fc, As_teorico, fy)
    print(f"{mensaje}")

    # Comparación de ajuste
    if As_val != As_teorico:
        ajuste = As_teorico - As_val
        print(f"🔧 Ajuste aplicado: {ajuste:.2f} mm²")

    # Cálculo de Mn resistente en kN·m
    z_mm = Kz * h_util * 1000
    Mn_corregido_kNm = As_val * fy * z_mm / 1e6
    print(f"✅ Mn disponible: {Mn_corregido_kNm:.2f} kN·m")

    return As_val, Mn_corregido_kNm, mensaje, As_teorico

def seleccionar_barras(As_mm2, b_total_mm, materiales, zona="inferior"):
    """
    Selecciona combinación de barras para el área necesaria y ancho disponible,
    permitiendo acomodar barras en hasta 2 filas si no entran en una sola,
    excepto para As_restante entre 500 y 1000 que solo usa 1 fila.
    Siempre agrega 2 barras de Ø8 arriba y 2 barras de Ø10 abajo como dato fijo.
    """

    mejor_combo = None
    recubrimiento_mm = 22
    separacion_minima_mm = 22

    ancho_util_mm = b_total_mm - 2 * recubrimiento_mm
    print(f"🧮 Ancho útil para barras: {ancho_util_mm} mm (descontando recubrimientos)")

    # Área fija de barras auxiliares
    area_aux_superior = 2 * materiales["areafy"]["Ø8"]["area_mm2"]
    area_aux_inferior = 2 * materiales["areafy"]["Ø10"]["area_mm2"]

    zona = zona.lower()

    # Restar solo el área auxiliar correspondiente según zona
    if "superior" in zona:
        As_restante = As_mm2 - area_aux_superior
        print("🧩 Zona 'superior' detectada → descontando Ø8")
    elif "inferior" in zona:
        As_restante = As_mm2 - area_aux_inferior
        print("🧩 Zona 'inferior' detectada → descontando Ø10")
    else:
        As_restante = As_mm2
        print("⚠️ Zona no reconocida → no se descuenta auxiliar")

    if As_restante < 0:
        As_restante = 0

    if As_restante == 0:
        print(f"✅ Solo barras auxiliares: 2Ø8 arriba ({area_aux_superior} mm²) + 2Ø10 abajo ({area_aux_inferior} mm²)")
        return {
            'diametro_mm': 8,  # valor dummy
            'cantidad': 0,
            'area_total_mm2': area_aux_superior + area_aux_inferior,
            'ancho_ocupado_mm': 0,
            'filas': 0,
            'area_aux_superior': area_aux_superior,
            'area_aux_inferior': area_aux_inferior
        }

    # Selección dinámica
    if As_restante <= 500:
        diametros_posibles = [10, 12]
    elif As_restante <= 1000:
        diametros_posibles = [12, 16]
    elif As_restante <= 1500:
        diametros_posibles = [16, 20]
    else:
        diametros_posibles = [20, 25]

    diametros_posibles = sorted(diametros_posibles, reverse=True)

    for diam in diametros_posibles:
        key_diam = f"Ø{diam}"
        if key_diam not in materiales["areafy"]:
            continue

        area_barra = materiales["areafy"][key_diam]["area_mm2"]
        cantidad_total = math.ceil(As_restante / area_barra)

        barras_por_fila = (ancho_util_mm + separacion_minima_mm) // (diam + separacion_minima_mm)
        if barras_por_fila == 0:
            continue

        if 500 < As_restante <= 1000:
            if cantidad_total > barras_por_fila:
                continue
            filas = 1
            ancho_ocupado = cantidad_total * diam + (cantidad_total - 1) * separacion_minima_mm
        else:
            if cantidad_total <= barras_por_fila:
                filas = 1
                ancho_ocupado = cantidad_total * diam + (cantidad_total - 1) * separacion_minima_mm
            else:
                filas = 2
                barras_por_fila_total = barras_por_fila * filas
                if cantidad_total > barras_por_fila_total:
                    continue

                barras_ultima_fila = cantidad_total % barras_por_fila
                if barras_ultima_fila == 0:
                    barras_ultima_fila = barras_por_fila
                ancho_ocupado = max(
                    barras_por_fila * diam + (barras_por_fila - 1) * separacion_minima_mm,
                    barras_ultima_fila * diam + (barras_ultima_fila - 1) * separacion_minima_mm
                )

        zona = str(zona).lower().strip()

        # Sumar el área auxiliar correspondiente según zona
        if "superior" in zona:
            area_total = cantidad_total * area_barra + area_aux_superior
        elif "inferior" in zona:
            area_total = cantidad_total * area_barra + area_aux_inferior
        else:
            area_total = cantidad_total * area_barra

        if mejor_combo is None or area_total < mejor_combo['area_total_mm2']:
            mejor_combo = {
                'diametro_mm': diam,
                'cantidad': cantidad_total,
                'area_total_mm2': area_total,
                'ancho_ocupado_mm': ancho_ocupado,
                'filas': filas,
                'area_aux_superior': area_aux_superior,
                'area_aux_inferior': area_aux_inferior
            }
            print(
                f"✅ Propuesta: Ø{diam} x {cantidad_total} en {filas} fila(s) + barras auxiliares → "
                f"As total = {area_total:.2f} mm² | Ancho ocupado: {ancho_ocupado} mm "
                f"(de {ancho_util_mm} mm útiles)"
            )

    if mejor_combo is None:
        raise ValueError("🚫 No entra armadura con recubrimientos y separación. Revisa ancho o área.")

    return mejor_combo

def calcular_armadura_viga(momentos_tramos, b, h_util, fc, fy, materiales, tramos):
    """
    Calcula la armadura necesaria por tramo y zona, seleccionando el mejor combo
    y asegurando que esté correctamente formateado para el esquema y despiece.
    """
    armaduras = {}

    for tramo_id, tramo in tramos.items():
        tipo_tramo = tramo.get("tipo", "tramo")
        momentos = momentos_tramos.get(tramo_id, {}).get("momentos", [])

        if tipo_tramo == "voladizo":
            pos_vol = "izq" if tramo.get("apoyo_izq") is None else "der"
            zona_actual = f"superior_{pos_vol}"
            momento_neg = abs(min(momentos)) if momentos else 0

            As_mm2, Mn_corr_kNm, mensaje, As_teorico = calcular_As_y_Mn_corregido(fc, fy, momento_neg, b, h_util, materiales)
            print(f"   ▶️ Voladizo lado {pos_vol}: {mensaje}")
            print(f"     ⤷ As adoptado = {As_mm2:.2f} mm² | Mn resistente = {Mn_corr_kNm:.2f} kN·m")
            print(f"     ⤷ Mu solicitado = {momento_neg:.2f} kN·m → margen = {Mn_corr_kNm - momento_neg:.2f} kN·m")

            if As_mm2 <= 0:
                print(f"   🟦 No se requiere armadura superior en voladizo {pos_vol}.")
                mejor_combo = None
            else:
                mejor_combo = seleccionar_barras(As_mm2, b * 1000, materiales, zona=zona_actual)
                if mejor_combo:
                    mejor_combo["diametro"] = mejor_combo["diametro_mm"]
                    mejor_combo["tipo"] = "principal"
                    mejor_combo["zona"] = zona_actual
                Mn = Mn_corr_kNm / 1000

            armaduras[tramo_id] = {
                "barras_inferior": [],
                "barras_superior_izq": [mejor_combo] if pos_vol == "izq" and mejor_combo else [],
                "barras_superior_der": [mejor_combo] if pos_vol == "der" and mejor_combo else [],
                "As_necesaria": As_mm2,
                "Mn_voladizo_kNm": Mn_corr_kNm,
                "h_util_m": h_util,
                "fy_MPa": fy
            }

        else:
            negativo_puro = all(m < 0 for m in momentos)

            if negativo_puro:
                Mu = abs(min(momentos))  # momento más exigente
                As_sup_mm2, _, mensaje, As_teorico_sup = calcular_As_y_Mn_corregido(fc, fy, Mu, b, h_util, materiales)
                print(f"🔍 Tramo {tramo_id} | M- continuo: As teórico: {As_teorico_sup:.2f} mm² → adoptado: {As_sup_mm2:.2f} mm² | {mensaje}")

                combo_sup = seleccionar_barras(As_sup_mm2, b * 1000, materiales, zona="superior_extendido") if As_sup_mm2 > 0 else None
                if combo_sup:
                    combo_sup["diametro"] = combo_sup["diametro_mm"]
                    combo_sup["tipo"] = "principal"
                    combo_sup["zona"] = "superior_extendido"

                Mn_sup = As_sup_mm2 * fy / 1000 * h_util if As_sup_mm2 else None

                armaduras[tramo_id] = {
                    "barras_inferior": [],
                    "barras_superior_izq": [combo_sup] if combo_sup else [],
                    "barras_superior_der": [combo_sup] if combo_sup else [],
                    "zona_extendida": True,
                    "As_necesaria_continua": As_teorico_sup,
                    "Mn_negativo_extendido_kNm": Mn_sup if Mn_sup else None,
                    "h_util_m": h_util,
                    "fy_MPa": fy
                }
                continue

            # tramo con M+ y M- laterales
            M_pos = max(momentos) if momentos else 0
            M_neg_izq = abs(min(momentos[0], 0)) if momentos else 0
            M_neg_der = abs(min(momentos[-1], 0)) if momentos else 0

            As_pos_mm2, _, mensaje_pos, As_teorico_pos = calcular_As_y_Mn_corregido(fc, fy, M_pos, b, h_util, materiales)
            As_neg_izq_mm2, _, mensaje_neg_izq, As_teorico_neg_izq = calcular_As_y_Mn_corregido(fc, fy, M_neg_izq, b, h_util, materiales)
            As_neg_der_mm2, _, mensaje_neg_der, As_teorico_neg_der = calcular_As_y_Mn_corregido(fc, fy, M_neg_der, b, h_util, materiales)

            print(f"   ▶️ Tramo {tramo_id} | M+  → As teórico: {As_teorico_pos:.2f} mm² → As adoptado: {As_pos_mm2:.2f} mm² | {mensaje_pos}")
            print(f"   ▶️ Tramo {tramo_id} | M- izq → As teórico: {As_teorico_neg_izq:.2f} mm² → As adoptado: {As_neg_izq_mm2:.2f} mm² | {mensaje_neg_izq}")
            print(f"   ▶️ Tramo {tramo_id} | M- der → As teórico: {As_teorico_neg_der:.2f} mm² → As adoptado: {As_neg_der_mm2:.2f} mm² | {mensaje_neg_der}")

            mejor_combo_pos = seleccionar_barras(As_pos_mm2, b * 1000, materiales, zona="inferior") if As_pos_mm2 > 0 else None
            mejor_combo_neg_izq = seleccionar_barras(As_neg_izq_mm2, b * 1000, materiales, zona="superior_izq") if As_neg_izq_mm2 > 0 else None
            mejor_combo_neg_der = seleccionar_barras(As_neg_der_mm2, b * 1000, materiales, zona="superior_der") if As_neg_der_mm2 > 0 else None

            Mn_pos = As_pos_mm2 * fy / 1000 * h_util if As_pos_mm2 else None
            Mn_neg_izq = As_neg_izq_mm2 * fy / 1000 * h_util if As_neg_izq_mm2 else None
            Mn_neg_der = As_neg_der_mm2 * fy / 1000 * h_util if As_neg_der_mm2 else None

            for combo, zona in [
                (mejor_combo_pos, "inferior"),
                (mejor_combo_neg_izq, "superior_izq"),
                (mejor_combo_neg_der, "superior_der")
            ]:
                if combo:
                    combo["diametro"] = combo["diametro_mm"]
                    combo["tipo"] = "principal"
                    combo["zona"] = zona

            armaduras[tramo_id] = {
                "barras_inferior": [mejor_combo_pos] if mejor_combo_pos else [],
                "barras_superior_izq": [mejor_combo_neg_izq] if mejor_combo_neg_izq else [],
                "barras_superior_der": [mejor_combo_neg_der] if mejor_combo_neg_der else [],
                "As_necesaria_pos_mm2": As_pos_mm2,
                "As_necesaria_neg_izq_mm2": As_neg_izq_mm2,
                "As_necesaria_neg_der_mm2": As_neg_der_mm2,
                "Mn_pos_kNm": Mn_pos if Mn_pos else None,
                "Mn_neg_izq_kNm": Mn_neg_izq if Mn_neg_izq else None,
                "Mn_neg_der_kNm": Mn_neg_der if Mn_neg_der else None,
                "h_util_m": h_util,
                "fy_MPa": fy
            }

    return armaduras

def aplicar_anclaje(barra, lado, diametro_mm, h_util_m):
    ld_mm = max(12 * diametro_mm, h_util_m * 1000)
    ld_m = ld_mm / 1000
    if lado == "izq":
        barra["hasta"] += ld_m
    elif lado == "der":
        barra["desde"] -= ld_m
    barra["anclaje_aplicado"] = round(ld_m, 3)

def desglosar_barras_inferiores(barras_inf, puntos_cero, largo_total, tramo_inicio):
    """
    Separa las barras inferiores en:
    - centrales: entre puntos de momento cero
    - completas: de largo total del tramo (constructivas o de continuidad)

    Retorna:
    - dict con claves 'central' y 'completa' y sus respectivas listas de barras
    """

    barras_centrales = []
    barras_completas = []

    x_izq, x_der = puntos_cero if puntos_cero and len(puntos_cero) == 2 else (None, None)

    for i, barra in enumerate(barras_inf, 1):
        cantidad = barra.get("cantidad", 0)

        print(f"\n🔍 [Barra {i}] cantidad = {cantidad}")

        if cantidad >= 3 and x_izq is not None and x_der is not None:
            cant_central = int(cantidad * 0.6)
            cant_completa = cantidad - cant_central

            print(f"➡️ Se desglosa: {cant_central} central / {cant_completa} completa")

            barra_central = barra.copy()
            barra_central["desde"] = tramo_inicio + x_izq
            barra_central["hasta"] = tramo_inicio + x_der
            barra_central["cantidad"] = cant_central
            barra_central["zona"] = "inferior"
            barra_central["origen"] = "desglosada"
            barra_central["color"] = "azul"
            barras_centrales.append(barra_central)

            barra_completa = barra.copy()
            barra_completa["desde"] = tramo_inicio
            barra_completa["hasta"] = tramo_inicio + largo_total
            barra_completa["cantidad"] = cant_completa
            barra_completa["zona"] = "inferior"
            barra_completa["origen"] = "desglosada"
            barra_completa["color"] = "rojo"
            barras_completas.append(barra_completa)
        else:
            print("⚠️ No se desglosa, se marca como auxiliar")

            auxiliar = barra.copy()
            auxiliar["zona"] = "barras_inferior_auxiliar"
            auxiliar["origen"] = "original"
            auxiliar["color"] = "gris"
            barras_centrales.append(auxiliar)

    print(f"\n✅ Resultado final:")
    print(f"🔹 Barras centrales: {len(barras_centrales)}")
    print(f"🔸 Barras completas: {len(barras_completas)}")

    return {
        "central": [b for b in barras_centrales if isinstance(b, dict)],
        "completa": [b for b in barras_completas if isinstance(b, dict)]
    }

def postprocesar_armaduras_tramo(esquema_tramo, h, rec_inf):
    """
    Aplica post-procesamiento a las armaduras:
    - Coloca anclajes en superiores
    - Separa barras inferiores en 'central' y 'completa' usando puntos de inflexión
    """
    h_util_m = h - rec_inf
    armaduras = esquema_tramo.get("armaduras", {})

    # 🧩 Aplicar anclajes superiores
    for zona in ["barras_superior_izq", "barras_superior_der"]:
        lado = "izq" if "izq" in zona else "der"
        for barra in armaduras.get(zona, []):
            aplicar_anclaje(barra, lado, barra.get("diametro_mm", 10), h_util_m)

    # 🧱 Procesar barras inferiores según puntos de inflexión
    barras_inf = armaduras.get("barras_inferior", [])

    puntos_cero = esquema_tramo.get("puntos_momento_cero", [None, None])
    tramo_inicio = esquema_tramo.get("inicio", 0)
    largo_total = esquema_tramo.get("fin", 0) - tramo_inicio

    barras_desglosadas = desglosar_barras_inferiores(
        barras_inf,
        puntos_cero,
        largo_total,
        tramo_inicio  # 🧩 ¡Ahora sí se pasa!
    )

    # ✅ Reemplazar zonas en el esquema
    armaduras["barras_inferior_central"] = barras_desglosadas["central"]
    armaduras["barras_inferior_completa"] = barras_desglosadas["completa"]

def calcular_posiciones_tramos(tramos_info_ordenado):
    posiciones = {}
    pos_actual = 0.0

    for tramo_id in tramos_info_ordenado:
        tramo = tramos_info_ordenado[tramo_id]
        longitud = tramo.get("longitud", 0)
        posiciones[tramo_id] = {
            "inicio": round(pos_actual, 3),
            "fin": round(pos_actual + longitud, 3),
            "longitud": longitud
        }
        pos_actual += longitud

    return posiciones

def generar_esquema_por_tramo(
    tramo_id, tramo_def, puntos, apoyos_tramo,
    tipo_estribo, separacion_mm, posiciones_estribos_list, longitud_estribo,
    b, h, rec_sup, rec_inf, rec_lat
):
    pos_inicio, pos_fin = puntos[0], puntos[-1]
    es_voladizo = tramo_def.get("tipo") == "voladizo"
    armadura = tramo_def.get("armadura_calculada", {})

    def completar_barra(barra, desde, hasta, zona, tramo_id):
        barra.update({
            "desde": barra.get("desde", desde),
            "hasta": barra.get("hasta", hasta),
            "diametro_mm": barra.get("diametro_mm", barra.get("diametro")),
            "zona": zona,
            "tramo": tramo_id
        })

    def obtener_armaduras():
        aux = {
            "barras_inferior_auxiliar": [{
                "cantidad": 2, "diametro": 10, "tipo": "auxiliar",
                "desde": pos_inicio, "hasta": pos_fin, "diametro_mm": 10
            }],
            "armadura_percha": [{
                "cantidad": 2, "diametro": 8, "tipo": "percha",
                "desde": pos_inicio, "hasta": pos_fin, "diametro_mm": 8
            }]
        }

        if es_voladizo:
            sup = armadura.get("barras_superior", []) + \
                  armadura.get("barras_superior_izq", []) + \
                  armadura.get("barras_superior_der", [])
            for b in sup:
                completar_barra(b, pos_inicio, pos_fin, "superior", tramo_id)
            return {
                "barras_superior": sup,
                "barras_inferior": armadura.get("barras_inferior", []),
                **aux
            }

        if tramo_def.get("zona_extendida"):
            sup_ext = armadura.get("barras_superior_izq", []) + armadura.get("barras_superior_der", [])
            barras_sup = []
            for b in sup_ext:
                nueva = b.copy()
                completar_barra(nueva, pos_inicio, pos_fin, "superior_extendida", tramo_id)
                barras_sup.append(nueva)
            return {
                "barras_superior": barras_sup,
                "barras_inferior": armadura.get("barras_inferior", []),
                **aux
            }

        # Tramo común con segmentos
        barras = {"sup_izq": [], "sup_der": [], "inf": []}
        zona_mapeo = {
            "superior_izq": "sup_izq",
            "superior_der": "sup_der",
            "inferior": "inf"
        }

        for i in range(len(puntos) - 1):
            d, h = puntos[i], puntos[i + 1]
            if len(puntos) == 2:
                origen, zona = "barras_inferior", "inferior"
            elif i == 0:
                origen, zona = "barras_superior_izq", "superior_izq"
            elif i == len(puntos) - 2:
                origen, zona = "barras_superior_der", "superior_der"
            else:
                origen, zona = "barras_inferior", "inferior"

            clave_destino = zona_mapeo.get(zona)
            if clave_destino is None:
                raise ValueError(f"Zona desconocida: {zona}")

            for b in armadura.get(origen, []):
                nueva = b.copy()
                completar_barra(nueva, d, h, zona, tramo_id)
                barras[clave_destino].append(nueva)

        return {
            "barras_superior_izq": barras["sup_izq"],
            "barras_superior_der": barras["sup_der"],
            "barras_inferior": barras["inf"],
            **aux
        }

    esquema = {
        "tramo": tramo_id,
        "inicio": pos_inicio,
        "fin": pos_fin,
        "longitud": round(pos_fin - pos_inicio, 3),
        "es_voladizo": es_voladizo,
        "puntos_doblado": puntos if len(puntos) >= 2 else [pos_inicio, pos_fin],
        "apoyos": apoyos_tramo,
        "armaduras": obtener_armaduras(),
        "estribos": {
            "tipo": tipo_estribo,
            "separacion_mm": separacion_mm,
            "posiciones": [round(p, 3) for p in posiciones_estribos_list],
            "cantidad_total": len(posiciones_estribos_list),
            "longitud_m": longitud_estribo
        },
        "seccion_viga": {
            "b": b,
            "h": h,
            "recubrimiento_sup": rec_sup,
            "recubrimiento_inf": rec_inf,
            "recubrimiento_lat": rec_lat
        }
    }
    esquema["puntos"] = esquema["puntos_doblado"]  # 🔧 Alias para el dibujo

    return esquema

def generar_esquema_doblado(viga_info):
    esquema = {}

    tramos_info = viga_info.get("tramos", {})
    apoyos = viga_info.get("apoyos", {})
    dimensiones = viga_info.get("dimensiones", {})
    momentos_tramos = viga_info.get("momentos_tramo", {})
    posiciones_globales = calcular_posiciones_tramos(tramos_info)

    b = dimensiones.get("b", 0.20)
    h = dimensiones.get("h", 0.30)

    recubrimiento_sup = 0.02
    recubrimiento_inf = 0.03
    recubrimiento_lat = 0.02

    for tramo_id, tramo_def in tramos_info.items():
        pos_inicio = posiciones_globales[tramo_id]["inicio"]
        pos_fin = posiciones_globales[tramo_id]["fin"]
        longitud = posiciones_globales[tramo_id]["longitud"]

        # 💥 Momento y flexión
        momento_info = momentos_tramos.get(tramo_id, {})
        posiciones_cero = momento_info.get("posiciones_cero", [])

        if not posiciones_cero or len(posiciones_cero) < 2:
            puntos = [round(pos_inicio, 3), round(pos_fin, 3)]
            tramo_def["zona_extendida"] = True
        else:
            puntos_relativos = all(0 <= p <= longitud for p in posiciones_cero)

            if puntos_relativos:
                puntos = [round(pos_inicio + p, 3) for p in posiciones_cero]
            else:
                puntos = [round(p, 3) for p in posiciones_cero]

            # ✅ Agregamos extremos sin repetir
            if round(pos_inicio, 3) not in puntos:
                puntos.insert(0, round(pos_inicio, 3))
            if round(pos_fin, 3) not in puntos:
                puntos.append(round(pos_fin, 3))

            puntos.sort()

        # 🧵 Armadura de corte con extremos libres
        tipo_estribo = tramo_def.get("armadura_corte_calculada", {}).get("armadura_corte", {}).get("tipo_estribo", "2Ø6")
        separacion_mm = tramo_def.get("armadura_corte_calculada", {}).get("armadura_corte", {}).get("separacion_mm", 100)

        # 📏 Limitar separación en voladizos
        if tramo_def.get("tipo", "").lower() == "voladizo" and separacion_mm > 200:
            separacion_mm = 200

        posiciones_estribos_list = []
        margen_extremo = 0.10  # ✅ 10 cm fijos en cada extremo

        sep_m = separacion_mm / 1000
        longitud_util = max(0.0, longitud - 2 * margen_extremo)

        # 🔍 Calculamos la cantidad base que entra y el sobrante
        cantidad_base = int(longitud_util / sep_m)
        sobrante = longitud_util - (cantidad_base * sep_m)

        # ✅ Si el sobrante es más del 75% del paso, agregamos uno más
        usar_extra = sobrante > sep_m * 0.75
        cantidad = cantidad_base + 1 if usar_extra else cantidad_base

        # ⚖️ Recalculamos el nuevo sobrante y lo usamos para centrar
        longitud_estribada = cantidad * sep_m
        offset = (longitud_util - longitud_estribada) / 2

        # 📌 Generamos posiciones centradas dentro de zona útil
        posiciones_estribos_list = [
            round(pos_inicio + margen_extremo + offset + i * sep_m, 3)
            for i in range(cantidad)
        ]

        # 🔩 Verificamos si todavía puede entrar uno más al final (sin arruinar la estética)
        if posiciones_estribos_list:
            ultima_pos = posiciones_estribos_list[-1]
            distancia_al_final = pos_fin - ultima_pos
            if distancia_al_final >= sep_m * 0.75 and ultima_pos + sep_m <= pos_fin - margen_extremo + 1e-6:
                posiciones_estribos_list.append(round(ultima_pos + sep_m, 3))

        # 🧲 Apoyos en extremos del tramo
        nombre_apoyo_por_posicion = {}
        for nombre_apoyo, datos_apoyo in apoyos.items():
            if tramo_id == datos_apoyo.get("izq"):
                nombre_apoyo_por_posicion[pos_inicio] = nombre_apoyo
            elif tramo_id == datos_apoyo.get("der"):
                nombre_apoyo_por_posicion[pos_fin] = nombre_apoyo

        # 🧱 Generar tramo completo
        esquema[tramo_id] = generar_esquema_por_tramo(
            tramo_id, tramo_def, puntos, nombre_apoyo_por_posicion,
            tipo_estribo, separacion_mm, posiciones_estribos_list, longitud,
            b, h, recubrimiento_sup, recubrimiento_inf, recubrimiento_lat
        )

        postprocesar_armaduras_tramo(esquema[tramo_id], h, recubrimiento_inf)
        armas = esquema[tramo_id]["armaduras"]

        # 🔍 Capturar barras inferiores originales antes de modificarlas
        barras_inf_original = armas.get("barras_inferior", [])

        # 💡 Verificar si se debe desglosar por momento central
        es_central = tramo_def.get("inferior_es_central", False)
        puntos_cero_tramo = momento_info.get("posiciones_cero", [])

        if es_central:
            tramo_inicio = pos_inicio
            desglosadas = desglosar_barras_inferiores(
                barras_inf_original,
                puntos_cero_tramo,
                longitud,
                tramo_inicio
            )

            # 🎯 Asignar las nuevas zonas desglosadas al esquema
            armas["barras_inferior_central"] = desglosadas.get("central", [])
            armas["barras_inferior_completa"] = desglosadas.get("completa", [])

            # 🧹 Eliminar la barra madre si derivamos otras
            if armas["barras_inferior_central"] or armas["barras_inferior_completa"]:
                armas["barras_inferior"] = []

        # 📐 Asegurarse que armadura_principal existe
        if "armadura_principal" not in esquema[tramo_id]:
            esquema[tramo_id]["armadura_principal"] = {}

        # 🧱 Consolidar las derivadas en armadura_principal
        esquema[tramo_id]["armadura_principal"]["barras_inferior_central"] = armas.get("barras_inferior_central", [])
        esquema[tramo_id]["armadura_principal"]["barras_inferior_completa"] = armas.get("barras_inferior_completa", [])
        
        # 🎯 Corregir zona para barras inferiores derivadas
        armadura_principal = esquema[tramo_id]["armadura_principal"]
        for clave in ["barras_inferior_central", "barras_inferior_completa"]:
            if clave in armadura_principal:
                for barra in armadura_principal[clave]:
                    barra["zona"] = "inferior"  # Asignamos zona correcta

        # 📎 Otros datos de tramo
        esquema[tramo_id]["apoyo_izq"] = tramo_def["apoyo_izq"]
        esquema[tramo_id]["apoyo_der"] = tramo_def["apoyo_der"]
        esquema[tramo_id]["tipo"] = tramo_def.get("tipo", "")

         # 🧾 Diagnóstico antes del return
        print(f"\n🔍 Tramo: {tramo_id}")
        print(f"  → Puntos: {esquema[tramo_id].get('puntos')}")
        print(f"  → Apoyo izq: {esquema[tramo_id].get('apoyo_izq')}")
        print(f"  → Apoyo der: {esquema[tramo_id].get('apoyo_der')}")
        print(f"  → Armaduras keys: {list(esquema[tramo_id].get('armaduras', {}).keys())}")
        print(f"  → Zona extendida: {tramo_def.get('zona_extendida')}")

       
    return esquema

def print_esquema_debug(esquema):
    for tramo_id, datos in esquema.items():
        print(f"\n🧱 Tramo: {tramo_id}")

        # Inicio / Fin
        ini = datos.get("inicio")
        fin = datos.get("fin")
        if ini is not None and fin is not None:
            print(f"  ↪ Inicio: {ini:.2f} | Fin: {fin:.2f}")
        else:
            print("  ⚠️ Inicio/fin no definidos")

        # Voladizo
        if "es_voladizo" in datos:
            print(f"  📌 Voladizo: {'Sí' if datos['es_voladizo'] else 'No'}")
        else:
            print("  ⚠️ Dato de voladizo no asignado")

        # Puntos de doblado
        if "puntos_doblado" in datos:
            print(f"  📐 Puntos de doblado: {[round(p, 3) for p in datos['puntos_doblado']]}")
        else:
            print("  ⚠️ Sin puntos de doblado")

        # Apoyos (nueva lógica)
        if "apoyos" in datos:
            ap = datos["apoyos"]
            izq = ap.get("izq", {})
            der = ap.get("der", {})
            nombre_izq = izq.get("nombre", "--")
            pos_izq = round(izq.get("posicion", -1), 3) if "posicion" in izq else "--"
            nombre_der = der.get("nombre", "--")
            pos_der = round(der.get("posicion", -1), 3) if "posicion" in der else "--"
            print(f"  🧲 Apoyo izq: {nombre_izq} @ {pos_izq} | Apoyo der: {nombre_der} @ {pos_der}")
        else:
            print("  ⚠️ Sin apoyos detectados")

        # Sección
        sec = datos.get("seccion_viga")
        if sec:
            print(f"  📦 Sección viga: b={sec['b']}m h={sec['h']}m | Rec. sup={sec['recubrimiento_sup']}m "
                  f"inf={sec['recubrimiento_inf']}m lat={sec['recubrimiento_lat']}m")
        else:
            print("  ⚠️ Sección de viga no definida")

def generar_despiece_desde_esquema(esquema):
    despiece = []

    for tramo_id, datos in esquema.items():
        inicio = datos.get("inicio", 0.0)
        fin = datos.get("fin", 0.0)
        longitud_m = round(fin - inicio, 3)
        armaduras = datos.get("armaduras", {})
        es_voladizo = datos.get("es_voladizo", False)

        barras = []

        # 🔹 Auxiliares
        for barra in armaduras.get("barras_inferior_auxiliar", []):
            barras.append({
                "cantidad": barra.get("cantidad", 0),
                "diametro_mm": barra.get("diametro_mm", 0),
                "zona": "auxiliar_inferior",
                "desde": inicio,
                "hasta": fin,
                "tipo": barra.get("tipo", "auxiliar")
            })

        for barra in armaduras.get("armadura_percha", []):
            barras.append({
                "cantidad": barra.get("cantidad", 0),
                "diametro_mm": barra.get("diametro_mm", 0),
                "zona": "percha",
                "desde": inicio,
                "hasta": fin,
                "tipo": barra.get("tipo", "percha")
            })

        # 🔹 Tipo de armado
        tipo_armado = "voladizo" if es_voladizo else (
            "extendido" if "barras_superior" in armaduras else "segmentado"
        )

        # 🔧 Eliminar barra madre inferior si fue desglosada
        if armaduras.get("barras_inferior_central") or armaduras.get("barras_inferior_completa"):
            armaduras["barras_inferior"] = []

        # 🔹 Armado superior o segmentado
        if tipo_armado in ("voladizo", "extendido"):
            barras_sup = (
                armaduras.get("barras_superior", []) +
                armaduras.get("barras_superior_izq", []) +
                armaduras.get("barras_superior_der", [])
            )
            for barra in barras_sup:
                if all(k in barra and barra[k] is not None for k in ("cantidad", "diametro_mm", "desde", "hasta")):
                    barras.append({
                        "cantidad": barra["cantidad"],
                        "diametro_mm": barra["diametro_mm"],
                        "zona": barra.get("zona", "superior"),
                        "desde": barra["desde"],
                        "hasta": barra["hasta"],
                        "tipo": barra.get("tipo", "principal")
                    })
        else:
            for zona_key in [
                "barras_superior_izq",
                "barras_superior_der",
                "barras_inferior",
                "barras_inferior_central",
                "barras_inferior_completa"
            ]:
                for barra in armaduras.get(zona_key, []):
                    if all(k in barra and barra[k] is not None for k in ("cantidad", "diametro_mm", "desde", "hasta")):
                        zona_final = barra.get("zona", zona_key.replace("barras_", ""))
                        barras.append({
                            "cantidad": barra["cantidad"],
                            "diametro_mm": barra["diametro_mm"],
                            "zona": zona_final,
                            "desde": barra["desde"],
                            "hasta": barra["hasta"],
                            "tipo": barra.get("tipo", "principal")
                        })

        # 🔹 Agregar estribos desde armadura_corte_calculada, si existen
        armadura_corte_calculada = datos.get("armadura_corte_calculada", {})
        for zona, estribos in armadura_corte_calculada.items():
            for estribo in estribos:
                if all(k in estribo and estribo[k] is not None for k in ("cantidad", "diametro_mm", "desde", "hasta")):
                    barras.append({
                        "cantidad": estribo["cantidad"],
                        "diametro_mm": estribo["diametro_mm"],
                        "zona": zona,  # podés poner "estribo" si preferís
                        "desde": estribo["desde"],
                        "hasta": estribo["hasta"],
                        "tipo": estribo.get("tipo", "estribo")
                    })

        # 🔹 Resultado
        cantidad_barras = sum(barra.get("cantidad", 0) for barra in barras)

        despiece.append({
            "tramo": tramo_id,
            "tipo_armado": tipo_armado,
            "longitud_m": longitud_m,
            "cantidad_barras": cantidad_barras,
            "barras": barras,
            "armadura_corte_calculada": armadura_corte_calculada
        })

        print(f"📋 Tramo {tramo_id} | {tipo_armado} | L = {longitud_m} m | Barras = {cantidad_barras}")

    return despiece

def coordenadas_apoyos_desde_tramos(tramos_dict):
        x_actual = 0.0
        coords = set()
        for tramo_id in sorted(tramos_dict):
            tramo = tramos_dict[tramo_id]
            longitud = tramo.get("longitud", 0.0)
            if tramo.get("apoyo_izq"):
                coords.add(round(x_actual, 3))
            x_actual += longitud
            if tramo.get("apoyo_der"):
                coords.add(round(x_actual, 3))
        return sorted(coords)

def construir_lista_barras_para_pdf(despiece):
    barras_agrupadas = defaultdict(lambda: {
        'tramo': '',
        'zona': '',
        'tipo': '',
        'desde': 0.0,
        'hasta': 0.0,
        'diametro': 0,
        'cantidad': 0
    })

    for tramo in despiece:
        nombre_tramo = tramo.get("tramo", "")

        # 1. Barras longitudinales
        for barra in tramo.get("barras", []):
            clave = (
                nombre_tramo,
                barra.get("zona", ""),
                barra.get("tipo", ""),
                barra.get("desde", 0.0),
                barra.get("hasta", 0.0),
                barra.get("diametro_mm", 0)
            )
            grupo = barras_agrupadas[clave]
            grupo.update({
                "tramo": nombre_tramo,
                "zona": barra.get("zona", ""),
                "tipo": barra.get("tipo", ""),
                "desde": barra.get("desde", 0.0),
                "hasta": barra.get("hasta", 0.0),
                "diametro": barra.get("diametro_mm", 0)
            })
            grupo["cantidad"] += barra.get("cantidad", 0)

        # 2. Estribos calculados
        estribos = tramo.get("armadura_corte_calculada", {}).get("estribos", [])
        for estribo in estribos:
            clave = (
                nombre_tramo,
                "estribos",
                estribo.get("tipo", "estribo"),
                estribo.get("desde", 0.0),
                estribo.get("hasta", 0.0),
                estribo.get("diametro_mm", 0)
            )
            grupo = barras_agrupadas[clave]
            grupo.update({
                "tramo": nombre_tramo,
                "zona": "estribos",
                "tipo": estribo.get("tipo", "estribo"),
                "desde": estribo.get("desde", 0.0),
                "hasta": estribo.get("hasta", 0.0),
                "diametro": estribo.get("diametro_mm", 0)
            })
            grupo["cantidad"] += estribo.get("cantidad", 0)

            # 🔥 Agregar info especial para estribos de corte
            if "tipo_estribo" in estribo:
                grupo["tipo_estribo"] = estribo["tipo_estribo"]
            if "separacion_mm" in estribo:
                grupo["separacion_mm"] = estribo["separacion_mm"]
            if "modo" in estribo:
                grupo["modo"] = estribo["modo"]

    return list(barras_agrupadas.values())

def mostrar_resultados_ordenados(viga, resultados_calculo, momentos_tramos):
    print("📌 Momentos y reacciones por apoyo:")
    for apoyo_id in sorted(resultados_calculo):
        datos = resultados_calculo[apoyo_id]
        momento = datos.get('momento', 0.0)
        reaccion = datos.get('reacciones', 0.0)

        # Corregir formato si momento es dict
        if isinstance(momento, dict):
            # Elegí el lado que te interese, ejemplo 'izq'
            momento_valor = momento.get('izq', 0.0)
        else:
            momento_valor = momento

        if isinstance(reaccion, dict):
            reaccion_str = ", ".join(f"{lado}: {valor:.3f} kN" for lado, valor in reaccion.items())
        else:
            reaccion_str = f"{reaccion:.3f} kN"

        print(f"  Apoyo {apoyo_id}: Momento = {momento_valor:.3f} kNm, Reacción = {reaccion_str}")

    print("\n📌 Momentos por tramo:")
    for tramo in viga.get("tramos", []):
        tramo_id = tramo.get("id")
        L = tramo.get("longitud", 0.0)
        info_momentos = momentos_tramos.get(tramo_id)

        if info_momentos is None:
            print(f"  Tramo {tramo_id}: No hay datos de momentos internos.")
            continue

        print(f"  Tramo {tramo_id}:")
        print(f"    Longitud = {L:.3f} m")

        # 👇 Nuevo bloque más flexible
        momento = (
            info_momentos.get("momento_max")
            if info_momentos.get("momento_max") is not None
            else info_momentos.get("momento_tramo")
        )
        x_momento = (
            info_momentos.get("x_momento_max")
            if info_momentos.get("x_momento_max") is not None
            else info_momentos.get("x_momento_tramo")
        )

        if momento is not None and x_momento is not None:
            print(f"    Momento del tramo = {momento:.3f} kNm en x = {x_momento:.3f} m")
        elif momento is not None:
            print(f"    Momento del tramo = {momento:.3f} kNm (sin posición específica)")
        else:
            print("    Momento del tramo = No disponible (falta información)")

        posiciones_cero = info_momentos.get('posiciones_cero', [])
        print(f"    Posiciones momentos cero (inflección): {[round(x, 3) for x in posiciones_cero]}")

def graficar_momento_corte(
    datos_graficos,
    titulo=None,
    mostrar=True,
    guardar=False,
    nombre_archivo=None,
    hachurado=True,
    invertir_momento=True,
    posiciones_cero=None,
    mostrar_anotaciones=True
):
    x = datos_graficos["x"]
    momentos = datos_graficos.get("momentos", [])
    cortes = datos_graficos.get("corte", [])
    cargas_puntuales = datos_graficos.get("cargas_puntuales", [])
    reacciones = datos_graficos.get("reacciones", {})

    if titulo is None:
        titulo = "Diagrama Momento y Corte"

    fig, axs = plt.subplots(2, 1, figsize=(10, 8), sharex=True)
    ax_momento, ax_corte = axs

    # --- Margen vertical dinámico ---
    y_vals = momentos + cortes
    if y_vals:
        y_max = max(y_vals)
        y_min = min(y_vals)
        margen = 0.1 * max(abs(y_max), abs(y_min))
        ax_momento.set_ylim(y_min - margen, y_max + margen)
        ax_corte.set_ylim(y_min - margen, y_max + margen)

    # --- Momento ---
    if momentos:
        ax_momento.plot(x, momentos, label="Momento flector (kNm)", color="blue", marker='o')
        ax_momento.axhline(0, color='black', linestyle='--', alpha=0.7)
        if hachurado:
            ax_momento.fill_between(x, momentos, 0, color='blue', alpha=0.2)
        ax_momento.set_ylabel("Momento flector (kNm)")
        ax_momento.legend()
        ax_momento.grid(True, linestyle='--', alpha=0.5)
        if invertir_momento:
            ax_momento.invert_yaxis()
        if posiciones_cero:
            for pos in posiciones_cero:
                ax_momento.axvline(pos, color='gray', linestyle=':', alpha=0.7)

        if mostrar_anotaciones:
            # Máximos y extremos
            max_pos = max(momentos)
            min_neg = min(momentos)
            if max_pos > 0:
                idx_max = momentos.index(max_pos)
                x_max = x[idx_max]
                ax_momento.text(x_max + 0.2, max_pos + margen * 0.5,
                                f"Max+: {max_pos:.2f} kNm\nx={x_max:.2f} m",
                                fontsize=9, ha='left', va='bottom')
            if min_neg < 0:
                idx_min = momentos.index(min_neg)
                x_min = x[idx_min]
                ax_momento.text(x_min + 0.2, min_neg - margen * 0.5,
                                f"Max–: {min_neg:.2f} kNm\nx={x_min:.2f} m",
                                fontsize=9, ha='left', va='top')

            for xi, val, ha in [(x[0], momentos[0], 'left'), (x[-1], momentos[-1], 'right')]:
                ax_momento.annotate(f"{val:.2f} kNm",
                                    xy=(xi, val),
                                    xytext=(xi + 0.2 if ha == 'left' else xi - 0.2,
                                            val + margen * 0.3 if val > 0 else val - margen * 0.3),
                                    textcoords='data',
                                    fontsize=8, ha=ha,
                                    va='bottom' if val > 0 else 'top')

            # Cargas puntuales
            for carga in cargas_puntuales:
                x_carga = carga["x"]
                P = carga["P"]
                altura_flecha = -margen if invertir_momento else margen
                ax_momento.annotate("",
                                    xy=(x_carga, 0),
                                    xytext=(x_carga, altura_flecha),
                                    arrowprops=dict(arrowstyle='->', color='green', linewidth=1.5))
                ax_momento.text(x_carga,
                                altura_flecha - 0.1 if invertir_momento else altura_flecha + 0.1,
                                f"{P:.1f} kN",
                                ha='center',
                                va='top' if invertir_momento else 'bottom',
                                fontsize=8, color='green')

            # Longitud como cota
            longitud_tramo = x[-1] - x[0]
            x_centro = x[0] + longitud_tramo / 2
            ax_momento.annotate(f"L = {longitud_tramo:.2f} m",
                                xy=(x[0], 0), xytext=(x[-1], 0),
                                arrowprops=dict(arrowstyle='<->', color='gray'),
                                ha='center', va='bottom',
                                fontsize=8, color='gray')

    # --- Corte ---
    if cortes:
        corte_x = datos_graficos.get("corte_x", x)
        ax_corte.plot(corte_x, cortes, label="Fuerza cortante (kN)", color="red", marker='x')
        ax_corte.axhline(0, color='black', linestyle='--', alpha=0.7)
        if hachurado:
            ax_corte.fill_between(corte_x, cortes, 0, color='red', alpha=0.2)
        ax_corte.set_ylabel("Fuerza cortante (kN)")
        ax_corte.set_xlabel("Posición a lo largo del tramo (m)")
        ax_corte.legend()
        ax_corte.grid(True, linestyle='--', alpha=0.5)

        # Reacciones
        if reacciones:
            x_inicio = x[0]
            x_fin = x[-1]
            R1 = reacciones.get("izquierda", reacciones.get("total", 0))
            R2 = reacciones.get("derecha", reacciones.get("total", 0))
            ax_corte.text(x_inicio, R1, f"{R1:.2f} kN", fontsize=8, ha='left', va='bottom' if R1 > 0 else 'top')
            ax_corte.text(x_fin, R2, f"{R2:.2f} kN", fontsize=8, ha='right', va='bottom' if R2 > 0 else 'top')

        # Puntos de corte cero
        if posiciones_cero:
            for pos in posiciones_cero:
                ax_corte.axvline(pos, color='gray', linestyle=':', alpha=0.6)

    fig.suptitle(titulo)
    plt.tight_layout(rect=[0, 0, 1, 0.96])

    # --- Guardado corregido ---
    if guardar:
        carpeta = RUTAS["graficos"]
        os.makedirs(carpeta, exist_ok=True)
        nombre_base = os.path.splitext(nombre_archivo)[0] if nombre_archivo else titulo.replace(" ", "_")
        nombre_archivo = nombre_base + ".png"
        ruta_completa = os.path.join(carpeta, nombre_archivo)
        contador = 1
        while os.path.exists(ruta_completa):
            nombre_archivo = f"{nombre_base}_{contador}.png"
            ruta_completa = os.path.join(carpeta, nombre_archivo)
            contador += 1
        plt.savefig(ruta_completa, dpi=300)
        print(f"📁 Gráfico guardado como: {ruta_completa}")

    if mostrar:
        plt.show()
    else:
        plt.close()

def graficar_tramo_en_axes(ax_momento, ax_corte, tramo, desplazamiento=0.0, hachurado=True, mostrar_anotaciones=True):
    x = [xi + desplazamiento for xi in tramo["x"]]
    momentos = tramo.get("momentos", [])
    cortes = tramo.get("corte", [])
    cargas = tramo.get("cargas_puntuales", [])

    # --- Momento ---
    ax_momento.plot(x, momentos, label="Momento", color="blue", marker='o')
    if hachurado:
        ax_momento.fill_between(x, momentos, 0, color='blue', alpha=0.2)
    ax_momento.axhline(0, color='black', linestyle='--', alpha=0.7)

    if mostrar_anotaciones and momentos:
        # Momento máximo
        max_val = max(momentos)
        max_idx = momentos.index(max_val)
        max_x = x[max_idx]
        offset_y = abs(max_val) * 0.25
        ax_momento.text(
            max_x + 0.2,
            max_val - offset_y if max_val < 0 else max_val + offset_y,
            f"Max: {max_val:.2f} kNm\nx={max_x:.2f} m",
            fontsize=9,
            ha='left',
            va='bottom' if max_val > 0 else 'top'
        )

        # Momentos en extremos
        ax_momento.annotate(
            f"{momentos[0]:.2f} kNm",
            xy=(x[0], momentos[0]),
            xytext=(x[0] - 0.2, momentos[0] + abs(momentos[0]) * 0.25 * (1 if momentos[0] > 0 else -1)),
            textcoords='data',
            fontsize=8,
            ha='left',
            va='bottom' if momentos[0] > 0 else 'top'
        )
        ax_momento.annotate(
            f"{momentos[-1]:.2f} kNm",
            xy=(x[-1], momentos[-1]),
            xytext=(x[-1] + 0.2, momentos[-1] + abs(momentos[-1]) * 0.25 * (1 if momentos[-1] > 0 else -1)),
            textcoords='data',
            fontsize=8,
            ha='right',
            va='bottom' if momentos[-1] > 0 else 'top'
        )

        # Cargas puntuales (flechas hacia abajo en gráfico invertido)
        for carga in cargas:
            x_carga = carga["x"] + desplazamiento
            P = carga["P"]
            altura_flecha = -abs(max(momentos)) * 0.2 if momentos else -1.0
            ax_momento.annotate(
                "", xy=(x_carga, 0), xytext=(x_carga, altura_flecha),
                arrowprops=dict(arrowstyle='->', color='green', linewidth=1.5),
            )
            ax_momento.text(
                x_carga, altura_flecha - 0.1,
                f"{P:.1f} kN", ha='center', va='top',
                fontsize=8, color='green'
            )

    ax_momento.set_ylabel("Momento (kNm)")
    ax_momento.grid(True, linestyle='--', alpha=0.5)
    ax_momento.invert_yaxis()

    # --- Corte ---
    corte_x = tramo.get("corte_x", tramo["x"])
    corte_x = [xi + desplazamiento for xi in corte_x]
    ax_corte.plot(corte_x, cortes, label="Corte", color="red", marker='x')
    if hachurado:
        ax_corte.fill_between(corte_x, cortes, 0, color='red', alpha=0.2)
    ax_corte.axhline(0, color='black', linestyle='--', alpha=0.7)
    ax_corte.set_ylabel("Corte (kN)")
    ax_corte.grid(True, linestyle='--', alpha=0.5)

    # Reacciones (si están disponibles)
    if tramo.get("reacciones"):
        reacciones = tramo["reacciones"]
        x_inicio = x[0]
        x_fin = x[-1]
        R1 = reacciones.get("izquierda", reacciones.get("total", 0))
        R2 = reacciones.get("derecha", reacciones.get("total", 0))

        ax_corte.text(x_inicio, R1, f"{R1:.2f} kN", fontsize=8, ha='left', va='bottom' if R1 > 0 else 'top')
        ax_corte.text(x_fin, R2, f"{R2:.2f} kN", fontsize=8, ha='right', va='bottom' if R2 > 0 else 'top')

def graficar_diagrama_global(tramos, titulo="Diagrama Global", mostrar=True, guardar=False, nombre_archivo=None):
    fig, axs = plt.subplots(2, 1, figsize=(12, 8), sharex=True)
    ax_momento, ax_corte = axs

    desplazamiento = 0.0
    ya_anotados = set()
    todos_momentos = []
    todos_cortes = []

    for i, tramo in enumerate(tramos):
        x_local = tramo["x"]
        x = [xi + desplazamiento for xi in x_local]
        momentos = tramo.get("momentos", [])
        cortes = tramo.get("corte", [])
        corte_x = tramo.get("corte_x", x_local)
        corte_x = [xi + desplazamiento for xi in corte_x]
        cargas = tramo.get("cargas_puntuales", [])
        posiciones_cero = tramo.get("posiciones_cero", [])
        momento_max = tramo.get("momento_tramo")
        x_momento_max = tramo.get("x_momento_tramo")

        todos_momentos.extend(momentos)
        todos_cortes.extend(cortes)

        # --- Momento ---
        ax_momento.plot(x, momentos, label=f"Tramo {i+1}", color="blue", marker='o')
        ax_momento.fill_between(x, momentos, 0, color='blue', alpha=0.2)
        ax_momento.axhline(0, color='black', linestyle='--', alpha=0.7)

        for pos in posiciones_cero:
            ax_momento.axvline(pos + desplazamiento, color='gray', linestyle=':', alpha=0.7)

        extremos = [(x[0], momentos[0]), (x[-1], momentos[-1])]
        if momento_max is not None and x_momento_max is not None:
            extremos.append((x_momento_max + desplazamiento, momento_max))

        for xi, val in extremos:
            clave = (round(xi, 2), round(val, 2))
            if clave not in ya_anotados:
                offset_y = abs(val) * 0.25
                ax_momento.text(
                    xi + 0.2,
                    val + offset_y if val > 0 else val - offset_y,
                    f"{val:.2f} kNm\nx={xi:.2f} m",
                    fontsize=9,
                    ha='left',
                    va='bottom' if val > 0 else 'top',
                    bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="blue", alpha=0.7)
                )
                ya_anotados.add(clave)

        for carga in cargas:
            x_carga = carga["x"] + desplazamiento
            P = carga["P"]
            altura_flecha = -abs(max(momentos)) * 0.2 if momentos else -1.0
            ax_momento.annotate(
                "", xy=(x_carga, 0), xytext=(x_carga, altura_flecha),
                arrowprops=dict(arrowstyle='->', color='green', linewidth=1.5),
            )
            ax_momento.text(
                x_carga, altura_flecha - 0.1,
                f"{P:.1f} kN", ha='center', va='top',
                fontsize=8, color='green',
                bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="green", alpha=0.8)
            )

        # --- Corte ---
        ax_corte.plot(corte_x, cortes, label=f"Tramo {i+1}", color="red", marker='x')
        ax_corte.fill_between(corte_x, cortes, 0, color='red', alpha=0.2)
        ax_corte.axhline(0, color='black', linestyle='--', alpha=0.7)

        for pos in posiciones_cero:
            ax_corte.axvline(pos + desplazamiento, color='gray', linestyle=':', alpha=0.6)

        if cortes:
            R1 = cortes[0]
            R2 = cortes[-1]
            ax_corte.text(x[0], R1, f"{R1:.2f} kN", fontsize=8, ha='left',
                          va='bottom' if R1 > 0 else 'top',
                          bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="red", alpha=0.6))
            ax_corte.text(x[-1], R2, f"{R2:.2f} kN", fontsize=8, ha='right',
                          va='bottom' if R2 > 0 else 'top',
                          bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="red", alpha=0.6))

        for carga in cargas:
            x_carga = carga["x"] + desplazamiento
            P = carga["P"]
            altura_flecha = abs(max(cortes)) * 0.2 if cortes else 1.0
            ax_corte.annotate(
                "", xy=(x_carga, 0), xytext=(x_carga, -altura_flecha),
                arrowprops=dict(arrowstyle='->', color='green', linewidth=1.5),
            )
            ax_corte.text(
                x_carga, -altura_flecha - 0.1,
                f"{P:.1f} kN", ha='center', va='top',
                fontsize=8, color='green',
                bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="green", alpha=0.8)
            )

        longitud_tramo = x[-1] - x[0]
        x_centro = x[0] + longitud_tramo / 2

        ax_corte.annotate(
            f"L = {longitud_tramo:.2f} m",
            xy=(x_centro, 0),
            xytext=(x_centro, -0.1 * abs(max(cortes)) if cortes else -1.0),
            ha='center',
            va='bottom',
            fontsize=8,
            color='gray',
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="gray", alpha=0.8),
            arrowprops=dict(arrowstyle='<->', color='gray')
        )

        desplazamiento += x_local[-1]

    # --- Margen vertical dinámico ---
    y_vals = todos_momentos + todos_cortes
    if y_vals:
        y_max = max(y_vals)
        y_min = min(y_vals)
        margen = 0.1 * max(abs(y_max), abs(y_min))
        ax_momento.set_ylim(y_min - margen, y_max + margen)
        ax_corte.set_ylim(y_min - margen, y_max + margen)

    ax_momento.set_ylabel("Momento flector (kNm)")
    ax_corte.set_ylabel("Fuerza cortante (kN)")
    ax_corte.set_xlabel("Posición global (m)")
    ax_momento.grid(True, linestyle='--', alpha=0.5)
    ax_corte.grid(True, linestyle='--', alpha=0.5)
    ax_momento.invert_yaxis()

    fig.suptitle(titulo)
    fig.text(0.99, 0.01, "Arq. Claudio E. Tomatis", ha='right', va='bottom', fontsize=8, color='gray')
    plt.tight_layout(rect=[0, 0.03, 1, 0.95])

    if guardar:
        carpeta = RUTAS["graficos"]
        os.makedirs(carpeta, exist_ok=True)
        nombre_base = os.path.splitext(nombre_archivo)[0] if nombre_archivo else titulo.replace(" ", "_")
        nombre_archivo = nombre_base + ".png"
        ruta_completa = os.path.join(carpeta, nombre_archivo)
        contador = 1
        while os.path.exists(ruta_completa):
            nombre_archivo = f"{nombre_base}_{contador}.png"
            ruta_completa = os.path.join(carpeta, nombre_archivo)
            contador += 1
        plt.savefig(ruta_completa, dpi=300)
        print(f"📁 Gráfico guardado como: {ruta_completa}")

    if mostrar:
        plt.show()
    else:
        plt.close()

def graficar_todos_los_tramos(diagrama):
    nombre_viga = diagrama.get("nombre_viga", "Viga sin nombre")
    for tramo_id, info in diagrama.get("momentos_tramo", {}).items():
        titulo = f"Diagrama Momento y Corte - {nombre_viga} - Tramo {tramo_id}"
        datos_graficos = info.get("datos_graficos", {})
        posiciones_cero = info.get("posiciones_cero", [])
        if "cargas_puntuales" in info:
            datos_graficos["cargas_puntuales"] = [
                {"x": carga.get("posicion", 0), "P": carga.get("intensidad", 0)}
                for carga in info.get("cargas_puntuales", [])
            ]
        graficar_momento_corte(
            datos_graficos,
            titulo=titulo,
            mostrar=True,
            guardar=False,
            invertir_momento=True,
            posiciones_cero=posiciones_cero
        )

def resumen_barras(barras):
    if not barras or barras.get('cantidad', 0) == 0:
        return "0 barras (Área total: 0.0 mm²)"
    return f"{barras['cantidad']} barras Ø{barras['diametro_mm']} (Área total: {barras['area_total_mm2']:.1f} mm²)"

def calcular_armadura_corte_por_tramo(datos_graficos, b, h_util, fy, fc):
    corte = datos_graficos.get("corte", [])
    corte_x = datos_graficos.get("corte_x", [])

    if not corte or not corte_x:
        print("❌ Datos insuficientes para calcular corte")
        return None, None

    max_corte = max(abs(val) for val in corte)
    posicion_max_corte = corte_x[corte.index(max(corte, key=abs))]

    b_mm = b * 1000
    d_mm = h_util * 1000

    Vc_N = 0.16666 * (fc ** 0.5) * b_mm * d_mm
    Vmax_N = max_corte * 1000

    # Límites reglamentarios unificados
    separacion_maxima_mm = 200
    separacion_minima_mm = 100

    # Datos de estribos
    diam_mm = 6
    tipo_estribo = "2Ø6"
    n_barras = 2
    area_estribo_mm2 = n_barras * (3.14 * (diam_mm ** 2) / 4)

    if Vmax_N <= Vc_N:
        # Solo armadura mínima
        print("🟡 Vc ≥ Vmax → No se requiere armadura por resistencia. Armadura mínima por reglamento.")

        Asv_min_mm2_m = 0.33 * (fc ** 0.5) * b_mm / fy
        separacion_mm = area_estribo_mm2 / Asv_min_mm2_m

        if separacion_mm > separacion_maxima_mm:
            print(f"⚠️ Separación mínima excedida ({separacion_mm:.2f} mm). Ajustando a {separacion_maxima_mm} mm.")
            separacion_mm = separacion_maxima_mm
        elif separacion_mm < separacion_minima_mm:
            print(f"⚠️ Separación mínima menor que {separacion_minima_mm} mm. Ajustando.")
            separacion_mm = separacion_minima_mm

        armadura_corte = {
            "separacion_mm": round(separacion_mm, 2),
            "tipo_estribo": tipo_estribo,
            "Asv_mm2_por_metro": round(Asv_min_mm2_m, 2),
            "modo": "mínima"
        }
        print(f"🧮 Estribos: {tipo_estribo}, separación = {separacion_mm:.2f} mm (modo mínima)")
        return armadura_corte, posicion_max_corte

    # Armadura por resistencia requerida
    Vs_N = Vmax_N - Vc_N

    def calcular_separacion(diametro, n_barras_):
        area = n_barras_ * (3.14 * (diametro ** 2) / 4)
        separacion = (area * fy * d_mm) / Vs_N
        return separacion, area

    # Calculamos separación y área para Ø6
    s_mm, as_estribo_mm2 = calcular_separacion(diam_mm, n_barras)

    # Probar estribos más gruesos si separación muy chica
    if s_mm < separacion_minima_mm:
        print(f"⚠️ Estribos Ø6 muy juntos ({s_mm:.2f} mm). Probamos con Ø8...")
        diam_mm = 8
        tipo_estribo = "2Ø8"
        s_mm, as_estribo_mm2 = calcular_separacion(diam_mm, n_barras)

        if s_mm < separacion_minima_mm:
            print(f"⚠️ Ø8 sigue muy ajustado ({s_mm:.2f} mm). Probamos con Ø10...")
            diam_mm = 10
            tipo_estribo = "2Ø10"
            s_mm, as_estribo_mm2 = calcular_separacion(diam_mm, n_barras)

    Asv_resist_mm2_m = as_estribo_mm2 * (1000 / s_mm)
    Asv_min_mm2_m = 0.33 * (fc ** 0.5) * b_mm / fy

    # Decidir cuál armadura usar
    if Asv_min_mm2_m > Asv_resist_mm2_m:
        print("🟡 Se adopta armadura mínima (es más exigente que la resistencia)")
        separacion_mm = area_estribo_mm2 / Asv_min_mm2_m
        modo = "mínima"
    else:
        print("🟢 Se adopta armadura por resistencia")
        separacion_mm = s_mm
        modo = "resistencia"

    # Ajustar separacion a límites reglamentarios
    if separacion_mm > separacion_maxima_mm:
        print(f"⚠️ Separación excede límite máximo ({separacion_mm:.2f} mm). Ajustando a {separacion_maxima_mm} mm.")
        separacion_mm = separacion_maxima_mm
    elif separacion_mm < separacion_minima_mm:
        print(f"⚠️ Separación menor que mínimo ({separacion_mm:.2f} mm). Ajustando a {separacion_minima_mm} mm.")
        separacion_mm = separacion_minima_mm

    armadura_corte = {
        "separacion_mm": round(separacion_mm, 2),
        "tipo_estribo": tipo_estribo,
        "Asv_mm2_por_metro": round(area_estribo_mm2 * (1000 / separacion_mm), 2),
        "modo": modo
    }

    print(f"🧮 Estribos finales: {tipo_estribo}, separación = {separacion_mm:.2f} mm (modo: {modo})")
    return armadura_corte, posicion_max_corte

def calcular_computo_tramo(tramo_id, datos_tramo, pesos_ml, momentos_tramo=None, altura_h=0.4, ancho_b=0.2):
    print(f"\n📐 Procesando tramo: {tramo_id}")
    print(f"📏 altura_h: {altura_h} | ancho_b: {ancho_b}")
    kg_por_diametro = {}
    peso_alambre = 0.0
    nro_estribos = 0
    
    def es_voladizo(tramo):
        return tramo.get("tipo", "").lower() == "voladizo"

    def extraer_diametro_base(tipo):
        if "Ø" in tipo:
            return "Ø" + tipo.split("Ø")[-1]
        return tipo

    def zonas_armado_desde_posiciones_cero(tramo_dict, h):
        pos = momentos_tramo.get(tramo_id, {}).get("posiciones_cero", [])
        if not pos and tramo_dict.get("zona_extendida"):
            print("🔹Sin posiciones cero → Zona extendida activa")
            return {
                "superior_extendido": (0.0, tramo_dict.get("longitud", 0.0))
            }
        if tramo_dict.get("tipo", "") != "tramo" or len(pos) != 2:
            return {}

        x1, x2 = pos
           
        zona_sup_izq = (0.0, round(x1 + h, 3))  # sube al inicio
        zona_inf_completa = (0.0, tramo_dict.get("longitud", 0.0))        
        zona_inf_central = (round(x1, 3), round(x2, 3))  # como venía
        zona_sup_der = (round(x2, 3), round(tramo_dict.get("longitud", 0.0) + h, 3))  # baja antes del final
        zona_sup_extendida = (0.0, tramo_dict.get("longitud", 0.0))

        print(f"📏 Zonas de armado (desde posiciones cero):")
        print(f"  🔹 Superior izq: {zona_sup_izq}")
        print(f"  🔹 Inferior completa : {zona_inf_completa}")
        print(f"  🔹 Inferior central : {zona_inf_central}")
        print(f"  🔹 Superior der: {zona_sup_der}")
        

        zonas = {
            "superior_izq": zona_sup_izq,
            "inferior_completa": zona_inf_completa,
            "inferior_central": zona_inf_central,
            "superior_der": zona_sup_der
        }

        if tramo_dict.get("zona_extendida"):
            zonas["superior_extendido"] = (0.0, tramo_dict.get("longitud", 0.0))
            print(f"  🔹 Superior ext.  : {zona_sup_extendida}")

        return zonas


    def asignar_desde_hasta(barra, tramo, zonas):
        zona = barra.get("zona", "")
        cantidad = barra.get("cantidad", 0)
        longitud_total = tramo.get("longitud", 0.0)

        if zona == "inferior" and zonas:
            inferior_completa = zonas.get("inferior_completa", (0.0, 0.0))
            inferior_central = zonas.get("inferior_central", (0.0, 0.0))

            barras_expandidas = []

            # Calculo longitudes de cada tramo
            largo_completa = inferior_completa[1] - inferior_completa[0]
            largo_central = inferior_central[1] - inferior_central[0]
            largo_total = largo_completa + largo_central

            if largo_total == 0:
                # Evitar división por cero
                return []
            
            # Factores de ajuste por zona
            factor_completa = 1.03
            factor_central = 1.05

            # Proporciones según longitud
            prop_completa = 0.6
            prop_central = 0.4

            # Cantidades proporcionales sin redondear
            cant_completa = cantidad * prop_completa * factor_completa
            cant_central = cantidad * prop_central * factor_central

            def redondear(valor, base=0.05):
                return round(base * round(valor / base), 2)

            if inferior_completa != (0.0, 0.0) and cant_completa > 0:
                barras_expandidas.append({
                    **barra,
                    "cantidad": redondear(cant_completa),
                    "desde": inferior_completa[0],
                    "hasta": inferior_completa[1],
                    "margen": 0.05  # margen técnico
                })

            if inferior_central != (0.0, 0.0) and cant_central > 0:
                barras_expandidas.append({
                    **barra,
                    "cantidad": redondear(cant_central),
                    "desde": inferior_central[0],
                    "hasta": inferior_central[1],
                    "margen": 0.05  # margen técnico
                })

            return barras_expandidas

        # Para otras zonas, devolver la barra tal cual si tiene rango
        rango = zonas.get(zona)
        if rango:
            return [{
                **barra,
                "desde": rango[0],
                "hasta": rango[1]
            }]
        else:
            print(f"⚠️ Zona '{zona}' sin rango definido para barra: {barra}")
            return []

    def computar_barras(tramo, pesos_ml, zonas):
        armadura = tramo.get("armadura_calculada", {})
        todas_barras = (
            armadura.get("barras_inferior", []) +
            armadura.get("barras_superior_izq", []) +
            armadura.get("barras_superior_der", [])
        )

        resultado = {}
        barras_vistas = set()

        for barra in todas_barras:
            barras_expandidas = []
            desde = barra.get("desde")
            hasta = barra.get("hasta")
            if desde is not None and hasta is not None:
                barras_expandidas = [barra]
            else:
                barras_expandidas = asignar_desde_hasta(barra, tramo, zonas)

            for b in barras_expandidas:
                dia_mm = b.get("diametro_mm")
                desde = b.get("desde")
                hasta = b.get("hasta")
                cantidad = b.get("cantidad", 0)

                if dia_mm is None or desde is None or hasta is None:
                    print(f"⚠️ Barra incompleta en tramo {tramo_id}: {b}")
                    continue

                # 🔒 Evitar duplicado
                clave_barra = (
                    b.get("zona"), dia_mm, cantidad, round(desde, 3), round(hasta, 3)
                )
                if clave_barra in barras_vistas:
                    continue
                barras_vistas.add(clave_barra)

                dia = f"Ø{dia_mm}"
                largo = abs(hasta - desde)
                peso_ml = pesos_ml.get(dia, 0)
                kg = round(peso_ml * largo * cantidad, 3)

                print(f"🔹 {dia} | Zona: {b.get('zona')} | {desde:.2f} → {hasta:.2f} m | Cant: {cantidad} → {kg} kg")
                resultado[dia + "_kg"] = round(resultado.get(dia + "_kg", 0) + kg, 3)
        return resultado

    def agregar_auxiliares_fijos(tramo, pesos_ml):
        longitud = tramo.get("longitud", 0.0)
        aux = {
            "Ø8_kg": round(2 * pesos_ml.get("Ø8", 0.0) * longitud, 3),
            "Ø10_kg": round(2 * pesos_ml.get("Ø10", 0.0) * longitud, 3)
        }
        print(f"⚙️ Auxiliares → Ø8: {aux['Ø8_kg']} kg | Ø10: {aux['Ø10_kg']} kg")
        return aux

    def computar_estribos(tramo, pesos_ml):
        corte = tramo.get("armadura_corte_calculada", {})
        datos = corte.get("armadura_corte", {})

        sep_mm = datos.get("separacion_mm", 0.0)
        tipo = datos.get("tipo_estribo", "")
        tipo_base = extraer_diametro_base(tipo)
        longitud = tramo.get("longitud", 0.0)

        if es_voladizo(tramo) and sep_mm > 200:
            sep_mm = 200
            print(f"🧱 Voladizo → separación ajustada a 200 mm")

        nro = int(longitud / (sep_mm / 1000)) + 1
        long_estribo_m = round(2 * (altura_h + ancho_b) + 0.05, 3)  # ✅ ¡ajustado!
        peso_unitario = round(long_estribo_m * pesos_ml.get(tipo_base, 0.0), 3)
        peso_total = round(nro * peso_unitario * 1.05, 3)
        alambre_unitario = 0.04
        alambre = round(nro * alambre_unitario, 3)
        # 🧹 Normalización final del tipo
        if tipo.startswith("2Ø"):
            print(f"⚙️ Tipo '{tipo}' redefinido como {tipo_base} para evitar duplicación en cómputo")
            tipo = tipo_base  # ✅ ahora el return y el dict de kg usan la versión simple

        # 📦 Consola técnica

        print(f"🧵 Estribos: {nro} × {long_estribo_m} m → {peso_total} kg + {alambre} kg alambre (incluye 5% desperdicio)")
        return tipo, peso_total, alambre, nro

    zonas_armado = zonas_armado_desde_posiciones_cero(datos_tramo, altura_h)
    barras_kg = computar_barras(datos_tramo, pesos_ml, zonas_armado)
    auxiliares_kg = agregar_auxiliares_fijos(datos_tramo, pesos_ml)
    tipo_estr, kg_estr, kg_alambre, nro_estr = computar_estribos(datos_tramo, pesos_ml)

    for clave, kg in barras_kg.items():
        kg_por_diametro[clave] = round(kg_por_diametro.get(clave, 0.0) + kg, 3)

    for clave, kg in auxiliares_kg.items():
        kg_por_diametro[clave] = round(kg_por_diametro.get(clave, 0.0) + kg, 3)

    kg_por_diametro[tipo_estr + "_kg"] = round(kg_por_diametro.get(tipo_estr + "_kg", 0.0) + kg_estr, 3)

    return kg_por_diametro, kg_alambre, nro_estr

def guardar_computo_desde_doblado(nombre_viga, esquema_doblado, info_viga_completa, materiales, informativos):
    pesos_ml = materiales.get("peso_por_ml", {})
    recubrimientos = materiales.get("recubrimientos", {})
    comp = {}
    info_viga = info_viga_completa
    momentos_de_la_viga = info_viga.get("momentos_tramo", {})

    # 🧱 Geometría
    b = info_viga.get("dimensiones", {}).get("b", 0.0)
    d_m = info_viga.get("dimensiones", {}).get("h", 0.0)
    recub_inf_cm = recubrimientos.get("interior_protegido", 3.0)  # cm
    recub_inf = recub_inf_cm / 100  # m
    h_total = round(d_m + recub_inf, 3)  # si ya está en metros con recubrimiento
    l = info_viga.get("dimensiones", {}).get("longitud_total", 0.0)
    volumen = round(b * h_total * l, 3)

    # ✅ Computo final desde tramos
    def recalcular_materiales_desde_tramos(info_viga, pesos_ml):
        kg_por_diametro = {}
        total_alambre = 0.0
        total_estribos = 0
        momentos_de_la_viga = info_viga.get("momentos_tramo", {})

        for tramo_id, datos_tramo in info_viga.get("tramos", {}).items():
            kg_tramo, alambre, estribos_count = calcular_computo_tramo(
                tramo_id,
                datos_tramo,
                pesos_ml,
                momentos_tramo=momentos_de_la_viga,
                altura_h=h_total,
                ancho_b=b
            )
            for k, v in kg_tramo.items():
                kg_por_diametro[k] = round(kg_por_diametro.get(k, 0.0) + v, 3)
            total_alambre += alambre
            total_estribos += estribos_count

        kg_por_diametro["peso_alambre_kg"] = round(total_alambre, 3)
        kg_por_diametro["nro_estribos"] = total_estribos
        kg_por_diametro["acero_total_kg"] = round(
            sum(v for k, v in kg_por_diametro.items() if k.endswith("_kg")),
            3
        )
        return kg_por_diametro

    # ⚙️ Sumar materiales confiables
    kg_por_diametro = recalcular_materiales_desde_tramos(info_viga, pesos_ml)
    acero_total = kg_por_diametro.get("acero_total_kg", 0.0)

    def tiene_voladizo(viga):
        return any(tramo.get("tipo", "").lower() == "voladizo" for tramo in viga.get("tramos", {}).values())

    def es_viga_continua(viga):
        return len(viga.get("tramos", {})) > 1

    # 📦 Bloque final
    comp.update({
        "tipo": "estructural",
        "estructura": "viga continua" if es_viga_continua(info_viga) else "tramo",
        "continua": es_viga_continua(info_viga),
        "es_voladizo": tiene_voladizo(info_viga),
        "fc": info_viga.get("propiedades_calculo", {}).get("fc", 20),
        "d_m": round(d_m, 3),
        "h_total_m": h_total,
        "seccion": f"{b:.2f}x{h_total:.2f}",
        "longitud_m": round(l, 2),
        "volumen_m3": volumen,
        "materiales_calculados": {
            "hormigon_m3": volumen,
            **kg_por_diametro
        }
    })

    informativos["3"]["subcategorias"]["3.10"]["computo"][nombre_viga] = comp
    guardar_json(informativos, RUTAS["informacion"])

    # 🧾 Consola técnica
    print(f"\n🧾 Cómputo generado para {nombre_viga}")
    #print(f"🔸 Longitud total (m): {l}")
    #print(f"🔸 Altura total (m): {h_total}")
    #print(f"🔹 Volumen (m³): {volumen}")
    #print(f"🧱 Hormigón (m³): {volumen}")
    #print(f"🔩 Acero total (kg): {acero_total}")
    #print(f"📏 Sección: {comp['seccion']}")
    #print(f"📦 Bloque completo: {json.dumps(comp, indent=2)}")

    return comp

def normalizar_armaduras_por_tramo(info_viga):
    """
    Renombra las zonas de armadura inferior según condición central/completa,
    evitando superposiciones en esquemas, cómputo y DXF.
    """
    for tramo_id, datos_tramo in info_viga.get("tramos", {}).items():
        arm_orig = datos_tramo.get("armadura_calculada", {})
        nuevas_armaduras = {}

        for zona, barras in arm_orig.items():
            if zona == "barras_inferior":
                tipo = datos_tramo.get("tipo_inferior", "")  # puede ser 'central', 'completa', etc.
                zona_renombrada = f"barras_inferior_{tipo}" if tipo else zona
                nuevas_armaduras[zona_renombrada] = barras
            else:
                nuevas_armaduras[zona] = barras

        datos_tramo["armadura_calculada"] = nuevas_armaduras

def generar_mapa_claves(diccionario):
    return {sub: f"{cat} - {sub}" for cat, subs in diccionario.items() for sub in subs}

def armadura_completa(tramo):
    armadura = tramo.get("armadura_calculada", {})
    tipo = tramo.get("tipo", "")
    extendida = tramo.get("superior_extendida", False)

    def resumen(barras, refuerzo):
        if not barras:
            return refuerzo
        resumen = " + ".join([
            f'{b["cantidad"]}Ø{b.get("diametro") or b.get("diametro_mm") or "?"}'
            for b in barras
        ])
        return f"{resumen} + {refuerzo}"

    def reparto_apoyo(barras, refuerzo="2Ø10", porcentaje=0.4):
        if not barras:
            return refuerzo
        cantidad_total = sum(b.get("cantidad", 0) for b in barras)
        reparto = max(1, round(cantidad_total * porcentaje))
        diametro = barras[0].get("diametro") or barras[0].get("diametro_mm") or "?"
        return f"{reparto}Ø{diametro} + {refuerzo}"

    # VOLADIZO: un solo grupo arriba → se copia en los tres campos
    if tipo == "voladizo":
        arriba_raw = armadura.get("barras_superior_izq", []) or armadura.get("barras_superior_der", [])
        arriba_str = resumen(arriba_raw, "2Ø8")
        arriba_izq = arriba = arriba_der = arriba_str

        abajo_raw = armadura.get("barras_inferior", [])
        tiene_barras = bool(abajo_raw)

        # Si no hay barras, crear auxiliar
        if not tiene_barras:
            abajo_raw = [{"cantidad": 2, "diametro": "10"}]

        # Centro: solo mostrar la auxiliar
        abajo_central = resumen([], "2Ø10")

        # Extremos: mostrar la misma auxiliar si está extendida o si no hay barras
        if extendida or not tiene_barras:
            abajo_izq = abajo_der = "2Ø10"
        else:
            abajo_izq = abajo_der = ""

    # TRAMO: reparto siempre
    elif tipo == "tramo":
        arriba_izq = resumen(armadura.get("barras_superior_izq", []), "2Ø8")
        arriba = resumen(armadura.get("barras_superior", []), "2Ø8")
        arriba_der = resumen(armadura.get("barras_superior_der", []), "2Ø8")

        abajo_raw = armadura.get("barras_inferior", [])
        abajo_central = resumen(abajo_raw, "2Ø10")

        abajo_izq = reparto_apoyo(abajo_raw)
        abajo_der = reparto_apoyo(abajo_raw)

    else:
        # Otro tipo no contemplado
        arriba_izq = arriba = arriba_der = ""
        abajo_izq = abajo_central = abajo_der = ""

    return {
        "Arriba izq. nº/Ø": arriba_izq,
        "Arriba nº/Ø": arriba,
        "Arriba der. nº/Ø": arriba_der,
        "Abajo izq. nº/Ø": abajo_izq,
        "Abajo nº/Ø": abajo_central,
        "Abajo der. nº/Ø": abajo_der
    }

def obtener_momento(resultados, apoyo_id, lado):
    valor = resultados.get(apoyo_id, None)

    if isinstance(valor, dict):
        momento = valor.get("momento", {})
        if isinstance(momento, dict):
            return momento.get(lado, "")
        else:
            return ""
    elif isinstance(valor, (int, float)):
        return valor  # asumimos que es el momento directamente
    else:
        return ""
    
def construir_filas_planilla(viga_info, estructura_columnas, mapa_claves=None):
    filas = []

    nombre_viga = viga_info.get("nombre_viga", "Sin nombre")
    tramos = viga_info.get("tramos", {})
    momentos_tramo = viga_info.get("momentos_tramo", {})
    resultados = viga_info.get("resultados_calculo", {})
    apoyos = viga_info.get("apoyos", {})

    for tramo_id, tramo in tramos.items():
        fila = {}

        # ID
        fila["Nombre de viga"] = nombre_viga
        fila["Nombre de tramo"] = tramo_id

        # Geometría
        fila["L (m)"] = tramo.get("longitud", "")

        # Dimensiones
        dim = viga_info.get("dimensiones", {})
        b_m = dim.get("b", 0)
        h_m = dim.get("h", 0)

        b_cm = round(b_m * 100, 1)
        d_cm = round(h_m * 100, 1)
        h_cm = round(d_cm + 3, 1)

        fila["b (cm)"] = b_cm
        fila["d (cm)"] = d_cm
        fila["h (cm)"] = h_cm

        # Armaduras
        armaduras = armadura_completa(tramo)
        for clave, valor in armaduras.items():
            fila[clave] = valor

        # Estribos
        corte_data = tramo.get("armadura_corte_calculada", {})
        corte = corte_data.get("armadura_corte", {})

        tipo_estribo = corte.get("tipo_estribo", "")
        separacion_mm = corte.get("separacion_mm", 0)
        modo = corte.get("modo", "").lower()

        separacion_cm = round(separacion_mm / 10, 1) if separacion_mm else ""
        longitud = tramo.get("longitud", 0)
        try:
            longitud_mm = longitud * 1000  # metros → milímetros
            cantidad = int(round(longitud_mm / separacion_mm)) if separacion_mm else ""
        except TypeError:
            cantidad = ""


        zona = "Res." if "resist" in modo else "Min." if "min" in modo else ""
        descripcion = f"{tipo_estribo} c/{separacion_cm} cm" if tipo_estribo and separacion_cm else ""

        fila["Diám.(mm)"] = tipo_estribo
        fila["Separ.(cm)"] = separacion_cm
        fila["Zona"] = zona
        fila["Cantidad"] = cantidad
        fila["Descripción"] = descripcion

        # Momentos
        fila["M.tramo (kNm)"] = momentos_tramo.get(tramo_id, {}).get("momento_tramo", "")
        fila["M.izq. (kNm)"] = ""
        fila["M.der. (kNm)"] = ""

        for apoyo_id, apoyo in apoyos.items():
            if apoyo.get("izq") == tramo_id:
                fila["M.izq. (kNm)"] = obtener_momento(resultados, apoyo_id, "der")
            if apoyo.get("der") == tramo_id:
                fila["M.der. (kNm)"] = obtener_momento(resultados, apoyo_id, "izq")

        # Notas
        puntos = momentos_tramo.get(tramo_id, {}).get("posiciones_cero", [])
        fila["P.I.(m)"] = ", ".join([f"{p:.2f}" for p in puntos]) if puntos else ""
        observacion_base = tramo.get("observaciones", "")
        tipo_tramo = tramo.get("tipo", "")

        if tipo_tramo == "voladizo":
            nota_voladizo = "Voladizo: momento negativo en apoyo"
            observacion = f"{observacion_base} | {nota_voladizo}" if observacion_base else nota_voladizo
        else:
            observacion = observacion_base

        fila["Observaciones"] = observacion

        filas.append(fila)

    return filas

# --- Funciones auxiliares ---
def construir_estructura_columnas(planilla_datos):
    columnas = {}
    for clave in planilla_datos[0].keys():
        if " - " in clave:
            bloque, subcolumna = clave.split(" - ", 1)
        else:
            bloque, subcolumna = "Otros", clave
        columnas.setdefault(bloque, []).append(subcolumna)
    return columnas

def main():
    reacciones = cargar_json(RUTAS["reacciones"])
    informativos = cargar_json(RUTAS["informacion"])
    cargas_vigas = cargar_json(RUTAS["cargas_vigas"])
    materiales = cargar_json(RUTAS["materiales"])
    diagramas_graficos = cargar_json(RUTAS["diagramas_graficos"])
    vigas_info = cargar_json(RUTAS["vigas_info"])

    niveles_validos = set(reacciones.keys())
    nivel = input(f"📌 ¿En qué nivel querés crear la viga? {sorted(niveles_validos)}: ").strip()
    if nivel not in niveles_validos:
        print("⚠️ Nivel inválido. Se asignará `PB` por defecto.")
        nivel = "PB"

    existentes = list(informativos["3"]["subcategorias"]["3.10"]["computo"].keys())
    nombre_viga = generar_nombre_viga(nivel, existentes)

# Inicializar la viga en informativos 
    if "computo" not in informativos["3"]["subcategorias"]["3.10"]:
        informativos["3"]["subcategorias"]["3.10"]["computo"] = {}

    informativos["3"]["subcategorias"]["3.10"]["computo"][nombre_viga] = {
        "materiales": {},
        "dimensiones": {},
        "propiedades_calculo": {},
    }

    vigas_info[nombre_viga] = {
        "nivel": nivel,
        "tramos": [],
        "apoyos": {},
        "cargas_por_tramo": {},
        "resultados_calculo": {},
        "momentos_tramo": {},
        "materiales": {},
        "dimensiones": {},
        "propiedades_calculo": {}
    }

    # Inicializar reacciones para la viga
    if nivel not in reacciones:
        reacciones[nivel] = {}

    if "vigas" not in reacciones[nivel]:
        reacciones[nivel]["vigas"] = {}

    # Preguntar tramos y construir apoyos
    tramos = preguntar_tramos_viga_v2(nombre_viga, nivel)
    apoyos = construir_apoyos_simplificados(tramos)
    for apoyo_id, apoyo in apoyos.items():
        apoyo['izq'] = apoyo.pop('conecta_tramo_izq')
        apoyo['der'] = apoyo.pop('conecta_tramo_der')

    longitud_total = sumar_longitudes(tramos)

    # Guardar tramos y longitud total en informativos (temporal)
    informativos["3"]["subcategorias"]["3.10"]["computo"][nombre_viga]["tramos"] = tramos
    informativos["3"]["subcategorias"]["3.10"]["computo"][nombre_viga]["dimensiones"]["longitud_total"] = longitud_total

    # Guardar apoyos en reacciones
    reacciones[nivel]["vigas"][nombre_viga] = {
        "tipo_carga": None,
        "reacciones": {},
        "apoyos": apoyos
    }

    # Generar y asignar cargas interactivamente
    cargas_asignadas = generar_cargas_viga_interactivo(nombre_viga, nivel, reacciones, RUTAS["cargas_vigas"])

    # Pedir rangos para cada carga asignada
    print("\n🛠️ Ahora definí los rangos de aplicación para cada carga seleccionada:")
    print(f"\nLongitud total de la viga: {longitud_total:.2f} m")

    for q_key, q_info in cargas_asignadas.items():
        tipo = q_info.get("tipo", "distribuida")

        valor_carga = q_info.get("total", {}).get("distribuida", {}).get("valor", None) or q_info.get("valor", "desconocido")
        print(f"\n📌 Carga {q_key} con valor aproximado {valor_carga} kN/m")

        if tipo == "puntual":
            while True:
                try:
                    x = float(input(f"  - ¿En qué distancia desde el inicio de la viga querés que se aplique la carga puntual? [m]: "))
                    if not (0 <= x <= longitud_total):
                        print(f"    ❌ Debe estar entre 0 y {longitud_total:.2f}")
                        continue
                    break
                except ValueError:
                    print("    ❌ Entrada inválida, probá con un número.")
            cargas_asignadas[q_key]["posicion"] = x
        else:  # distribuidas u otros tipos con rango
            while True:
                try:
                    x1 = float(input(f"  - Desde qué distancia desde el inicio de la viga? [m]: "))
                    if not (0 <= x1 <= longitud_total):
                        print(f"    ❌ Debe estar entre 0 y {longitud_total:.2f}")
                        continue
                    break
                except ValueError:
                    print("    ❌ Entrada inválida, probá con un número.")

            while True:
                x2_input = input(f"  - Hasta qué distancia? (ENTER para usar {longitud_total:.2f} m): ").strip()
                if x2_input == "":
                    x2 = longitud_total
                    break
                try:
                    x2 = float(x2_input)
                    if x2 < x1:
                        print("    ❌ El valor final no puede ser menor que el inicial.")
                        continue
                    if x2 > longitud_total:
                        print(f"    ⚠️ Excede la longitud total, se ajusta a {longitud_total:.2f}")
                        x2 = longitud_total
                    break
                except ValueError:
                    print("    ❌ Entrada inválida, probá con un número.")
            cargas_asignadas[q_key]["rango"] = [x1, x2]

    for q_key, q_info in cargas_asignadas.items():
        if "rango" not in q_info:
            q_info["rango"] = [0, longitud_total]
    # Asignar cargas a tramos
    cargas_por_tramo = asignar_cargas_a_tramos(tramos, cargas_asignadas)

    print("\n📊 Cargas asignadas por tramo:")
    for tramo_id, cargas in cargas_por_tramo.items():
        print(f"  Tramo {tramo_id}:")
        for carga in cargas.get("cargas_distribuidas", []):
            intensidad = carga.get("intensidad")
            longitud = carga.get("longitud")
            componentes = carga.get("componentes", [])
            print(f"    - Distribuida: {intensidad} kN/m sobre {longitud} m")
            if componentes:
                print(f"        Componentes: {', '.join(componentes)}")

    # Guardar cargas por tramo en vigas_info (NO en informativos)
    vigas_info[nombre_viga]["cargas_por_tramo"] = cargas_por_tramo

    # Guardar datos de tramos y apoyos también en vigas_info
    vigas_info[nombre_viga]["tramos"] = tramos
    vigas_info[nombre_viga]["apoyos"] = apoyos

    # Calcular dimensiones y pedir ancho
    dimensiones = predimensionar_viga_por_tramos(tramos)
    ancho_cm = int(input("¿Qué ancho querés usar para la viga? [cm]: "))
    dimensiones["b"] = ancho_cm / 100

    # Guardar dimensiones en vigas_info y actualizar propiedades en informativos (por ahora)
    datos_viga = informativos["3"]["subcategorias"]["3.10"]["computo"][nombre_viga]
    datos_viga["dimensiones"].update({
        "b": dimensiones["b"],
        "h": dimensiones["h"]
    })

    props = obtener_propiedades_materiales_viga(datos_viga)
    fc = props["fc"]
    Ec = props["Ec"]

    datos_viga.setdefault("propiedades_calculo", {})
    datos_viga["propiedades_calculo"].update({
        "fc": fc,
        "Ec": Ec,
        "fy": 420
    })

    # Calcular inercia y rigidez
    I = calcular_inercia_viga(datos_viga)
    EI = calcular_rigidez_viga(Ec, I)

    datos_viga["dimensiones"]["inercia"] = I
    datos_viga["propiedades_calculo"]["rigidez_EI"] = EI

    # Guardar tramos y resultados en informativos y vigas_info
    datos_viga["tramos"] = tramos
    vigas_info[nombre_viga]["materiales"] = datos_viga["materiales"]
    vigas_info[nombre_viga]["propiedades_calculo"] = datos_viga["propiedades_calculo"]
    vigas_info[nombre_viga]["dimensiones"] = dimensiones
    vigas_info[nombre_viga]["dimensiones"]["inercia"] = I

    # Guardar todos los JSON actualizados (vigencia para carga y cálculo)
    guardar_json(vigas_info, RUTAS["vigas_info"])
    guardar_json(informativos, RUTAS["informacion"])
    guardar_json(reacciones, RUTAS["reacciones"])

    print(f"🔧 Viga {nombre_viga} registrada con {len(tramos)} tramos y {len(apoyos)} apoyos reales.")
    # Guardar los datos finales
    print(f"📐 Dimensiones viga: b = {dimensiones['b']*100:.0f} cm, h = {dimensiones['h']*100:.1f} cm")
    print(f"🧱 Hormigón: fc = {fc} MPa, Ec = {Ec:.1f} MPa")
    print(f"🧮 Inercia I = {I:.6f} m⁴, Rigidez EI = {EI:.2f} kN·m²")

   # 1. Obtener la viga desde vigas_info (¡es tu base de datos completa ahora!)
    viga = vigas_info[nombre_viga]

    # 1.1 Obtener los apoyos: si no existen, los traemos desde reacciones y los guardamos
    if "apoyos" not in viga:
        apoyos = reacciones[nivel]["vigas"][nombre_viga]["apoyos"]
        viga["apoyos"] = apoyos
    else:
        apoyos = viga["apoyos"]

    print("\n-- Apoyos iniciales --")
    for k, v_apoyo in apoyos.items():
        print(f"{k}: {v_apoyo}")

    # 1.5 Asignar apoyos a los tramos dentro de la misma viga
    asignar_apoyos_a_tramos(viga["tramos"], apoyos)

    print("\n-- Tramos con apoyos asignados --")
    for tramo in viga["tramos"]:
        print(tramo)

    # (Opcional) Guardar por si hiciste asignaciones nuevas
    guardar_json(vigas_info, RUTAS["vigas_info"])

    # 2. Las cargas ya están en viga["cargas_por_tramo"]
    # (Si hace falta convertir cargas complejas, hacerlo antes de este bloque)

    # 2.5 Clasificación de apoyos y tramos para decidir el método
    tipo_apoyo_topologia, tipo_tramo = clasificar_apoyos_y_tramos(apoyos)
    print("\n-- Tipo de apoyos según topología --")
    for k, v in tipo_apoyo_topologia.items():
        print(f"{k}: {v}")

    print("\n-- Tipo de tramos --")
    for k, v in tipo_tramo.items():
        print(f"{k}: {v}")

    cross_necesario = any(t == "continuo" for t in tipo_tramo.values())
    print(f"\n¿Método cross necesario? {cross_necesario}")

    # 2.6 Etiquetado de tipo de apoyo: "empotramiento" o "simple"
    etiquetar_apoyos(apoyos, viga["tramos"])  # Actualiza 'tipo_apoyo' in-place
    print("\n-- Apoyos etiquetados --")
    for k, v in apoyos.items():
        print(f"{k}: {v}")

    viga["apoyos"] = apoyos  # Actualizar en viga por si se necesita luego

    # Opcional: limpiar datos auxiliares que no se usarán más
    for ap in apoyos.values():
        ap.pop("tipo_apoyo_topologia", None)

    # 2.7 Generar estructuras auxiliares para método_cross
    tramo_a_apoyos = mapa_tramo_a_apoyos(apoyos)
    print("\n-- Mapa tramo a apoyos --")
    for tramo, apoyos_tramo in tramo_a_apoyos.items():
        print(f"{tramo}: {apoyos_tramo}")

    # Recalcular clasificación (por si cambió algo)
    tipo_apoyo, tipo_tramo = clasificar_apoyos_y_tramos(apoyos)

    # 3. Elegir y ejecutar el método de análisis estructural
    # 🔄 Método de análisis estructural
    if cross_necesario:
        print("\nEjecutando método CROSS...")
        momentos_nodos, reacciones_calc, momentos_tramos = metodo_cross(viga, tramo_a_apoyos, tipo_apoyo, tipo_tramo)
    else:
        print("\nEjecutando método DIRECTO...")
        momentos_nodos, reacciones_calc, momentos_tramos = metodo_directo(viga)

    # 🛡️ Asegurar que tramos sea dict ANTES de exportar resultados
    if isinstance(viga["tramos"], list):
        viga["tramos"] = { tramo["id"]: tramo for tramo in viga["tramos"] }

    # 🔢 Resultados de cálculo
    resultados_calculo = {}
    for apoyo_id, R in reacciones_calc.items():
        M = momentos_nodos.get(apoyo_id, 0)
        R_redondeadas = {lado: round(valor, 3) for lado, valor in R.items()} if isinstance(R, dict) else {"total": round(R, 3)}
        M_redondeado = {lado: round(valor, 3) for lado, valor in M.items()} if isinstance(M, dict) else round(M, 3)
        resultados_calculo[apoyo_id] = {"momento": M_redondeado, "reacciones": R_redondeadas}

    viga["resultados_calculo"] = resultados_calculo
    viga["momentos_tramo"] = momentos_tramos

    # 🔄 Actualizar momentos_tramos con datos gráficos
    for tramo_id, info in momentos_tramos.items():
        datos_graf = info.get("datos_graficos", {})
        momentos_completos = datos_graf.get("momentos", [])
        if momentos_completos:
            info["momentos"] = momentos_completos

    # 📊 Diagramas gráficos y versión reducida
    diagramas_graficos = {
        "nombre_viga": nombre_viga,
        "momentos_tramo": {
            tramo_id: {
                "momento_tramo": info.get("momento_tramo"),
                "x_momento_tramo": info.get("x_momento_tramo"),
                "posiciones_cero": info.get("posiciones_cero"),
                "datos_graficos": info.get("datos_graficos")
            }
            for tramo_id, info in momentos_tramos.items()
        }
    }
    momentos_tramos_sin_graficos = {
        tramo_id: {
            "momento_tramo": info.get("momento_tramo"),
            "x_momento_tramo": info.get("x_momento_tramo"),
            "posiciones_cero": info.get("posiciones_cero")
        }
        for tramo_id, info in diagramas_graficos["momentos_tramo"].items()
    }
    guardar_json(diagramas_graficos, RUTAS["diagramas_graficos"])

    for tramo_id, tramo_info in diagramas_graficos["momentos_tramo"].items():
        datos_graf = tramo_info.get("datos_graficos", {})

        # 🔹 Momento máximo y su posición
        momento_max = tramo_info.get("momento_tramo")
        x_max = tramo_info.get("x_momento_tramo")
        if momento_max is not None and x_max is not None:
            datos_graf["momento_tramo"] = momento_max
            datos_graf["x_momento_tramo"] = x_max

        # 🔹 Puntos de inflexión
        posiciones_cero = tramo_info.get("posiciones_cero", [])
        datos_graf["posiciones_cero"] = posiciones_cero

        # 🔹 Reacciones si están disponibles
        reacciones = reacciones_calc.get(tramo_id)
        if reacciones:
            datos_graf["reacciones"] = {
                "izquierda": reacciones.get("izquierda", reacciones.get("total", 0)),
                "derecha": reacciones.get("derecha", reacciones.get("total", 0))
            }
    lista_de_tramos = [
        tramo_info["datos_graficos"]
        for tramo_info in diagramas_graficos["momentos_tramo"].values()
        if tramo_info.get("datos_graficos")
    ]
    graficar_diagrama_global(lista_de_tramos, titulo=f"Diagrama Global - {nombre_viga}", mostrar=True, guardar=True)

    # 🧮 Cálculo de armaduras
    dimensiones = viga["dimensiones"]
    prop = viga["propiedades_calculo"]
    fy = prop["fy"]
    fc = prop["fc"]
    b = dimensiones["b"]
    h_util = dimensiones["h"]
    
    armaduras_finales = calcular_armadura_viga(momentos_tramos, b, h_util, fc, fy, materiales, viga["tramos"])
    viga["armaduras_seleccionadas"] = armaduras_finales

    # 🧩 Distribución de armaduras por tramo
    for tramo_id, armadura in armaduras_finales.items():
        if tramo_id in viga["tramos"]:
            viga["tramos"][tramo_id]["armadura_calculada"] = armadura
        else:
            print(f"⚠️ Tramo {tramo_id} no encontrado en viga['tramos']")
    # — Aquí entraría el cálculo de cortante y torsión y generación de estribo
    # Cálculo de armadura de corte con datos gráficos
    armadura_corte_por_tramo = {}
    for tramo_id, info in diagramas_graficos["momentos_tramo"].items():
        datos_graf = info.get("datos_graficos", {})
        if datos_graf:
            arm_corte, pos_corte = calcular_armadura_corte_por_tramo(datos_graf, b, h_util, fy, fc)
            armadura_corte_por_tramo[tramo_id] = {"armadura_corte": arm_corte, "posicion_max_corte": pos_corte}
        else:
            armadura_corte_por_tramo[tramo_id] = {"armadura_corte": None, "posicion_max_corte": None}

    viga["armadura_corte"] = armadura_corte_por_tramo

    # Distribuir armadura de corte por tramo si querés
    for tramo_id, arm_corte in armadura_corte_por_tramo.items():
        if tramo_id in viga["tramos"]:
            viga["tramos"][tramo_id]["armadura_corte_calculada"] = arm_corte
        else:
            print(f"⚠️ Tramo {tramo_id} no encontrado en viga['tramos']")

    # 📦 Armado de info_viga_completa (DESPUÉS de asignar armadura_calculada)
    info_viga_completa = {
        "nombre_viga": nombre_viga,
        "nivel": nivel,
        "dimensiones": viga.get("dimensiones", {}),
        "materiales": viga.get("materiales", {}),
        "propiedades_calculo": viga.get("propiedades_calculo", {}),
        "tramos": viga.get("tramos", {}),  # ✅ armaduras ya insertadas por tramo
        "apoyos": viga.get("apoyos", {}),
        "cargas_por_tramo": viga.get("cargas_por_tramo", {}),
        "resultados_calculo": viga.get("resultados_calculo", {}),
        "momentos_tramo": momentos_tramos_sin_graficos
    }
    # 💡 Detectar si la viga es de un solo tramo
    es_viga_corta = len(info_viga_completa.get("tramos", {})) == 1
    nivel = info_viga_completa.get("nivel")

    # ✅ Guardado de reacciones/momentos en archivo dedicado
    reacciones_resumidas = {}
    for apoyo, datos_apoyo in info_viga_completa.get("apoyos", {}).items():
        resultados = info_viga_completa.get("resultados_calculo", {}).get(apoyo, {})
        momento = resultados.get("momento", {})
        reacciones = resultados.get("reacciones", {})

        # 🧱 Ajuste si es viga corta con reacción "total"
        if es_viga_corta and isinstance(reacciones, dict) and "total" in reacciones and ("izq" not in reacciones or "der" not in reacciones):
            print(f"⚠️ Viga {nombre_viga} de un solo tramo — distribuyendo 'total' en apoyo {apoyo}.")
            total = reacciones["total"]
            reacciones["izq"] = round(total / 2, 3)
            reacciones["der"] = round(total / 2, 3)

        # 🔍 Validación del momento
        if not isinstance(momento, dict):
            print(f"⚠️ Momento en {apoyo} no es dict — valor recibido: {momento}")
            momento_resumido = {
                "izq": round(momento, 3),
                "der": 0.0
            }
        else:
            momento_resumido = {
                "izq": round(momento.get("izq", 0), 3),
                "der": round(momento.get("der", 0), 3)
            }
        # 🔍 Validación de reacciones
        if not isinstance(reacciones, dict):
            print(f"⚠️ Reacciones en {apoyo} no son dict — valor recibido: {reacciones}")
            reac_total = 0.0
        else:
            reac_total = round(reacciones.get("izq", 0) + reacciones.get("der", 0), 3)

        # 🧱 Adaptar a {"valor": ..., "unidad": "kN"}
        reacciones_resumidas[apoyo] = {
            "reaccion_total_kN": {
                "valor": reac_total,
                "unidad": "kN"
            },
            "momento_kNm": momento_resumido
        }
    # 💾 Guardado
    reacciones_actual = cargar_json(RUTAS["reacciones"]) or {}
    nivel_data = reacciones_actual.setdefault(nivel, {})
    vigas_data = nivel_data.setdefault("vigas", {})
    vigas_data[nombre_viga] = {
        "tipo_carga": "puntual",
        "reacciones": reacciones_resumidas
    }
    guardar_json(reacciones_actual, RUTAS["reacciones"])
    #print(f"✅ Reacciones guardadas para {nombre_viga} en nivel {nivel}")
    vigas_info = { nombre_viga: info_viga_completa }  # No cargar lo viejo, solo la nueva info
    guardar_json(vigas_info, RUTAS["vigas_info"])
    #print(f"👷‍♂️ Armaduras y doblados calculados y exportados para {nombre_viga}")

    # 8. Asegurás que las carpetas de salida existan
    os.makedirs(RUTAS["salidas_dxf"], exist_ok=True)
    os.makedirs(RUTAS["salidas_pdf"], exist_ok=True)
    os.makedirs(RUTAS["memoria_dir"], exist_ok=True)

    # 9. Definís rutas de salida para DXF, PDF y Memoria
    ruta_salida_dxf = os.path.join(RUTAS["salidas_dxf"], f"{nombre_viga}_armaduras.dxf")
    ruta_salida_pdf = os.path.join(RUTAS["salidas_pdf"], f"{nombre_viga}_armaduras.pdf")
    ruta_memoria_pdf = os.path.join(RUTAS["memoria_dir"], f"memoria_{nombre_viga}.pdf")  

# ---------9.1. Generás esquema doblado
    # 🔧 Validar armaduras por tramo antes del esquema
    for tramo_id, datos_tramo in info_viga_completa.get("tramos", {}).items():
        arm_calculada = datos_tramo.get("armadura_calculada", {})
        corte = datos_tramo.get("armadura_corte_calculada", {})
        hay_barras = any(
            arm_calculada.get(zona, [])
            for zona in ["barras_inferior", "barras_superior_izq", "barras_superior_der"]
        )
        hay_corte = bool(corte)
        datos_tramo["armadura_valida"] = hay_barras or hay_corte  # Solo eso alcanza

    # 📌 Insertar nombres de apoyo en tramos
    for nombre_apoyo, datos_apoyo in info_viga_completa.get("apoyos", {}).items():
        tramo_izq = datos_apoyo.get("izq")
        tramo_der = datos_apoyo.get("der")

        if tramo_izq in info_viga_completa["tramos"]:
            info_viga_completa["tramos"][tramo_izq]["apoyo_der"] = nombre_apoyo
        if tramo_der in info_viga_completa["tramos"]:
            info_viga_completa["tramos"][tramo_der]["apoyo_izq"] = nombre_apoyo
    
    # 🧠 Definir si el tramo tiene armadura inferior central
    for tramo_id, tramo in info_viga_completa["tramos"].items():
        tiene_apoyo_izq = bool(tramo.get("apoyo_izq"))
        tiene_apoyo_der = bool(tramo.get("apoyo_der"))
        tramo["inferior_es_central"] = tiene_apoyo_izq and tiene_apoyo_der
        print(f"🧠 {tramo_id}: inferior_es_central = {tramo['inferior_es_central']}")


    print("\n✅ Apoyos insertados en tramos:")
    for tramo_id, tramo in info_viga_completa["tramos"].items():
        print(f"🔸 {tramo_id} → apoyo_izq: {tramo.get('apoyo_izq')} | apoyo_der: {tramo.get('apoyo_der')}")

    # ✅ Patch de saneamiento de zonas
    normalizar_armaduras_por_tramo(info_viga_completa)
    # 🧪 Inspección rápida de zonas normalizadas
    for tramo_id, tramo in info_viga_completa["tramos"].items():
        zonas = list(tramo.get("armadura_calculada", {}).keys())
        print(f"🔍 Tramo {tramo_id}: zonas normalizadas = {zonas}")

    # 📐 Generás el esquema doblado visualmente
    esquema_doblado = generar_esquema_doblado(info_viga_completa)

    # 📏 Calculás la longitud total desde los puntos de doblado reales
    extremos = []
    for tramo in esquema_doblado.values():
        extremos += tramo.get("puntos_doblado", [])
    info_viga_completa["dimensiones"]["longitud_total"] = (
        round(max(extremos) - min(extremos), 3) if extremos else 0.0
    )
    vigas_info = {nombre_viga: info_viga_completa}
    guardar_json(vigas_info, RUTAS["vigas_info"])

    # 📦 9.2 Cómputo de materiales desde info_viga
    comp = guardar_computo_desde_doblado(
        nombre_viga,
        esquema_doblado,
        info_viga_completa,
        materiales,
        informativos
    )
    # 📥 Leer informativos existentes
    informativos_actual = cargar_json(RUTAS["informacion"]) or {}
    # 📦 Actualizar solo el nodo de cómputo 3.10
    informativos_actual.setdefault(nivel, {}) \
                    .setdefault("subcategorias", {}) \
                    .setdefault("3.10", {}) \
                    .setdefault("computo", {})[nombre_viga] = comp
    # 💾 Guardar sin romper nada
    guardar_json(informativos_actual, RUTAS["informacion"])

    # 9.3. Visualización para control técnico
    print_esquema_debug(esquema_doblado)
    # 9.4. Generás despiece a partir del esquema
    despiece = generar_despiece_desde_esquema(esquema_doblado)
    #print("Despice completo:", despiece)
    lista_barras = construir_lista_barras_para_pdf(despiece)
    #print("📦 Lista de barras para PDF:", lista_barras)


    # 🔁 Completamos cada barra con 'desde' y 'hasta'
    # Mejor sacar dimensiones directo de la fuente que siempre debe tenerlas completas
    dimensiones = info_viga_completa.get("dimensiones", {})
    dimensiones.setdefault("recubrimiento_vertical_superior", 0.02)
    dimensiones.setdefault("recubrimiento_vertical_inferior", 0.03)
    dimensiones.setdefault("recubrimiento_lateral", 0.02)
    dimensiones["apoyos"] = coordenadas_apoyos_desde_tramos(vigas_info[nombre_viga]["tramos"])

    # Validar que dimensiones tenga todo lo necesario
    faltantes = [k for k in ["b", "h", "recubrimiento_vertical_superior", "recubrimiento_vertical_inferior", "recubrimiento_lateral"] if k not in dimensiones]
    if faltantes:
        print(f"⚠️ Dimensiones incompletas para {nombre_viga}. Faltan: {faltantes}")
        print(f"📦 Recibido: {dimensiones}")

    # 9.5. Exportás archivos DXF y PDF con el esquema ya completo
    puntos_inflexion = []
    for tramo_id, datos in esquema_doblado.items():
        puntos_inflexion.extend(datos.get("puntos_doblado", []))
    dimensiones["puntos_inflexion"] = puntos_inflexion
     
    exportar_dxf(despiece, esquema_doblado, nombre_viga, dimensiones, ruta_salida_dxf)
    print(f"\n📦 Exportando archivos para viga: {nombre_viga}")
    print(f"🧱 Tramos en esquema_doblado: {list(esquema_doblado.keys())}")

    for tramo_id, tramo in esquema_doblado.items():
        tipo = tramo.get("tipo", "")
        apoyo_izq = tramo.get("apoyo_izq")
        apoyo_der = tramo.get("apoyo_der")

        izq_estado = "✅" if apoyo_izq else "❌"
        der_estado = "✅" if apoyo_der else "❌"

        print(f"🔸 Tramo {tramo_id}: tipo={tipo}")
        print(f"   ↪ Apoyo izq: {apoyo_izq} {izq_estado} | Apoyo der: {apoyo_der} {der_estado}")
    
    print(f"📐 Dimensiones: b={dimensiones.get('b')}, h={dimensiones.get('h')}, longitud_total={dimensiones.get('longitud_total')}")
    print(f"📌 Apoyos (coordenadas): {dimensiones.get('apoyos')}")

    # 👀 Inspección rápida de la estructura
    print(f"📊 Total de barras para PDF: {len(lista_barras)}")
    print("🔸 Ejemplo barra:", lista_barras[0] if lista_barras else "⚠️ No hay barras")

    # 📄 Generás el PDF directamente con estructura ya consolidada
    generar_pdf_esquema(esquema_doblado, nombre_viga, dimensiones, ruta_salida_pdf)

    #ruta_memoria_pdf = os.path.join(RUTAS["memoria_dir"], f"memoria_{nombre_viga}.pdf")
    #ruta_planilla_excel = os.path.join(RUTAS["salidas_planillas"], "planilla_armaduras.xlsx")
    #guardar_memoria_pdf(vigas_info[nombre_viga], ruta_memoria_pdf)
    #print(f"📄 Memoria técnica guardada en: {ruta_memoria_pdf}")

    with open(RUTAS["vigas_info"], "r", encoding="utf-8") as f:
        vigas_info = json.load(f)
    viga_info = vigas_info[nombre_viga]

    
    #mapa_claves = generar_mapa_claves(estructura_columnas)
    #planilla_datos = construir_filas_planilla(viga_info, estructura_columnas, mapa_claves)
    #guardar_planilla_excel(planilla_datos, ruta_planilla_excel, estructura_columnas)
    #print(f"📊 Planilla técnica actualizada en: {ruta_planilla_excel}")


if __name__ == "__main__":
    main()
