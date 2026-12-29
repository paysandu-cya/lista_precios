#!/usr/bin/env python3
"""Arma la copia de consulta del listado de Scanntech (la caja) que se guarda en Drive.

Uso: python3 herramientas/copia_listado.py listado.zip valores.json salida.xlsx
valores.json: lectura A1:I1000 de la planilla de precios, para marcar qué productos ya están en la lista.
Imprime un JSON con el título que lleva el archivo en Drive. No guardar la salida en el repositorio: es público.
"""
import io, json, sys, warnings
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from leer_scanntech import TITULOS, abrir, fallar

RUBROS = ["CARNICERIA", "AVES", "PORCINOS", "OVINOS", "ESPECIALIDADES", "CHACINADOS"]


def hoja(wb, nombre, titulos, filas, anchos):
    h = wb.create_sheet(nombre)
    h.append(titulos)
    for f in filas:
        h.append(f)
    for c in h[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="B8480A")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for col, a in zip("ABCDEFG", anchos):
        h.column_dimensions[col].width = a
    for f in h.iter_rows(min_row=2):
        for c in f:
            if titulos[c.column - 1] == "Precio":
                c.number_format = '"$" #,##0.##' if isinstance(c.value, float) and c.value % 1 else '"$" #,##0'
    h.freeze_panes = "A2"
    h.auto_filter.ref = h.dimensions


def main():
    listado, valores, salida = sys.argv[1:4]
    datos, fecha = abrir(listado)
    warnings.simplefilter("ignore")
    filas = list(openpyxl.load_workbook(io.BytesIO(datos), data_only=True).worksheets[0].iter_rows(values_only=True))
    ini = next((i for i, r in enumerate(filas[:10]) if [str(c or "").strip() for c in r[:8]] == TITULOS), None)
    if ini is None:
        fallar("Las columnas del listado de Scanntech cambiaron")
    v = json.loads(Path(valores).read_text(encoding="utf-8"))["values"][1:]
    lista = {f[1].strip(): f[4].strip().upper() == "TRUE" for f in v if len(f) > 4 and f[1].strip()}

    carne, todo = [], []
    for r in filas[ini + 1:]:
        cod, nombre, rubro = (str(r[i] or "").strip() for i in (0, 2, 3))
        if not cod or not nombre:
            continue
        corto = cod.lstrip("0")
        num = int(corto) if corto.isdigit() and len(corto) < 12 else cod
        precio = r[7] if isinstance(r[7], (int, float)) else None
        if isinstance(precio, float) and precio.is_integer():
            precio = int(precio)
        todo.append([num, str(r[1] or "").strip(), nombre, rubro, precio])
        if rubro in RUBROS or corto in lista:
            esta = {True: "Sí", False: "Sí, desactivado"}.get(lista.get(corto), "No")
            carne.append([num, nombre, rubro, precio, esta])
    if len(todo) < 1000 or len(carne) < 100:
        fallar("El listado trae muchos menos productos que lo normal")
    orden = {r: i for i, r in enumerate(RUBROS)}
    carne.sort(key=lambda f: (orden.get(f[2], 9), f[1]))
    todo.sort(key=lambda f: (f[3], f[2]))

    a, h = fecha.split("-")
    dia, hora = a.split("_"), h.split("_")
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    hoja(wb, "Carnicería", ["Código", "Producto", "Rubro", "Precio", f"¿Está en la lista de precios? (al {dia[2]}/{dia[1]}/{dia[0]})"],
         carne, [11, 40, 18, 12, 26])
    hoja(wb, "Todo", ["Código", "Código de barras", "Producto", "Rubro", "Precio"], todo, [16, 18, 40, 20, 12])
    wb.save(salida)
    print(json.dumps({"titulo": f"Listado de la caja (Scanntech) {dia[0]}-{dia[1]}-{dia[2]} {hora[0]}.{hora[1]}",
                      "carniceria": len(carne), "no_estan_en_la_lista": sum(f[4] == "No" for f in carne), "todo": len(todo)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
