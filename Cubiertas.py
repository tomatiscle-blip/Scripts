import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from rutas import RUTA_CARGAS, RUTA_CONVERSIONES, RUTA_PERFILES, RUTA_INFORMACION, RUTA_REACCIONES,RUTA_MEMORIA_CALCULO, RUTA_MEMORIA_DIR

import json
import math 
import numpy as np

# ✅ Función para cargar un archivo JSON
def cargar_json(ruta):
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as archivo:
            return json.load(archivo)
    return {}

def administrar_cubiertas(ruta_info, ruta_reacciones):
    informacion_obra = cargar_json(ruta_info)
    reacciones = cargar_json(ruta_reacciones)

    # Asegurar que la categoría 6 existe y está bien inicializada
    if "6" not in informacion_obra or not isinstance(informacion_obra["6"], dict):
        informacion_obra["6"] = {
            "descripcion": "Cubiertas",
            "unidad": "m2",
            "seleccion_usuario": "",
            "subcategorias": {
                "6.01": {"nombre": "Chapa N25 + correas", "computo": {}},
                "6.02": {"nombre": "Chapa N25 color + correas", "computo": {}},
                "6.05": {"nombre": "Tejas francesas + madera", "computo": {}}
            }
        }

    if "subcategorias" not in informacion_obra["6"]:
        informacion_obra["6"]["subcategorias"] = {}

    subcategorias = informacion_obra["6"]["subcategorias"]

    print("\n🔧 Subcategorías disponibles en categoría 6:")
    for clave, datos in subcategorias.items():
        print(f"{clave}: {datos['nombre']}")

    subcat = input("👉 Ingresá el código de subcategoría (ej. 6.01): ").strip()
    informacion_obra["6"]["seleccion_usuario"] = subcat

    if subcat not in subcategorias:
        print(f"⚠ La subcategoría {subcat} no existe. Se creará nueva entrada.")
        subcategorias[subcat] = {"nombre": "Nueva subcategoría", "computo": {}}

    subcategoria = subcategorias[subcat]

    print("\n📌 Niveles disponibles:")
    for nivel in reacciones.keys():
        print(f"✔ {nivel}")
    nivel = input("🔧 Ingrese el nivel del techo (ej. PB, 1P): ").strip()

    if nivel not in reacciones:
        reacciones[nivel] = {"cubiertas": {}}

    cubiertas_nivel = reacciones[nivel].setdefault("cubiertas", {})

    # Filtrar techos del nivel
    techos_nivel = {
        k: v for k, v in cubiertas_nivel.items() if v.get("categoria") == "cubierta"
    }

    accion = "ninguna"
    nombre_techo = None

    if techos_nivel:
        print("\n🔍 Techos registrados en este nivel:")
        for idx, techo in enumerate(techos_nivel, start=1):
            print(f"{idx}. {techo}")

        usar_existente = input("❓ ¿Querés usar un techo existente? (Sí/No): ").strip().lower()
        if usar_existente in ["sí", "si", "s"]:
            indice = int(input("🔧 Ingrese el número del techo: ")) - 1
            nombre_techo = list(techos_nivel.keys())[indice]
            accion = input("🔧 ¿Renombrar, Eliminar o Continuar? ").strip().lower()

            if accion == "renombrar":
                nuevo_nombre = input("📝 Nuevo nombre para el techo: ").strip()
                cubiertas_nivel[nuevo_nombre] = cubiertas_nivel.pop(nombre_techo)
                if "computo" not in subcategoria:
                    subcategoria["computo"] = {}
                if nombre_techo in subcategoria["computo"]:
                    subcategoria["computo"][nuevo_nombre] = subcategoria["computo"].pop(nombre_techo)
                nombre_techo = nuevo_nombre
                print(f"✅ Renombrado como '{nombre_techo}'.")

            elif accion == "eliminar":
                del cubiertas_nivel[nombre_techo]
                if "computo" in subcategoria:
                    subcategoria["computo"].pop(nombre_techo, None)
                print(f"❌ Techo '{nombre_techo}' eliminado correctamente.")
                nombre_techo = None

            elif accion == "continuar":
                print(f"✅ Continuando con el techo '{nombre_techo}'.")

            else:
                print("⚠ Acción no reconocida, se continuará con el techo seleccionado.")
                accion = "continuar"

        else:
            nombre_techo = input("🔧 Ingrese un nuevo nombre para el techo (Enter para automático): ").strip()
            if not nombre_techo:
                prefijo = f"T{nivel.replace('P','')}-"
                existentes = [k for k in cubiertas_nivel.keys() if k.startswith(prefijo)]
                indices = [int(n.split('-')[1]) for n in existentes if '-' in n]
                siguiente_num = max(indices, default=0) + 1
                nombre_techo = f"{prefijo}{siguiente_num}"
                print(f"⚡ Nombre automático asignado: {nombre_techo}")
            accion = "nuevo"
    else:
        nombre_techo = input("🔧 Ingrese el nombre del techo (Enter para automático): ").strip()
        if not nombre_techo:
            prefijo = f"T{nivel.replace('P','')}-"
            existentes = [k for k in cubiertas_nivel.keys() if k.startswith(prefijo)]
            indices = [int(n.split("-")[1]) for n in existentes if "-" in n]
            siguiente_num = max(indices, default=0) + 1
            nombre_techo = f"{prefijo}{siguiente_num}"
            print(f"⚡ Nombre automático asignado: {nombre_techo}")
        accion = "nuevo"

    if nombre_techo:
        cubiertas_nivel.setdefault(nombre_techo, {
            "categoria": "cubierta",
            "tipo_carga": "",
            "frecuencia_carga": 1.0,
            "reacciones": {}
        })
        if "computo" not in subcategoria:
            subcategoria["computo"] = {}

        subcategoria["computo"].setdefault(nombre_techo, {
            "m2": 0.0,
            "materiales": {}
        })
        print(f"✅ Techo '{nombre_techo}' registrado correctamente.")

    with open(ruta_info, "w", encoding="utf-8") as f:
        json.dump(informacion_obra, f, indent=4)
    with open(ruta_reacciones, "w", encoding="utf-8") as f:
        json.dump(reacciones, f, indent=4)

    print("\n📂 Cambios guardados con éxito.")

    return "6", subcat, subcategoria, nombre_techo, accion, informacion_obra
   
def seleccionar_material(categoria, opciones_techo):
    print(f"\n🔧 Selección de {categoria.capitalize()}:")
    materiales = opciones_techo[categoria]
    for idx, nombre in enumerate(materiales, 1):
        print(f"{idx}. {nombre.replace('_', ' ').capitalize()}")
    while True:
        try:
            seleccion = int(input(f"Elige una opción para {categoria}: ")) - 1
            if 0 <= seleccion < len(materiales):
                return materiales[seleccion]
            else:
                print("❌ Opción inválida. Intenta de nuevo.")
        except ValueError:
            print("❌ Ingresa un número válido.")

def calcular_carga_total(cargas_json, seleccionadas, combinacion="combinacion_1"):
    print("\n✅ Composición del techo")
    print("----------------------------------")

    carga_permanente = 0
    equivalencias = {"cubierta": "cubiertas", "cielorraso": "cielorrasos"}
    composicion = []

    for categoria_usuario, material_seleccionado in seleccionadas.items():
        categoria_real = equivalencias.get(categoria_usuario, None)
        if categoria_real and categoria_real in cargas_json["cargas_permanentes"]:
            peso = cargas_json["cargas_permanentes"][categoria_real].get(material_seleccionado, {}).get("peso_propio_kN_m2", 0)
            if peso > 0:
                print(f"✔ {categoria_real.capitalize()}: {material_seleccionado.replace('_', ' ').capitalize()} → {peso:.2f} kN/m²")
                composicion.append({
                    "categoria": categoria_real,
                    "material": material_seleccionado,
                    "peso_kN_m2": peso
                })
                carga_permanente += peso
            else:
                print(f"❌ ERROR: No se encontró el peso de '{material_seleccionado}' en '{categoria_real}'.")

    # 🔹 Sumar W global si es necesario (puede revisarse esto)
    peso_propio_total = sum(
        v.get("peso_propio_kN_m2", 0)
        for categoria in cargas_json["cargas_permanentes"].values()
        for v in categoria.values()
    )
    carga_permanente += peso_propio_total

    sobrecarga = cargas_json["sobrecargas_kN_m2"].get("cubierta_inaccesible", 1.0)
    factores = cargas_json["factores_carga"][combinacion]
    factor_viento = factores.get("W", 0)
    viento = factor_viento * cargas_json.get("viento_kN_m2", 0)

    carga_final = carga_permanente * factores["D"] + sobrecarga * factores["L"] + viento

    print("\n✅ Cálculo de cargas en cabios")
    print("----------------------------------")
    print(f"✔ Carga permanente: {carga_permanente:.2f} kN/m²")
    print(f"✔ Sobrecarga aplicada: {sobrecarga:.2f} kN/m²")
    print(f"✔ Carga por viento: {viento:.2f} kN/m²")
    print(f"✔ Carga final calculada: {carga_final:.2f} kN/m²")
    print("✔ Factores de carga seleccionados:", factores)

    # 🧠 Diccionario para guardar en memoria
    resumen_cargas = {
        "composicion": composicion,
        "factores_de_carga": factores,
        "sobrecarga_kN_m2": sobrecarga,
        "viento_kN_m2": viento,
        "carga_permanente_kN_m2": round(carga_permanente, 2),
        "carga_final_kN_m2": round(carga_final, 2)
    }

    return carga_final, resumen_cargas

def configurar_apoyos():
    print("\n🔧 Configuración de apoyos intermedios")
    print("----------------------------------")

    while True:
        try:
            cantidad_apoyos = int(input("Ingrese la cantidad de apoyos intermedios: "))
            if cantidad_apoyos < 0:
                print("❌ Error: La cantidad de apoyos no puede ser negativa.")
            else:
                break
        except ValueError:
            print("❌ Error: Por favor ingrese un número entero válido.")

    apoyos = []
    if cantidad_apoyos > 0:
        print("\n📌 Ingrese la posición de cada apoyo intermedio (metros desde el inicio):")
        for i in range(cantidad_apoyos):
            while True:
                try:
                    posicion = float(input(f"Posición del apoyo {i + 1} respecto a Lc: "))
                    apoyos.append(posicion)
                    break
                except ValueError:
                    print("❌ Error: Ingrese un valor numérico válido.")

    return cantidad_apoyos, apoyos

def ingresar_datos_techo():
    print("\n🔧 Ingreso de dimensiones del techo")
    print("----------------------------------")

    while True:
        try:
            Lc = float(input("Ingrese la luz de cálculo del techo (m): "))
            largo_chapa = float(input("Ingrese el largo de la chapa (m): "))
            inclinacion = float(input("Ingrese la inclinación del techo (grados): "))
            separacion_cabios = float(input("Ingrese la separación entre cabios (m): "))
            break
        except ValueError:
            print("❌ Error: Por favor ingrese valores numéricos válidos.")

    # Aquí llamamos a la función configurar_apoyos para obtener esos datos
    cantidad_apoyos, apoyos = configurar_apoyos()
     # --- ACÁ COLOCAMOS LOS CÁLCULOS CON LOS DATOS INGRESADOS ---
    inclinacion_rad = math.radians(inclinacion)
    largo_real = largo_chapa / math.cos(inclinacion_rad)

    cantidad_chapas = int(math.ceil(Lc / 1))  # si la chapa mide 1m de ancho
    cantidad_cabios = int(math.ceil(largo_real / separacion_cabios)) + 1
    metros_lineales_cabios = cantidad_cabios * largo_real
    # -------------------------------------------------------------
    datos_techo = {
        "Lc": Lc,
        "largo_chapa": largo_chapa,
        "inclinacion": inclinacion,
        "frecuencia_carga": separacion_cabios,
        "cantidad_apoyos": cantidad_apoyos,
        "posiciones_apoyos": apoyos,
        # Agregamos los datos calculados
        "largo_real": round(largo_real, 2),
        "cantidad_chapas": cantidad_chapas,
        "cantidad_cabios": cantidad_cabios,
        "metros_lineales_cabios": round(metros_lineales_cabios, 2)
    }

    print("\n✅ Datos del techo registrados correctamente:")
    print(f"✔ Luz de cálculo (Lc): {datos_techo['Lc']} m")
    print(f"✔ Largo de la chapa: {datos_techo['largo_chapa']} m")
    print(f"✔ Inclinación: {datos_techo['inclinacion']}°")
    print(f"✔ Frecuencia de carga: {datos_techo['frecuencia_carga']} m")
    print(f"✔ Apoyos intermedios: {datos_techo['cantidad_apoyos']}")
    if cantidad_apoyos > 0:
        print(f"✔ Posiciones de apoyos respecto a Lc: {datos_techo['posiciones_apoyos']}")
    print(f"✔ Largo real (con pendiente): {datos_techo['largo_real']} m")
    print(f"✔ Cantidad de chapas: {datos_techo['cantidad_chapas']}")
    print(f"✔ Cantidad de cabios: {datos_techo['cantidad_cabios']}")
    print(f"✔ Metros lineales de cabios: {datos_techo['metros_lineales_cabios']} m")

    return datos_techo

def guardar_datos_techo_en_json_filtrado(informacion_obra, categoria, subcategoria, nombre_techo, datos_techo, materiales, ruta_json):

    # Extraer datos necesarios para cálculo
    Lc = datos_techo.get("Lc", 0.0)
    largo_real = datos_techo.get("largo_real", 0.0)
    frecuencia_carga = datos_techo.get("frecuencia_carga", 1.0)

    # Calcular valores
    m2 = round(Lc * largo_real, 2)
    cantidad_chapas = int(math.ceil(Lc / 1))  # ancho chapa fijo 1m
    largo_chapa = round(largo_real, 2)
    cantidad_perfil = int(math.ceil(largo_real / frecuencia_carga)) + 1
    ml_perfil = round(cantidad_perfil * Lc, 2)
    tipo_perfil = ""  # queda vacío para luego calcularlo

    # Crear materiales solo con lo que se desea guardar
    materiales_filtrados = {
        "cantidad_chapas": cantidad_chapas,
        "largo_chapa": largo_chapa,
        "cantidad_perfil": cantidad_perfil,
        "ml_perfil": ml_perfil,
        "tipo_perfil": tipo_perfil
    }

    # Crear jerarquía si no existe
    if categoria not in informacion_obra:
        informacion_obra[categoria] = {"subcategorias": {}}
    if subcategoria not in informacion_obra[categoria]["subcategorias"]:
        informacion_obra[categoria]["subcategorias"][subcategoria] = {
            "nombre": "",
            "computo": {}
        }
    if "computo" not in informacion_obra[categoria]["subcategorias"][subcategoria]:
        informacion_obra[categoria]["subcategorias"][subcategoria]["computo"] = {}

    # Guardar o actualizar techo con m2 y solo materiales filtrados
    informacion_obra[categoria]["subcategorias"][subcategoria]["computo"][nombre_techo] = {
        "m2": m2,
        "materiales": materiales_filtrados
    }

    # Guardar en archivo JSON
    with open(ruta_json, "w", encoding="utf-8") as f:
        json.dump(informacion_obra, f, indent=4, ensure_ascii=False)

    print(f"\n✅ Datos filtrados del techo '{nombre_techo}' guardados correctamente en JSON.")

def calcular_cabio(datos_techo: dict, carga_final: float) -> dict:
    Lc = datos_techo["Lc"]
    q = carga_final  # en kN/m²
    cantidad_apoyos = datos_techo["cantidad_apoyos"]
    posiciones = datos_techo["posiciones_apoyos"]

    if cantidad_apoyos == 0:
        Mmax = (q * Lc ** 2) / 8  # Momento máximo
        R = (q * Lc) / 2          # Reacción en apoyos
        flecha = (5 * q * (Lc ** 4)) / (384 * 210000 * 8.333e-6)  # Ejemplo usando I y E constantes

        print("\n📐 Viga simple (un solo tramo)")
        print(f"✔ Longitud: {Lc:.2f} m")
        print(f"✔ Momento máximo: {Mmax:.2f} kNm")
        print(f"✔ Reacciones en apoyos: {R:.2f} kN (cada una)")
        print(f"✔ Flecha aproximada: {flecha:.2f} mm")

        return {
            "tipo": "simple",
            "longitudes_tramos": [Lc],
            "momentos_maximos": [round(Mmax, 2)],
            "reacciones_aprox": [round(R, 2), round(R, 2)],  # ✅ dos reacciones iguales
            "flecha_aprox_mm": round(flecha, 2),
            "tramos": [{
                "id": 1,
                "longitud": Lc,
                "momento_maximo": round(Mmax, 2),
                "reaccion": round(R, 2)
            }],
            "tramo_critico": {
                "id": 1,
                "longitud": Lc,
                "momento_maximo": round(Mmax, 2),
                "reaccion": round(R, 2)
            }
        }

    # Viga continua con múltiples tramos
    posiciones_ordenadas = [0] + sorted(posiciones) + [Lc]
    longitudes_tramos = [
        posiciones_ordenadas[i+1] - posiciones_ordenadas[i]
        for i in range(len(posiciones_ordenadas) - 1)
    ]

    print("\n📐 Viga continua con múltiples tramos")
    print(f"✔ Apoyos: {cantidad_apoyos}")
    print(f"✔ Posiciones de apoyos: {posiciones}")
    print(f"✔ Tramos calculados: {longitudes_tramos}")

    momentos = []
    reacciones = []
    for L in longitudes_tramos:
        M = (q * L ** 2) / 8
        R = (q * L) / 2
        momentos.append(round(M, 2))
        reacciones.append(round(R, 2))

    tramos = []
    for i, L in enumerate(longitudes_tramos, start=1):
        tramo = {
            "id": i,
            "longitud": L,
            "momento_maximo": momentos[i-1],
            "reaccion": reacciones[i-1]
        }
        tramos.append(tramo)

    tramo_critico = max(tramos, key=lambda t: t["longitud"])   

    return {
        "tipo": "continua",
        "longitudes_tramos": longitudes_tramos,
        "momentos_maximos": momentos,
        "reacciones_aprox": reacciones,
        "tramos": tramos,
        "tramo_critico": tramo_critico
    }

def seleccionar_perfil_metalico(tramo_max, perfiles, momento_max, carga_final):
    print("\n🔧 Selección de perfiles metálicos disponibles")

    perfiles_lista = list(perfiles.get("C", {}).values())

    if not perfiles_lista:
        print("❌ No hay perfiles metálicos en la categoría 'C'.")
        return []

    print(f"✔ Momento máximo usado en el cálculo: {momento_max:.2f} kN·m")
    print(f"✔ Carga distribuida usada en cálculo: {carga_final:.2f} kN/m")
    print(f"✔ Longitud del tramo: {tramo_max:.2f} m")

    # Conversión de unidades
    l_cm = tramo_max * 100  # Convertir metros a cm
    q_N_cm = carga_final * 100  # Convertir kN/m a N/cm
    E = 210000 * 10**4  # Módulo de elasticidad en N/cm²

    perfiles_aptos = []
    perfiles_descartados = []
    flecha_max_aceptada = l_cm / 350  # Flecha máxima admisible (en cm)

    for perfil in perfiles_lista:
        I = perfil["inercia_cm4"]
        flecha_cm = (5 * q_N_cm * l_cm**4) / (384 * E * I)

        if flecha_cm <= flecha_max_aceptada:
            perfiles_aptos.append((perfil["nombre"], flecha_cm))
        elif len(perfiles_descartados) < 2:
            perfiles_descartados.append((perfil["nombre"], flecha_cm))

    # Mostrar perfiles aptos
    if perfiles_aptos:
        perfiles_aptos = sorted(
            perfiles_aptos,
            key=lambda x: next(p["inercia_cm4"] for p in perfiles_lista if p["nombre"] == x[0])
        )[:3]  # opcional: los 3 más livianos

        print(f"\n✔ Perfiles que cumplen con la flecha ≤ {flecha_max_aceptada:.3f} cm:")
        for nombre, flecha in perfiles_aptos:
            print(f"  - {nombre} con flecha de {flecha:.3f} cm")
    else:
        print("❌ Ningún perfil cumple con la flecha requerida.")

    # Mostrar algunos descartados
    if perfiles_descartados:
        print(f"\n❌ Algunos perfiles descartados por flecha excesiva:")
        for nombre, flecha in perfiles_descartados:
            print(f"  - {nombre} con flecha de {flecha:.3f} cm (límite {flecha_max_aceptada:.3f} cm)")

    return perfiles_aptos

def elegir_perfil(perfiles_aptos):
    if not perfiles_aptos:
        print("❌ No hay perfiles aptos para seleccionar.")
        return None

    print("\n🔧 Selección del perfil metálico definitivo")
    print("----------------------------------")
    for idx, (nombre, flecha) in enumerate(perfiles_aptos, 1):
        print(f"{idx}. {nombre} → Flecha: {flecha:.3f} mm")

    while True:
        try:
            seleccion = int(input("\nElige un perfil por su número: ")) - 1
            if 0 <= seleccion < len(perfiles_aptos):
                perfil_seleccionado = perfiles_aptos[seleccion][0]
                print(f"\n✅ Has seleccionado: {perfil_seleccionado}")
                return perfil_seleccionado
            else:
                print("❌ Opción inválida. Intenta de nuevo.")
        except ValueError:
            print("❌ Ingresa un número válido.")

def guardar_tipo_perfil(perfil, nombre_techo, ruta_json_obra=RUTA_INFORMACION):
    import json

    # Abrir archivo principal
    with open(ruta_json_obra, "r", encoding="utf-8") as f:
        informacion = json.load(f)

    # Buscar el techo en categoría 6 subcategorías y actualizar 'tipo_perfil'
    for subcat in informacion.get("6", {}).get("subcategorias", {}).values():
        computo = subcat.get("computo", {})
        if nombre_techo in computo:
            if "materiales" in computo[nombre_techo]:
                computo[nombre_techo]["materiales"]["tipo_perfil"] = perfil
                break  # Termina al actualizar

    # Guardar de nuevo
    with open(ruta_json_obra, "w", encoding="utf-8") as f:
        json.dump(informacion, f, indent=4, ensure_ascii=False)

    print(f"📝 Perfil '{perfil}' guardado para el techo '{nombre_techo}' en el JSON principal.")

def actualizar_memoria_calculo(memoria, clave, datos):
    """
    Actualiza el diccionario memoria_calculo con la información de cada paso.
    
    Args:
        memoria (dict): Diccionario que guarda toda la memoria de cálculo.
        paso (str): Nombre de la etapa o paso (ej: 'cubierta', 'seleccion_materiales', etc.).
        datos (dict): Datos específicos que se quieren guardar en ese paso.
    """
    memoria[clave] = datos

def main():
    # Cargar Rutas
    cargas = cargar_json(RUTA_CARGAS)
    conversiones = cargar_json(RUTA_CONVERSIONES)
    perfiles_metalicos = cargar_json(RUTA_PERFILES)
    informacion_obra = cargar_json(RUTA_INFORMACION)
    reacciones_estructura = cargar_json(RUTA_REACCIONES)

    # Paso 1: Administrar cubiertas
    categoria, codigo_subcat, subcategoria_dict, nombre_techo, accion, informacion_obra = administrar_cubiertas(RUTA_INFORMACION, RUTA_REACCIONES)
    
    # Inicializar memoria
    memoria_calculo = {}

    # Guardar paso 1 en memoria usando la función
    actualizar_memoria_calculo(memoria_calculo, "cubierta", {
        "categoria": categoria,
        "codigo_subcategoria": codigo_subcat,
        "subcategoria": subcategoria_dict,
        "nombre_techo": nombre_techo,
        "accion": accion
    })
    
    # Verificación: ¿Se eliminó o no se seleccionó ningún techo?
    if accion == "eliminar":
        print("❌ Se eliminó el techo. No hay nada que guardar.")
        return
    if nombre_techo is None:
        print("❌ No se seleccionó un techo válido.")
        return

    # Paso 2: Seleccionar materiales
    opciones_techo = {
        "cubierta": list(cargas["cargas_permanentes"]["cubiertas"].keys()),
        "cielorraso": list(cargas["cargas_permanentes"]["cielorrasos"].keys()),
        "aislante": list(cargas["cargas_permanentes"].get("aislante", {}).keys())
    }
    seleccionados = {}
    for cat in opciones_techo:
        seleccionados[cat] = seleccionar_material(cat, opciones_techo)

    # Guardar selección en memoria
    actualizar_memoria_calculo(memoria_calculo, "seleccion_materiales", seleccionados)

    # Paso 3: Calcular carga total
    carga_total, resumen_cargas = calcular_carga_total(cargas, seleccionados, combinacion="combinacion_2")

    print(f"\n✅ Carga total del techo: {carga_total} kg/m²")

    # Guardar carga total en memoria
    actualizar_memoria_calculo(memoria_calculo, "carga_total", carga_total)

    # Paso 4: Definir dimensiones de techo y calcular m2
    datos_techo = ingresar_datos_techo()
    # Guardar en memoria
    actualizar_memoria_calculo(memoria_calculo, "datos_techo", datos_techo)

    # Paso 5: Guardar materiales filtrado del techo en JSON
    guardar_datos_techo_en_json_filtrado(
        informacion_obra,
        categoria,
        codigo_subcat,
        nombre_techo,
        datos_techo,
        seleccionados,   # <---- ESTE PARÁMETRO FALTABA
        RUTA_INFORMACION
    )
    print(f"\n📁 Los datos del techo '{nombre_techo}' fueron guardados correctamente.")

    # Paso 6: Cálculo estructural del cabio
    resultados_cabio = calcular_cabio(datos_techo, carga_total)
    perfiles = cargar_json(RUTA_PERFILES)
    print("📊 Resultados estructurales del cabio")
    print("-----------------------------------")

    for i, (long_tramo, momento, reaccion) in enumerate(zip(
        resultados_cabio["longitudes_tramos"], 
        resultados_cabio["momentos_maximos"], 
        resultados_cabio["reacciones_aprox"]), 1):
        print(f"🔹 Tramo {i}: {long_tramo:.2f} m")
        print(f"   - Momento máximo: {momento:.2f} kNm")
        print(f"   - Reacción aproximada en apoyo: {reaccion:.2f} kN")

    tramo_critico = resultados_cabio["tramo_critico"]
    print(f"\n👉 Tramo crítico seleccionado: {tramo_critico['id']} con longitud {tramo_critico['longitud']:.2f} m")
    # Guardar en memoria de cálculo
    actualizar_memoria_calculo(memoria_calculo, "calculo_cabio", {
        "longitudes_tramos": resultados_cabio["longitudes_tramos"],
        "momentos_maximos": resultados_cabio["momentos_maximos"],
        "reacciones_aprox": resultados_cabio["reacciones_aprox"],
        "tramo_critico": tramo_critico
    })

    # Paso 7: Seleccionar perfil metálico
    perfiles_aptos = seleccionar_perfil_metalico(
        tramo_max=tramo_critico["longitud"],
        perfiles=perfiles,
        momento_max=tramo_critico["momento_maximo"],
        carga_final=carga_total
    )
    
    if perfiles_aptos:
        perfil_elegido = elegir_perfil(perfiles_aptos)
        if perfil_elegido:
            print(f"\n✅ Perfil seleccionado para el tramo crítico: {perfil_elegido}")
            guardar_tipo_perfil(perfil_elegido, nombre_techo, ruta_json_obra=RUTA_INFORMACION)
            actualizar_memoria_calculo(memoria_calculo, "perfil_seleccionado", perfil_elegido)
        else:
            print("\n⚠️ No se seleccionó ningún perfil.")
    else:
        print("\n⚠️ No se encontraron perfiles aptos para el tramo crítico.")

    # Paso 8: Guardar reacciones estructurales
    nivel_techo = "1P"  # Reemplazar si corresponde con otro nivel
    if nivel_techo not in reacciones_estructura:
        reacciones_estructura[nivel_techo] = {"cubiertas": {}}
    if nombre_techo not in reacciones_estructura[nivel_techo]["cubiertas"]:
        reacciones_estructura[nivel_techo]["cubiertas"][nombre_techo] = {}

    # Determinar tipo de carga
    tipo_carga = "puntual" if carga_total < 100 else "repartida"

    # Obtener frecuencia si se ingresó antes
    frecuencia_carga = datos_techo.get("frecuencia_carga", None)

    # Armar diccionario de reacciones por apoyo
    reacciones_dict = {
        f"A{i+1}": {"valor": r, "unidad": "kN"}
        for i, r in enumerate(resultados_cabio["reacciones_aprox"])
    }

    # Guardar datos
    reacciones_estructura[nivel_techo]["cubiertas"][nombre_techo]["tipo_carga"] = tipo_carga
    reacciones_estructura[nivel_techo]["cubiertas"][nombre_techo]["frecuencia_carga"] = frecuencia_carga
    reacciones_estructura[nivel_techo]["cubiertas"][nombre_techo]["reacciones"] = reacciones_dict

    
    # Guardar en memoria de cálculo
    actualizar_memoria_calculo(memoria_calculo, "reacciones", {
        "nivel_techo": nivel_techo,
        "tipo_carga": tipo_carga,
        "frecuencia_carga": frecuencia_carga,
        "reacciones_por_apoyo": reacciones_dict
    }) 

    # Escribir en archivo JSON
    with open(RUTA_REACCIONES, "w", encoding="utf-8") as f:
        json.dump(reacciones_estructura, f, indent=4, ensure_ascii=False)

    print("✅ Reacciones guardadas en reacciones_estructura.json.")

    #import pprint
    #print("\n🧠 Memoria de cálculo final:")
    #pprint.pprint(memoria_calculo)
    
    # Guardar memoria de cálculo como JSON   
    nombre_techo = memoria_calculo["cubierta"]["nombre_techo"]
    ruta_json = os.path.join(RUTA_MEMORIA_DIR, f"memoria_{nombre_techo}.json")
    # Crear carpeta si no existe
    if not os.path.exists(RUTA_MEMORIA_DIR):
       os.makedirs(RUTA_MEMORIA_DIR)
    # Guardar archivo con nombre específico
    with open(ruta_json, "w", encoding="utf-8") as f:
        json.dump(memoria_calculo, f, indent=4, ensure_ascii=False)

    print(f"📝 Memoria de cálculo guardada en: {RUTA_MEMORIA_CALCULO}")


if __name__ == "__main__":
    main()

