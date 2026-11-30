"""Preparación local de modelos Cubism para la vista opcional de escritorio."""
import importlib.util
import json
from pathlib import Path, PureWindowsPath

from PySide6.QtCore import QUrl

from .texto import normalizar


RUNTIME = ('pixi.min.js', 'live2dcubismcore.min.js', 'cubism4.min.js')
_NOMBRES_EXPRESIVOS = {
    'alegria': ('alegria', 'feliz', 'happy', 'joy', 'smile'),
    'curiosidad': ('curiosidad', 'curiosa', 'curious', 'interest'),
    'sorpresa': ('sorpresa', 'surprise', 'surprised'),
    'preocupacion': ('preocupacion', 'preocupada', 'concern', 'worried', 'sad'),
    'concentracion': ('concentracion', 'concentrada', 'focused', 'focus', 'serious'),
    'diversion': ('diversion', 'divertida', 'amused', 'laugh', 'playful'),
    'neutral': ('neutral', 'neutralidad', 'normal'),
    'confusion': ('confusion', 'confundida', 'confused'),
    'pensativa': ('pensativa', 'thinking', 'thoughtful'),
    'cansancio': ('cansancio', 'cansada', 'tired'),
    'entusiasmo': ('entusiasmo', 'entusiasmada', 'excited'),
}


def _leer_expresiones(raiz, referencias):
    def leer(ruta):
        try:
            if ruta.is_relative_to(raiz) and ruta.stat().st_size <= 256_000:
                return json.loads(ruta.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            pass
        return None

    mapa = leer((raiz / 'remia.expresiones.json').resolve())
    mapa = mapa if isinstance(mapa, dict) else {}
    por_nombre = {normalizar(entrada['Name']): entrada for entrada in referencias}
    salida = {}
    for estado, alias in _NOMBRES_EXPRESIVOS.items():
        elegido = mapa.get(estado)
        claves = (normalizar(elegido),) if isinstance(elegido, str) else alias
        entrada = next((por_nombre[k] for k in claves if k in por_nombre), None)
        if not entrada:
            continue
        archivo = Path(QUrl(entrada['File']).toLocalFile()).resolve()
        datos = leer(archivo)
        if not isinstance(datos, dict) or not isinstance(datos.get('Parameters'), list):
            continue
        parametros = []
        for p in datos['Parameters']:
            if not isinstance(p, dict):
                continue
            id_param, valor, mezcla = p.get('Id'), p.get('Value'), p.get('Blend', 'Add')
            if (isinstance(id_param, str) and type(valor) in (float, int) and -100 <= valor <= 100
                    and mezcla in ('Add', 'Multiply', 'Overwrite')):
                parametros.append(dict(id=id_param, valor=valor, mezcla=mezcla))

        def fundido(clave):
            valor = datos.get(clave)
            return max(.12, min(1, valor)) if type(valor) in (float, int) and abs(valor) <= 100 else .32

        if parametros:
            salida[estado] = dict(nombre=entrada['Name'], parametros=parametros,
                                 entrada=fundido('FadeInTime'), salida=fundido('FadeOutTime'))
    return salida


def web_disponible():
    return importlib.util.find_spec('PySide6.QtWebEngineQuick') is not None


def preparar(modelo, runtime):
    if not runtime:
        raise ValueError('Selecciona la carpeta del runtime de Cubism.')
    archivo = Path(modelo).resolve(strict=True)
    if not archivo.name.lower().endswith('.model3.json'):
        raise ValueError('Selecciona un archivo .model3.json de Cubism.')
    raiz = archivo.parent
    carpetas = Path(runtime).resolve(strict=True)
    scripts = [carpetas / nombre for nombre in RUNTIME]
    for script in scripts:
        if not script.is_file():
            raise ValueError(f'Falta {script.name} en la carpeta del runtime.')

    def local(nombre):
        if (not isinstance(nombre, str) or not nombre or Path(nombre).is_absolute()
                or PureWindowsPath(nombre).drive or ':' in nombre or nombre.startswith(('/', '\\'))):
            raise ValueError('El modelo debe usar referencias locales relativas.')
        recurso = (raiz / nombre.replace('\\', '/')).resolve()
        if not recurso.is_relative_to(raiz) or not recurso.is_file():
            raise ValueError(f'Recurso ausente o fuera de la carpeta del modelo: {nombre}')
        return QUrl.fromLocalFile(str(recurso)).toString(QUrl.ComponentFormattingOption.FullyEncoded)

    datos = json.loads(archivo.read_text(encoding='utf-8-sig'))
    if not isinstance(datos, dict) or datos.get('Version') != 3:
        raise ValueError('Se necesita un manifiesto Cubism con Version 3.')
    refs = datos.get('FileReferences')
    if not isinstance(refs, dict):
        raise ValueError('Falta el bloque FileReferences del modelo.')
    moc = refs.get('Moc')
    texturas = refs.get('Textures')
    if not isinstance(moc, str) or not moc.lower().endswith('.moc3') or not isinstance(texturas, list) or not texturas:
        raise ValueError('El modelo necesita un archivo .moc3 y al menos una textura.')

    url_moc = local(moc)
    with Path(QUrl(url_moc).toLocalFile()).open('rb') as recurso:
        cabecera = recurso.read(8)
    if len(cabecera) != 8 or cabecera[:4] != b'MOC3' or not 1 <= cabecera[4] <= 6:
        raise ValueError(f'MOC3 inválido o fuera de las versiones admitidas: {moc}')
    archivos = {'Moc': url_moc, 'Textures': [local(item) for item in texturas]}
    for clave in ('Physics', 'Pose', 'UserData', 'DisplayInfo'):
        if refs.get(clave):
            archivos[clave] = local(refs[clave])
    def descubrir(patron):
        return sorted(p.relative_to(raiz).as_posix() for p in
                      (*raiz.glob(patron), *raiz.glob(f'*/{patron}')) if p.is_file())

    if not archivos.get('Physics'):
        fisicas = descubrir('*.physics3.json')
        if len(fisicas) == 1:
            archivos['Physics'] = local(fisicas[0])
    expresiones = refs.get('Expressions') or [
        {'Name': Path(p).name[:-len('.exp3.json')], 'File': p} for p in descubrir('*.exp3.json')]
    archivos['Expressions'] = [
        {'Name': entrada['Name'], 'File': local(entrada['File'])}
        for entrada in expresiones
    ]
    movimientos = refs.get('Motions') or {'': [{'File': p} for p in descubrir('*.motion3.json')]}
    if movimientos.get(''):
        for grupo, sufijos in (
            ('Idle', ('_act_normal_w.motion3.json', '_act_normal02_w.motion3.json', '_act_normal03_w.motion3.json')),
            ('Tap', ('_act_unazuku.motion3.json', '_act_unazuku02.motion3.json')),
        ):
            clips = [c for c in movimientos[''] if c['File'].lower().endswith(sufijos)]
            if clips and not any(g.lower() == grupo.lower() for g in movimientos):
                movimientos[grupo] = clips
    archivos['Motions'] = {
        grupo: [{**{k: m[k] for k in ('FadeInTime', 'FadeOutTime') if k in m}, 'File': local(m['File'])}
                for m in movs]
        for grupo, movs in movimientos.items()
    }
    modelo_web = {clave: datos[clave] for clave in ('Version', 'Groups', 'Layout', 'HitAreas') if clave in datos}
    modelo_web.update(FileReferences=archivos, url=QUrl.fromLocalFile(str(archivo)).toString())
    plan = {'modelo': modelo_web, 'scripts': [QUrl.fromLocalFile(str(s)).toString() for s in scripts]}
    expresiones = _leer_expresiones(raiz, archivos['Expressions'])
    if expresiones:
        plan['expresiones'] = expresiones
    return plan
