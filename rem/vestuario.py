"""Catálogo local de referencias. La autorización de uso se conserva por manifiesto."""
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from PySide6.QtGui import QImageReader

from .live2d import preparar


RETRATO = 'retrato'
HIYORI = 'hiyori'
MODOS = ('normal', 'concentracion', 'gaming')
NOMBRES = {
    'ac_base_rem01': 'Rem clásica', 'ac_base_rem_childhood01': 'Rem de niña',
    'ac_base_rem_mizugi01': 'Rem de verano', 'ac_base_rem_nemaki01': 'Rem en pijama',
    'ac_base_rem_ogre01': 'Rem ogro', 'ac_base_rem_ogre_normal01': 'Rem ogro · variante',
    'ac_base_rem_pokerface01': 'Rem inexpresiva', 'ac_base_rem_valentine01': 'Rem de San Valentín',
    'ac_base_rem_xmas01': 'Rem navideña',
}


def detectar(carpetas):
    rutas = {}
    for carpeta in carpetas:
        raiz = Path(carpeta).resolve(strict=True)
        if raiz.is_file() and raiz.name.lower().endswith('.model3.json'):
            rutas[identificador(raiz)] = raiz
            continue
        if not raiz.is_dir():
            raise ValueError(f'No es una carpeta: {raiz.name}')
        candidatos = list(raiz.glob('*.model3.json'))
        for hija in raiz.iterdir():
            if hija.is_dir() and not hija.is_symlink() and not (hasattr(hija, 'is_junction') and hija.is_junction()):
                candidatos.extend(hija.glob('*.model3.json'))
        for ruta in sorted(candidatos):
            archivo = ruta.resolve(strict=True)
            if archivo.is_relative_to(raiz):
                rutas[identificador(archivo)] = archivo
    return rutas


def identificador(ruta):
    return sha256(os.path.normcase(str(ruta)).encode('utf-8')).hexdigest()[:24]


def leer_catalogo(modelos):
    return [m for m in modelos if isinstance(m, dict)
            and isinstance(m.get('id'), str) and re.fullmatch(r'[0-9a-f]{24}', m['id'])
            and isinstance(m.get('nombre'), str) and isinstance(m.get('ruta'), str)
            and Path(m['ruta']).is_absolute()]


def evidencia(ruta):
    return [p.name for p in sorted(ruta.parent.iterdir())
            if p.is_file() and re.search(r'licen|copying|terms|readme|credit|notice', p.name, re.I)][:12]


def integrar(opciones, rutas, origen='', licencia=''):
    actuales = {m['id']: m for m in leer_catalogo(opciones['modelos'])}
    if len(actuales.keys() | rutas.keys()) > 96:
        raise ValueError('El catálogo admite hasta 96 modelos.')
    for clave, archivo in rutas.items():
        nombre = archivo.name[:-len('.model3.json')]
        anterior = actuales.get(clave, {})
        docs = evidencia(archivo)
        actuales[clave] = dict(anterior, id=clave, ruta=str(archivo), nombre=anterior.get('nombre', NOMBRES.get(nombre, nombre)),
                               origen=origen.strip()[:500] or anterior.get('origen', ''),
                               licencia=licencia.strip()[:600] or anterior.get('licencia', ''),
                               documentos=docs)
    return dict(opciones, modelos=list(actuales.values()))


def _json(ruta):
    if ruta.stat().st_size > 24_000_000:
        raise ValueError(f'Archivo JSON demasiado grande: {ruta.name}')
    try:
        datos = json.loads(ruta.read_text(encoding='utf-8-sig'))
    except (UnicodeError, ValueError) as error:
        raise ValueError(f'JSON inválido: {ruta.name}') from error
    if not isinstance(datos, dict):
        raise ValueError(f'JSON inválido: {ruta.name}')
    return datos


def auditar(ruta, runtime):
    from PySide6.QtCore import QUrl

    plan = preparar(ruta, runtime)
    contenido = plan['modelo']['FileReferences']

    def local(url):
        return Path(QUrl(url).toLocalFile())

    for url in contenido['Textures']:
        lector = QImageReader(str(local(url)))
        tam = lector.size()
        if (not lector.canRead() or not tam.isValid() or min(tam.width(), tam.height()) < 1
                or max(tam.width(), tam.height()) > 8192):
            raise ValueError(f'Textura inválida o demasiado grande: {local(url).name}')
    animaciones = {clip['File'] for grupo in contenido['Motions'].values() for clip in grupo}
    for url in animaciones:
        archivo = local(url)
        if not isinstance(_json(archivo).get('Curves'), list):
            raise ValueError(f'Animación inválida: {archivo.name}')
    if fisica := contenido.get('Physics'):
        if not isinstance(_json(local(fisica)).get('PhysicsSettings'), list):
            raise ValueError('El archivo de físicas no contiene PhysicsSettings.')
    for clip in contenido['Expressions']:
        if not isinstance(_json(local(clip['File'])).get('Parameters'), list):
            raise ValueError(f"Expresión inválida: {clip['Name']}")
    return plan, dict(texturas=len(contenido['Textures']), movimientos=len(animaciones),
                      expresiones=len(contenido['Expressions']), fisicas=bool(fisica))


def validar_reglas(por_modo, horarios, ids):
    if len(horarios) > 12:
        raise ValueError('Puedes programar hasta 12 horarios.')
    modo = {k: v for k, v in por_modo.items() if v}
    if any(k not in MODOS or v not in ids for k, v in modo.items()):
        raise ValueError('Elige modelos disponibles para los modos.')
    horas = []
    for h in horarios:
        if not isinstance(h, dict):
            raise ValueError('Horario inválido.')
        hora, clave = h.get('hora'), h.get('id')
        if not isinstance(hora, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', hora) or clave not in ids:
            raise ValueError('Cada horario necesita una hora HH:MM y un modelo disponible.')
        if any(x['hora'] == hora for x in horas):
            raise ValueError('Hay dos horarios a la misma hora.')
        horas.append(dict(hora=hora, id=clave))
    return modo, sorted(horas, key=lambda h: h['hora'])


def elegir(opciones, modo, ids, ahora=None):
    manual = opciones['seleccionado']
    if opciones['automatico']:
        seleccionado = opciones['por_modo'].get(modo)
        if seleccionado in ids:
            return seleccionado
        hora = (ahora or datetime.now()).strftime('%H:%M')
        horas = sorted((h for h in opciones['horarios'] if isinstance(h, dict)
                        and isinstance(h.get('hora'), str) and h.get('id') in ids), key=lambda h: h['hora'])
        if horas:
            return next((h['id'] for h in reversed(horas) if h['hora'] <= hora), horas[-1]['id'])
    return manual if manual in ids else ''
