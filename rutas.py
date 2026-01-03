import os

# Carpeta base del proyecto
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Carpeta principal de salidas (archivos generados)
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

# Subcarpetas
DXF_DIR       = os.path.join(OUTPUT_DIR, "dxf")
PDF_DIR       = os.path.join(OUTPUT_DIR, "pdf")
MEMORIA_DIR   = os.path.join(OUTPUT_DIR, "memorias")
PLANILLAS_DIR = os.path.join(OUTPUT_DIR, "planillas")
GRAFICOS_DIR  = os.path.join(OUTPUT_DIR, "graficos")
JSON_DIR      = os.path.join(OUTPUT_DIR, "json")

# Crear carpetas automáticamente si no existen
for carpeta in [OUTPUT_DIR, DXF_DIR, PDF_DIR, MEMORIA_DIR, PLANILLAS_DIR, GRAFICOS_DIR, JSON_DIR]:
    os.makedirs(carpeta, exist_ok=True)

# Diccionario centralizado de rutas
RUTAS = {
    # Archivos principales
    "dxf": os.path.join(DXF_DIR, "vigas.dxf"),
    "pdf_esquema": os.path.join(PDF_DIR, "esquema.pdf"),
    "pdf_memoria": os.path.join(MEMORIA_DIR, "memoria.pdf"),
    "excel": os.path.join(PLANILLAS_DIR, "planilla.xlsx"),

    # JSON
    "json": os.path.join(JSON_DIR, "datos.json"),
    "cargas": os.path.join(JSON_DIR, "cargas.json"),
    "reacciones": os.path.join(JSON_DIR, "reacciones.json"),
    "informacion": os.path.join(JSON_DIR, "informacion.json"),
    "cargas_vigas": os.path.join(JSON_DIR, "cargas_vigas.json"),
    "vigas_info": os.path.join(JSON_DIR, "vigas_info.json"),
    "perfiles_metalicos": os.path.join(JSON_DIR, "perfiles_metalicos.json"),
    "diagramas_graficos": os.path.join(JSON_DIR, "diagramas_graficos.json"),
    "materiales": os.path.join(JSON_DIR, "materiales.json"),
    "conversiones": os.path.join(JSON_DIR, "conversiones.json"),  # ← agregado

    # Opcionales / control
    "resultados": os.path.join(JSON_DIR, "resultados.json"),
    "errores": os.path.join(JSON_DIR, "errores.json"),

    # Carpetas (para loops, guardados dinámicos, etc.)
    "graficos_dir": GRAFICOS_DIR,
    "graficos": GRAFICOS_DIR,
    "dxf_dir": DXF_DIR,
    "salidas_dxf": DXF_DIR,
    "pdf_dir": PDF_DIR,
    "salidas_pdf": PDF_DIR,
    "planillas_dir": PLANILLAS_DIR,
    "salidas_planillas": PLANILLAS_DIR,
    "memoria_dir": MEMORIA_DIR,
}

# Aliases para compatibilidad con scripts antiguos
RUTA_CARGAS          = RUTAS["cargas"]
RUTA_CONVERSIONES    = RUTAS["conversiones"]
RUTA_PERFILES        = RUTAS["perfiles_metalicos"]
RUTA_INFORMACION     = RUTAS["informacion"]
RUTA_REACCIONES      = RUTAS["reacciones"]
RUTA_MEMORIA_CALCULO = RUTAS["memoria_dir"]
RUTA_MEMORIA_DIR     = RUTAS["memoria_dir"]


