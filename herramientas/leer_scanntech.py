#!/usr/bin/env python3
"""Compara el listado de Scanntech (.zip o .xlsx) con la planilla, por código. Solo precios, nunca nombres.

Uso: python3 herramientas/leer_scanntech.py listado.zip valores.json   -> qué escribir en la columna D
     python3 herramientas/leer_scanntech.py listado.zip --marcar        -> anota el listado como ya cargado
Cada listado se carga una sola vez, para no pisar cambios hechos después a mano en la planilla.
Sale con código 2 si el archivo no se puede leer con confianza. Necesita openpyxl.
"""
import argparse, io, json, re, sys, warnings, zipfile
from pathlib import Path

SALTO = 0.40
MINIMO, MAXIMO = 10, 20000
ESTADO = Path(__file__).resolve().parent / "ultimo_listado.json"
TITULOS = ["Cod. Artículo", "Cod. Barra", "Artículo", "Rubro", "Lista de Precios", "Local", "Moneda", "Precio"]


def fallar(msg):
    print(json.dumps({"error": msg}, ensure_ascii=False))
    sys.exit(2)


def abrir(ruta):
    datos, nombre = Path(ruta).read_bytes(), Path(ruta).name
    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        if "[Content_Types].xml" not in z.namelist():
            xs = [i for i in z.infolist() if i.filename.lower().endswith(".xlsx")]
            if len(xs) != 1 or xs[0].file_size > 30_000_000:
                fallar("El .zip no trae un único Excel")
            datos, nombre = z.read(xs[0]), xs[0].filename
    m = re.search(r"(\d{4}_\d\d_\d\d-\d\d_\d\d_\d\d)", nombre)
    if not m:
        fallar("El nombre del archivo no trae fecha y hora")
    return datos, m[1]


def precio_planilla(txt):
    """Precio que ya tiene la planilla ("1.019", "$ 449,50", "449.5"), o None si está vacío o no se entiende."""
    t = re.sub(r"[$\s]", "", txt)
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", t):
        t = t.replace(".", "")
    t = t.replace(",", ".")
    return float(t) if re.fullmatch(r"\d+(\.\d+)?", t) and float(t) > 0 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("listado")
    ap.add_argument("valores", nargs="?")
    ap.add_argument("--marcar", action="store_true")
    a = ap.parse_args()
    datos, fecha = abrir(a.listado)
    ultimo = json.loads(ESTADO.read_text())["fecha"] if ESTADO.exists() else ""
    if a.marcar:
        ESTADO.write_text(json.dumps({"fecha": max(fecha, ultimo)}) + "\n")
        print(json.dumps({"marcado": fecha}))
        return
    if fecha <= ultimo:
        print(json.dumps({"ya_cargado": fecha}))
        return

    import openpyxl
    warnings.simplefilter("ignore")
    hoja = openpyxl.load_workbook(io.BytesIO(datos), data_only=True).worksheets[0]
    filas = list(hoja.iter_rows(values_only=True))
    ini = next((i for i, r in enumerate(filas[:10]) if [str(c or "").strip() for c in r[:8]] == TITULOS), None)
    if ini is None:
        fallar("Las columnas del listado de Scanntech cambiaron")
    pos, repetidos = {}, set()
    for r in filas[ini + 1:]:
        c = str(r[0] or "").strip()
        if c.isdigit():
            c = c.lstrip("0")
            if c in pos and pos[c][7] != r[7]:
                repetidos.add(c)
            pos[c] = r

    v = json.loads(Path(a.valores).read_text(encoding="utf-8"))["values"]
    if [x.strip() for x in v[0][:5]] != ["Categoría", "Código", "Producto", "Precio", "is_activated"]:
        fallar("Los títulos de las columnas de la planilla cambiaron")
    cods = [f[1].strip() for f in v[1:] if len(f) > 3 and f[1].strip()]
    if sum(c in pos for c in cods) < 0.8 * len(cods):
        fallar("El listado trae muy pocos de los productos de la planilla")

    cambios, frenados, sin_datos, celdas = [], [], [], []
    for n, f in enumerate(v[1:], start=2):
        f = [str(x).strip() for x in f] + [""] * (5 - len(f))
        c = f[1]
        if not c:
            continue
        activo = f[4].upper() == "TRUE"
        if c not in pos:
            if activo:
                sin_datos.append(f"{f[2]} (código {c})")
            continue
        p, moneda = pos[c][7], pos[c][6]
        viejo = precio_planilla(f[3])
        if viejo is not None and viejo.is_integer():
            viejo = int(viejo)
        if cods.count(c) > 1:
            if activo:
                frenados.append(f"{f[2]} (código {c}): el código está repetido en la planilla; sigue $ {f[3] or '-'}")
            continue
        if c in repetidos or moneda != "PESO" or not isinstance(p, (int, float)) or not MINIMO <= p <= MAXIMO:
            if activo:
                frenados.append(f"{f[2]} (código {c}): el listado no trae un precio claro ({p}); sigue $ {f[3] or '-'}")
            continue
        nuevo = int(p + 0.5)
        if nuevo == viejo:
            continue
        if viejo is None:
            if activo:
                frenados.append(f"{f[2]} (código {c}): la planilla no tiene un precio claro ('{f[3]}') para comparar; el listado dice $ {nuevo}")
            continue
        if abs(nuevo - viejo) / viejo > SALTO:
            if activo:
                frenados.append(f"{f[2]} (código {c}): pasa de $ {viejo} a $ {nuevo}, un salto de {abs(nuevo - viejo) / viejo:.0%}; sigue $ {viejo}")
            continue
        celdas.append((n, nuevo))
        cambios.append({"fila": n, "codigo": c, "producto": f[2], "antes": viejo, "ahora": nuevo, "activo": activo})
    escribir = []
    for n, p in celdas:
        if escribir and escribir[-1]["fin"] == n - 1:
            escribir[-1]["fin"] = n
            escribir[-1]["values"].append([p])
        else:
            escribir.append({"ini": n, "fin": n, "values": [[p]]})
    escribir = [{"range": f"D{e['ini']}:D{e['fin']}", "values": e["values"]} for e in escribir]
    print(json.dumps({"listado": fecha, "cambios": cambios, "frenados": frenados, "no_estan_en_el_listado": sin_datos, "escribir": escribir}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
