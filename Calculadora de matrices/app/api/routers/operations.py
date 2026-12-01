import math

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.models.models import MorphParams
from app.repositories.matrix_repo import matrix_db
from app.services import matrix_service

router = APIRouter(prefix="/operaciones", tags=["Operaciones"])


@router.post("/sumar")
def sumar_matrices(id1: int, id2: int):
    m1 = matrix_db.obtener(id1)
    m2 = matrix_db.obtener(id2)

    if not m1 or not m2:
        raise HTTPException(404, "Una o ambas matrices no fueron encontradas")

    try:
        return {"resultado": matrix_service.sumar(m1["datos"], m2["datos"])}
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@router.post("/multiplicar")
def multiplicar_matrices(id1: int, id2: int):
    m1 = matrix_db.obtener(id1)
    m2 = matrix_db.obtener(id2)

    if not m1 or not m2:
        raise HTTPException(404, "Una o ambas matrices no fueron encontradas")

    try:
        return {"resultado": matrix_service.multiplicar(m1["datos"], m2["datos"])}
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


class MatrizSecuencia(BaseModel):
    matrices: list[list[list[float]]]


@router.post("/multiplicar-secuencia")
def multiplicar_secuencia(payload: MatrizSecuencia):
    """Multiplica una secuencia de matrices al vuelo (sin usar la base de datos)."""
    if not payload.matrices or len(payload.matrices) < 2:
        raise HTTPException(400, "Debe enviar al menos 2 matrices")

    try:
        resultado = payload.matrices[0]
        for matriz in payload.matrices[1:]:
            resultado = matrix_service.multiplicar(resultado, matriz)
        return {"resultado": resultado}
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


class TransformParams(BaseModel):
    tx: float = Field(0.0, allow_inf_nan=False)
    ty: float = Field(0.0, allow_inf_nan=False)
    tz: float = Field(0.0, allow_inf_nan=False)
    rx: float = Field(0.0, allow_inf_nan=False)
    ry: float = Field(0.0, allow_inf_nan=False)
    rz: float = Field(0.0, allow_inf_nan=False)


@router.post("/transformaciones/matriz")
@router.post("/transformacion-3d")
def transformacion_3d(params: TransformParams):
    """Genera matrices 4x4 (Traslación * Rotación Z-Y-X) y las multiplica."""
    rad_x, rad_y, rad_z = math.radians(params.rx), math.radians(params.ry), math.radians(params.rz)

    rx_mat = [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, math.cos(rad_x), -math.sin(rad_x), 0.0],
        [0.0, math.sin(rad_x), math.cos(rad_x), 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]

    ry_mat = [
        [math.cos(rad_y), 0.0, math.sin(rad_y), 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [-math.sin(rad_y), 0.0, math.cos(rad_y), 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]

    rz_mat = [
        [math.cos(rad_z), -math.sin(rad_z), 0.0, 0.0],
        [math.sin(rad_z), math.cos(rad_z), 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]

    t_mat = [
        [1.0, 0.0, 0.0, params.tx],
        [0.0, 1.0, 0.0, params.ty],
        [0.0, 0.0, 1.0, params.tz],
        [0.0, 0.0, 0.0, 1.0],
    ]

    # Multiplicar en el orden correcto: T * Rz * Ry * Rx
    res1 = matrix_service.multiplicar(ry_mat, rx_mat)
    res2 = matrix_service.multiplicar(rz_mat, res1)
    res3 = matrix_service.multiplicar(t_mat, res2)

    # 1. Formateo visual monoespaciado en bloque de código con corchetes
    filas_txt = ["[ " + "  ".join(f"{val:>8.4f}" for val in row) + " ]" for row in res3]
    matriz_bloque = "```\n" + "\n".join(filas_txt) + "\n```"

    # 2. Formato tabla Markdown (renderizable nativamente en n8n chat)
    tabla_md = "| Col 1 | Col 2 | Col 3 | Traslación |\n| :---: | :---: | :---: | :---: |\n"
    for row in res3:
        tabla_md += f"| {row[0]:.4f} | {row[1]:.4f} | {row[2]:.4f} | {row[3]:.4f} |\n"

    return {
        "resultado": res3,
        "matriz_renderizada": matriz_bloque,
        "matriz_tabla_markdown": tabla_md,
    }


@router.post("/morph")
@router.post("/morph-3d")
def morph_dona_taza(params: MorphParams):
    """Calcula la malla interpolada entre la Dona (t=0) y la Taza (t=1) con resumen Markdown para n8n."""
    try:
        vertices = matrix_service.calcular_morph(params.t, params.resolucion)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None

    xs = [p[0] for p in vertices]
    ys = [p[1] for p in vertices]
    zs = [p[2] for p in vertices]
    porcentaje = round(params.t * 100, 1)
    if params.t == 0:
        estado = "Dona (Toroide)"
    elif params.t == 1:
        estado = "Taza Completa"
    else:
        estado = f"Transición ({porcentaje}%)"

    resumen_md = (
        "| Propiedad | Valor |\n"
        "| :--- | :---: |\n"
        f"| **Estado Topológico** | {estado} |\n"
        f"| **Factor t** | `{params.t:.2f}` ({porcentaje}%) |\n"
        f"| **Resolución** | `{params.resolucion}x{params.resolucion}` |\n"
        f"| **Total Vértices** | `{len(vertices)}` |\n"
        f"| **Rango X** | `[{min(xs):.2f}, {max(xs):.2f}]` |\n"
        f"| **Rango Y** | `[{min(ys):.2f}, {max(ys):.2f}]` |\n"
        f"| **Rango Z** | `[{min(zs):.2f}, {max(zs):.2f}]` |\n"
    )

    return {
        "t": params.t,
        "resolucion": params.resolucion,
        "estado": estado,
        "total_puntos": len(vertices),
        "resumen_markdown": resumen_md,
        "vertices": vertices,
    }
