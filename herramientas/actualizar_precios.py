#!/usr/bin/env python3
"""Compara la planilla de precios con index.html y aplica los cambios seguros.

Uso: python3 herramientas/actualizar_precios.py valores.json [--simular] [--aceptar CODIGO ...]
valores.json: respuesta de la lectura A1:I1000 de la planilla ({"values": [[...], ...]}).
--aceptar: publica un precio con salto grande o un nombre muy distinto que quedó frenado, ya confirmado por el dueño.
Pasa a la web precios, unidades, descripciones, promociones, bajas y cambios de nombre o de categoría.
Imprime un JSON: publicados, frenados (queda lo que ya estaba en la web) y pendientes.
Sale con código 2, sin tocar nada, si la planilla no se puede leer con confianza.
"""
import argparse, json, re, sys
from pathlib import Path

SALTO = 0.40
MINIMO, MAXIMO = 10, 20000
COLUMNAS = ["Categoría", "Código", "Producto", "Precio", "is_activated", "is_promo", "promo_posición", "descripción"]
# categoría de la planilla -> sección de la web, cuando no se llaman igual
CATEGORIAS = {"FRESCA": "vaca", "LÍNEA PREMIUM": "premium"}
MAX_NOMBRES = 10  # más cambios de nombre o categoría juntos que esto parecen filas corridas: se frenan todos
GRAMOS = "en_gramos"  # columna I: TRUE = la web muestra el precio por 100 g; FALSE = por kilo (o por unidad)
HTML = Path(__file__).resolve().parent.parent / "index.html"


def fallar(msg):
    print(json.dumps({"error": msg}, ensure_ascii=False))
    sys.exit(2)


def bloque(html, marca):
    if html.count(marca) != 1:
        fallar(f"No encuentro '{marca}' una sola vez en index.html")
    ini = html.index(marca) + len(marca)
    dato, largo = json.JSONDecoder().raw_decode(html[ini:])
    return dato, ini, ini + largo


def precio(txt):
    t = txt.replace("$", "").strip()
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    return int(t) if re.fullmatch(r"\d+", t) else None


def nombre(txt):
    """La planilla va en mayúsculas; la web no: "AGUJA DE NOVILLO C/HUESO" -> "Aguja de Novillo c/Hueso"."""
    ps = re.sub(r"\b(\d+)\s*kg?\b", r"\1 kg", " ".join(txt.split()), flags=re.I).lower().split(" ")
    chicas = {"de", "del", "y", "con", "sin", "en", "al", "a", "x", "kg"}
    sale = []
    for i, w in enumerate(ps):
        if i and (w in chicas or (w in {"el", "la", "los", "las"} and ps[i - 1] in chicas)):
            sale.append(w)
        elif re.match(r"[cs]/.", w):
            sale.append(w[:2] + w[2:].capitalize())
        else:
            sale.append(w.capitalize())
    return " ".join(sale)


def palabras(txt):
    return {w for w in re.findall(r"\w+", txt.lower()) if len(w) > 3}


def cambios_de_nombre(D, hoja, repetidos, aceptar):
    """Devuelve ([(producto, nombre nuevo o None, sección nueva o None)], [frenados])."""
    secciones = {n.upper(): k for k, n in D["rubros"]} | CATEGORIAS
    cambios, frenados = [], []
    for p in D["p"]:
        f = hoja.get(p[1])
        if not f or p[1] in repetidos:
            continue
        n, k = nombre(f[2]), secciones.get(f[0].upper())
        if not n:
            frenados.append(f"{p[2]}: el nombre está vacío en la planilla")
            n = p[2]
        elif n.lower() != p[2].lower() and not palabras(n) & palabras(p[2]) and p[1] not in aceptar:
            frenados.append(f"{p[2]} (código {p[1]}): en la planilla dice '{n}', parece otro producto; en la web sigue igual")
            n = p[2]
        if k is None:
            frenados.append(f"{p[2]}: la categoría '{f[0]}' no existe en la web; sigue donde estaba")
        cambia_n, cambia_k = n.lower() != p[2].lower(), k is not None and k != p[0]
        if cambia_n or cambia_k:
            cambios.append((p, n if cambia_n else None, k if cambia_k else None))
    return cambios, frenados


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("valores")
    ap.add_argument("--simular", action="store_true")
    ap.add_argument("--aceptar", nargs="*", default=[])
    a = ap.parse_args()

    datos = json.loads(Path(a.valores).read_text(encoding="utf-8"))
    filas = datos.get("values") or []
    titulos = [c.strip() for c in filas[0]] if filas else []
    if titulos not in (COLUMNAS, COLUMNAS + [GRAMOS]):
        fallar("Los títulos de las columnas de la planilla cambiaron")
    con_gramos = GRAMOS in titulos

    html = HTML.read_bytes().decode("utf-8")
    D, d0, d1 = bloque(html, "const D=")
    desc, e0, e1 = bloque(html, "const desc=")

    hoja, repetidos = {}, set()
    publicados, frenados, pendientes = [], [], []
    if not con_gramos:
        pendientes.append("No se leyó la columna en_gramos (la lectura tiene que ser A1:I1000); la web sigue con las unidades que tenía")
    for f in filas[1:]:
        f = [str(x).strip() for x in f] + [""] * (9 - len(f))
        if not any(f):
            continue
        cod = f[1]
        m = re.match(r"PACK (\d) PERSONA", f[2].upper())
        if not cod and m:
            cod = "pack" + m[1]
        if not cod:
            pendientes.append(f"{f[2] or 'fila sin nombre'}: no tiene código")
            continue
        if cod in hoja:
            repetidos.add(cod)
        hoja[cod] = f

    web = {p[1]: p for p in D["p"]}
    faltan = [c for c in web if c not in hoja]
    if len(faltan) > 5:
        fallar(f"Faltan {len(faltan)} productos de la web en la planilla; parece una lectura incompleta")
    for c in faltan:
        pendientes.append(f"{web[c][2]} (código {c}): está en la web pero no en la planilla")
    for c in repetidos:
        frenados.append(f"{hoja[c][2]}: el código {c} está repetido en la planilla")

    bajas = [c for c in web if c in hoja and c not in repetidos and hoja[c][4].upper() == "FALSE"]
    if len(bajas) > 15:
        frenados.append(f"{len(bajas)} productos desactivados de golpe: no se quitó ninguno")
        bajas = []
    for c in bajas:
        publicados.append(f"{web[c][2]}: se quitó de la web (desactivado)")
    D["p"] = [p for p in D["p"] if p[1] not in bajas]

    cambios, dudosos = cambios_de_nombre(D, hoja, repetidos, a.aceptar)
    if len(cambios) + len(dudosos) > MAX_NOMBRES:
        frenados.append(f"{len(cambios) + len(dudosos)} productos con otro nombre o categoría de golpe: no se cambió ninguno")
        cambios, dudosos = [], []
    frenados += dudosos
    titulo = dict(D["rubros"])
    for p, n, k in cambios:
        partes = ([f"ahora se llama {n}"] if n else []) + ([f"pasa de {titulo[p[0]]} a {titulo[k]}"] if k else [])
        texto = f"{p[2]} (código {p[1]}): " + " y ".join(partes)
        p[2], p[0] = n or p[2], k or p[0]
        publicados.append(texto)

    for p in D["p"]:
        c = p[1]
        if c not in hoja or c in repetidos:
            continue
        f, viejo = hoja[c], p[3]
        if f[4].upper() not in ("TRUE", "FALSE"):
            frenados.append(f"{p[2]}: is_activated dice '{f[4]}'")
        if f[3] == "":
            if viejo is not None:
                frenados.append(f"{p[2]}: el precio está vacío; en la web sigue $ {viejo}")
        else:
            nuevo = precio(f[3])
            sigue = "sin precio" if viejo is None else f"$ {viejo}"
            if nuevo is None:
                frenados.append(f"{p[2]}: '{f[3]}' no es un precio válido; en la web sigue {sigue}")
            elif nuevo != viejo:
                salto = abs(nuevo - viejo) / viejo if viejo else 0
                if not MINIMO <= nuevo <= MAXIMO:
                    frenados.append(f"{p[2]}: $ {nuevo} está fuera de rango; en la web sigue {sigue}")
                elif salto > SALTO and c not in a.aceptar:
                    frenados.append(f"{p[2]} (código {c}): pasa de {sigue} a $ {nuevo}, un salto de {salto:.0%}; en la web sigue {sigue}")
                else:
                    p[3] = nuevo
                    publicados.append(f"{p[2]}: {sigue} → $ {nuevo}")
        if con_gramos:
            g = f[8].upper()
            if g not in ("TRUE", "FALSE", "") or (g == "" and p[4] == "g"):
                frenados.append(f"{p[2]}: en_gramos dice '{f[8]}'; tiene que ser TRUE o FALSE")
            elif g == "TRUE" and p[4] == "u":
                frenados.append(f"{p[2]}: se vende por unidad, no puede ir en gramos")
            elif g == "TRUE" and p[4] != "g":
                p[4] = "g"
                publicados.append(f"{p[2]}: ahora se muestra por 100 g")
            elif g == "FALSE" and p[4] == "g":
                p[4] = "kg"
                publicados.append(f"{p[2]}: ahora se muestra por kilo")
        if f[7] != desc.get(c, "").strip():
            if f[7]:
                desc[c] = f[7]
            else:
                desc.pop(c, None)
            publicados.append(f"{p[2]}: nueva descripción")

    for c, f in hoja.items():
        if c not in web and f[4].upper() == "TRUE":
            pendientes.append(f"{f[2]} (código {c}): activo en la planilla y todavía no está en la web")

    enweb = {p[1]: p[2] for p in D["p"]}
    pos, mal = [], []
    for c, f in hoja.items():
        if c in enweb and f[5].upper() == "TRUE":
            if re.fullmatch(r"\d+", f[6]):
                pos.append((int(f[6]), c))
            else:
                mal.append(enweb[c])
    if len({n for n, _ in pos}) != len(pos):
        mal.append("hay dos promociones con la misma posición")
    if mal:
        frenados.append("Promociones sin cambios, revisar promo_posición: " + ", ".join(mal))
        nuevas = [c for c in D["promo"] if c in enweb]
    else:
        nuevas = [c for _, c in sorted(pos)]
    if nuevas != D["promo"]:
        D["promo"] = nuevas
        publicados.append("Promociones: " + (", ".join(enweb[c] for c in nuevas) or "ninguna"))

    if publicados and not a.simular:
        js = lambda x: json.dumps(x, ensure_ascii=False).replace("</", "<\\/")
        td = "{\n" + ",\n".join(f"{js(k)}:{js(v)}" for k, v in desc.items()) + "}"
        for ini, fin, txt in sorted([(d0, d1, js(D)), (e0, e1, td)], reverse=True):
            html = html[:ini] + txt + html[fin:]
        HTML.write_bytes(html.encode("utf-8"))
    print(json.dumps({"publicados": publicados, "frenados": frenados, "pendientes": pendientes}, ensure_ascii=False, indent=1))


main()
