"""Instalador local de RemIA. Ejecutar desde el paquete o el repositorio."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import uuid
import zipfile


VERSION = '1.0.0rc1'
MARCA = 'RemIA Windows 1'
JSON_DATOS = {'config.json', 'perfil.json', 'rutinas.json', 'musica.json'}
EVENTOS = {'inicio', 'recuperacion', 'salida_anormal', 'error_python', 'error_hilo', 'error_inicio', 'faltan_dependencias'}
ICONOS = set('abajo ajustes altavoz aviso cerrar chat chevron detener dispositivo enviar memoria microfono '
             'ondas orbitas remia usuario vestuario'.split())
SIN_VENTANA = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def json_guardar(ruta, datos):
    ruta = Path(ruta)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=ruta.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(datos, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, ruta)
    finally:
        tmp.unlink(missing_ok=True)


def json_leer(ruta):
    obj = json.loads(Path(ruta).read_text(encoding='utf-8-sig'))
    if not isinstance(obj, dict):
        raise ValueError('Se esperaba un objeto JSON.')
    return obj


def eliminar_arbol(raiz, ruta):
    raiz, ruta = Path(raiz).resolve(), Path(ruta)
    if (ruta.is_symlink() or (hasattr(ruta, 'is_junction') and ruta.is_junction())
            or raiz not in ruta.resolve().parents):
        raise ValueError('La ruta no pertenece a esta instalación.')
    if ruta.is_dir():
        shutil.rmtree(ruta)


@contextmanager
def bloqueo(ruta):
    import msvcrt

    with open(ruta, 'a+b') as f:
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise RuntimeError('Cierra RemIA y el otro asistente antes de continuar.') from None
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def entorno(estado, datos=None, seguro=False):
    env = os.environ.copy()
    env.pop('REMIA_DATOS', None)
    env.pop('REMIA_MODO_SEGURO', None)
    env.pop('REMIA_DIAGNOSTICO', None)
    env['PYTHONPATH'] = estado.get('qt', '')
    env['REMIA_RECURSOS'] = estado.get('recursos', '')
    env['HF_HUB_OFFLINE'] = '1'
    env['TRANSFORMERS_OFFLINE'] = '1'
    if datos is not None:
        env.update(REMIA_DATOS=str(datos), REMIA_DIAGNOSTICO=str(datos / 'errores_rc.jsonl'))
    if seguro:
        env['REMIA_MODO_SEGURO'] = '1'
    return env


def deteccion(python, qt='', recursos=''):
    codigo = (
        'import importlib.util,json,sys,tkinter; '
        'from PySide6.QtCore import qVersion; from PySide6 import QtQuick, QtQml, QtWidgets; '
        'print(json.dumps(dict(python=list(sys.version_info[:3]),qt=qVersion(),'
        'microfono=importlib.util.find_spec("sounddevice") is not None,'
        'web=importlib.util.find_spec("PySide6.QtWebEngineQuick") is not None)))'
    )
    info = dict(python=None, qt=None, web=False, microfono=False, ollama=False,
                ollama_activo=False, cuda=False, kokoro=False, whisper=False, live2d=False)
    try:
        ejecutado = subprocess.run([str(python), '-B', '-c', codigo],
                                  env=entorno({'qt': str(qt)}), capture_output=True, timeout=12,
                                  text=True, creationflags=SIN_VENTANA)
        if ejecutado.returncode == 0:
            info.update(json.loads(ejecutado.stdout.strip()))
        else:
            version = subprocess.check_output([str(python), '-V'], text=True, timeout=5,
                                               creationflags=SIN_VENTANA).strip().split()[-1]
            info['python'] = [int(x) for x in version.split('.')[:3]]
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    if recursos:
        raiz = Path(recursos)
        try:
            cfg = json_leer(raiz / 'datos/config.json')
        except (OSError, ValueError):
            cfg = {}
        if isinstance(cfg.get('salida', {}), dict) and isinstance(cfg.get('voz', {}), dict):
            cfg = copiar_referencias(cfg, raiz)
            voz, salida = cfg.get('voz', {}), cfg.get('salida', {})
            info['kokoro'] = Path(salida.get('python_kokoro', raiz / '.venv/kokoro/Scripts/python.exe')).expanduser().is_file()
            modelo = Path(voz.get('faster_modelo', raiz / '.venv/stt-modelo/base')).expanduser()
            interprete = Path(voz.get('faster_python', raiz / '.venv/stt/Scripts/python.exe')).expanduser()
            info['whisper'] = interprete.is_file() and all((modelo / n).is_file()
                                                          for n in ('model.bin', 'config.json', 'tokenizer.json'))
        avatar = cfg.get('avatar', {})
        if isinstance(avatar, dict):
            ruta = avatar.get('runtime') or str(raiz / '.venv/live2d_local/runtime')
            info['live2d'] = all((Path(ruta).expanduser() / n).is_file()
                                for n in ('pixi.min.js', 'cubism4.min.js', 'live2dcubismcore.min.js'))
    ruta_ollama = Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs/Ollama/ollama.exe'
    info['ollama'] = bool(shutil.which('ollama') or ruta_ollama.is_file())
    try:
        from urllib.request import ProxyHandler, build_opener

        with build_opener(ProxyHandler({})).open('http://127.0.0.1:11434/api/version', timeout=1) as r:
            info['ollama_activo'] = r.status == 200
    except OSError:
        pass
    nvidia = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/nvidia-smi.exe'
    try:
        if nvidia.is_file():
            resultado = subprocess.run([str(nvidia), '--query-gpu=driver_version', '--format=csv,noheader'],
                                       capture_output=True, timeout=4, creationflags=SIN_VENTANA)
            info['cuda'] = resultado.returncode == 0 and bool(resultado.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return info


def archivos_programa(origen):
    origen = Path(origen)
    for ruta in sorted((origen / 'rem').rglob('*')):
        if not ruta.is_file() or ruta.is_symlink() or not ruta.resolve().is_relative_to(origen.resolve()):
            continue
        rel = ruta.relative_to(origen)
        partes = rel.parts
        permitido = (
            (len(partes) == 2 and (ruta.suffix == '.py' or ruta.name == 'ocr_windows.ps1'))
            or (len(partes) == 3 and partes[1] == 'voz' and ruta.suffix == '.py')
            or (len(partes) == 3 and partes[1] == 'qml' and (ruta.suffix == '.qml' or ruta.name == 'qmldir'))
            or rel.as_posix() in {'rem/assets/live2d/avatar.js',
                                  'rem/assets/live2d/avatar.html'}
            or (partes[:3] == ('rem', 'assets', 'iconos') and ruta.suffix == '.svg' and ruta.stem in ICONOS)
        )
        if permitido:
            yield ruta, rel


def sqlite_copiar(origen, destino):
    with sqlite3.connect(Path(origen).resolve().as_uri() + '?mode=ro', uri=True) as fuente:
        with sqlite3.connect(destino) as copia:
            fuente.backup(copia)
            if copia.execute('PRAGMA quick_check').fetchone() != ('ok',):
                raise ValueError('La base de memoria no supera la comprobación de integridad.')
        copia.close()
    fuente.close()


def instantanea(origen, destino):
    origen, destino = Path(origen), Path(destino)
    for nombre in JSON_DATOS:
        ruta = origen / nombre
        if ruta.is_file():
            json_guardar(destino / nombre, json_leer(ruta))
    cfg = destino / 'config.json'
    ajuste = json_leer(cfg) if cfg.exists() else {}
    memoria = ajuste.get('memoria', {})
    ruta = memoria.get('ruta', 'memoria.sqlite3') if isinstance(memoria, dict) else 'memoria.sqlite3'
    archivo = origen / Path(ruta if isinstance(ruta, str) and ruta else 'memoria.sqlite3').expanduser()
    if archivo.is_file():
        sqlite_copiar(archivo, destino / 'memoria.sqlite3')
    if cfg.exists() and isinstance(memoria, dict) and memoria:
        memoria['ruta'] = 'memoria.sqlite3'
        json_guardar(cfg, ajuste)
    gaming = origen / 'gaming'
    for ruta in sorted(gaming.glob('*.sqlite3')):
        if re.fullmatch(r'[0-9a-f]{64}\.sqlite3', ruta.name) and ruta.is_file() and not ruta.is_symlink():
            (destino / 'gaming').mkdir(exist_ok=True)
            sqlite_copiar(ruta, destino / 'gaming' / ruta.name)


def copiar_referencias(cfg, origen):
    """Las rutas relativas de recursos existentes pasan a apuntar a su origen."""
    for bloque, claves in {'salida': ('python', 'codigo', 'referencia', 'python_kokoro', 'kokoro_rubberband'),
                           'voz': ('faster_python', 'faster_modelo'),
                           'avatar': ('modelo', 'runtime')}.items():
        datos = cfg.get(bloque, {})
        if not isinstance(datos, dict):
            continue
        for k in claves:
            valor = datos.get(k)
            if isinstance(valor, str) and valor:
                p = Path(valor).expanduser()
                if not p.is_absolute() and (origen / p).exists():
                    datos[k] = str((origen / p).resolve())
    return cfg


def evento(ruta, codigo, salida=None):
    if codigo not in EVENTOS:
        return
    ruta = Path(ruta)
    if ruta.exists() and ruta.stat().st_size > 128_000:
        os.replace(ruta, ruta.with_suffix('.anterior'))
    fila = dict(fecha=datetime.now(timezone.utc).isoformat(timespec='seconds'), evento=codigo)
    if type(salida) is int:
        fila['salida'] = salida
    with ruta.open('a', encoding='utf-8') as f:
        f.write(json.dumps(fila) + '\n')


def eventos_exportables(ruta):
    resultado = []
    if Path(ruta).is_file():
        with open(ruta, encoding='utf-8', errors='replace') as f:
            for linea in f:
                try:
                    e = json.loads(linea)
                    if e.get('evento') not in EVENTOS:
                        continue
                    fecha = datetime.fromisoformat(e['fecha']).astimezone(timezone.utc).date().isoformat()
                    campos = dict(fecha=fecha, evento=e['evento'])
                    if type(e.get('salida')) is int:
                        campos['salida'] = e['salida']
                    resultado.append(campos)
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
    return resultado[-200:]


_ACCESO = """
$ErrorActionPreference = 'Stop'
$w = New-Object -ComObject WScript.Shell
$l = $w.CreateShortcut($env:REMIA_LINK)
if (Test-Path -LiteralPath $env:REMIA_LINK) {
    if ($l.Arguments -ne $env:REMIA_ARGS) { exit 19 }
}
if ($env:REMIA_LINK_ACCION -eq 'quitar') {
    if (Test-Path -LiteralPath $env:REMIA_LINK) { Remove-Item -LiteralPath $env:REMIA_LINK }
} else {
    $l.TargetPath = $env:REMIA_TARGET
    $l.Arguments = $env:REMIA_ARGS
    $l.WorkingDirectory = $env:REMIA_TRABAJO
    $l.Description = 'RemIA 1.0'
    $l.Save()
}
"""


class Instalacion:
    def __init__(self, raiz, escritorio=None, inicio=None):
        self.raiz = Path(raiz).resolve()
        self.datos = self.raiz / 'datos'
        self.estado = self.raiz / 'instalacion.json'
        self.escritorio = Path(escritorio or self._carpeta(0x10))
        self.inicio = Path(inicio or self._carpeta(0x07))
        self.programas = self.raiz / 'versiones'

    @staticmethod
    def _carpeta(csidl):
        import ctypes

        destino = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, destino) != 0:
            raise RuntimeError('Windows no pudo localizar la carpeta de accesos directos.')
        return destino.value

    def leer(self):
        if not self.estado.is_file():
            return {}
        estado = json_leer(self.estado)
        generacion = estado.get('generacion')
        if estado.get('marca') != MARCA or not isinstance(generacion, str) or not re.fullmatch(r'[0-9a-f]{32}', generacion):
            raise ValueError('La carpeta no contiene una instalación administrada de RemIA.')
        return estado

    @contextmanager
    def operacion(self):
        self.raiz.mkdir(parents=True, exist_ok=True)
        if not self.estado.is_file():
            internos = {'versiones', 'datos', 'datos-restaurar', 'datos-anteriores', 'mantenimiento.lock',
                        'sesion.lock', 'sesion.json', 'instalador.py', 'conservar.json', 'Administrar RemIA.cmd'}
            if any(p.name not in internos for p in self.raiz.iterdir()):
                raise ValueError('Elige una carpeta vacía o una instalación de RemIA.')
            if self.datos.exists() and not (self.raiz / 'conservar.json').is_file():
                raise ValueError('La carpeta contiene datos sin una marca de instalación.')
        if any(p.exists() and p.resolve() != p for p in (self.datos, self.programas)):
            raise ValueError('La instalación contiene una redirección de carpetas.')
        with bloqueo(self.raiz / 'mantenimiento.lock'), bloqueo(self.raiz / 'sesion.lock'):
            self._recuperar_datos()
            yield self.leer()

    def _recuperar_datos(self):
        anterior = self.raiz / 'datos-anteriores'
        nuevo = self.raiz / 'datos-restaurar'
        if not self.datos.exists() and anterior.exists():
            anterior.rename(self.datos)
        eliminar_arbol(self.raiz, nuevo)
        eliminar_arbol(self.raiz, anterior)

    def _administrador(self, python):
        (self.raiz / 'Administrar RemIA.cmd').write_text(
            '@echo off\r\nif exist "%~dp0instalador.py" '
            f'"{python.replace("%", "%%")}" -B "%~dp0instalador.py"\r\n', encoding='utf-8')

    def _atajo(self, carpeta, python, quitar=False):
        archivo = carpeta / 'RemIA 1.0.lnk'
        if quitar and not archivo.exists():
            return
        carpeta.mkdir(parents=True, exist_ok=True)
        python = Path(python)
        grafico = python.with_name('pythonw.exe')
        env = dict(os.environ, REMIA_LINK=str(archivo),
                   REMIA_ARGS=subprocess.list2cmdline([str(self.raiz / 'instalador.py'),
                                                       '--raiz', str(self.raiz), 'abrir']),
                   REMIA_TARGET=str(grafico if grafico.is_file() else python),
                   REMIA_TRABAJO=str(self.raiz), REMIA_LINK_ACCION='quitar' if quitar else 'crear')
        ps = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        proceso = subprocess.run([str(ps), '-NoProfile', '-NonInteractive', '-Command', _ACCESO],
                                 env=env, capture_output=True, timeout=10, creationflags=SIN_VENTANA)
        if proceso.returncode == 19:
            raise ValueError('Ya existe un acceso directo de RemIA 1.0 que pertenece a otra instalación.')
        if proceso.returncode:
            raise OSError('Windows no pudo administrar el acceso directo.')

    def instalar(self, fuente, python, qt='', recursos='', auto=None, migrar=False):
        fuente = Path(fuente).resolve(strict=True)
        recursos = Path(recursos or fuente).resolve()
        qt = str(Path(qt).resolve()) if qt else ''
        d = deteccion(python, qt)
        if not d['python'] or d['python'][:2] < [3, 10] or not d['qt']:
            raise ValueError('Se necesita Python 3.10 o posterior con Tk y PySide6/Qt Quick compatible.')
        with self.operacion() as anterior:
            nombre = uuid.uuid4().hex
            self.programas.mkdir(exist_ok=True)
            destino = self.programas / nombre
            destino.mkdir()
            try:
                for original, rel in archivos_programa(fuente):
                    copia = destino / rel
                    copia.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(original, copia)
                for requerido in ('rem/grafica.py', 'rem/config.py', 'rem/qml/Main.qml'):
                    if not (destino / requerido).is_file():
                        raise ValueError('El paquete de RemIA está incompleto.')
                estado = dict(marca=MARCA, version=VERSION, generacion=nombre,
                              anterior=anterior.get('generacion'), python=str(Path(python).resolve()),
                              qt=qt, recursos=str(recursos),
                              auto=anterior.get('auto', False) if auto is None else auto)
                if anterior:
                    estado['runtime_anterior'] = {k: anterior[k] for k in ('version', 'python', 'qt', 'recursos')}
                prueba = subprocess.run([str(python), '-B', '-c', 'import rem.grafica'], cwd=destino,
                                        env=entorno(estado), capture_output=True, timeout=18,
                                        creationflags=SIN_VENTANA)
                if prueba.returncode:
                    raise ValueError('El paquete y las dependencias no han superado la prueba de arranque.')
                json_guardar(self.raiz / 'conservar.json', {'marca': MARCA})
                if not self.datos.exists():
                    self.datos.mkdir()
                    if migrar and (recursos / 'datos/config.json').is_file():
                        try:
                            instantanea(recursos / 'datos', self.datos)
                            cfg = self.datos / 'config.json'
                            json_guardar(cfg, copiar_referencias(json_leer(cfg), recursos))
                        except BaseException:
                            eliminar_arbol(self.raiz, self.datos)
                            raise
                if Path(__file__).resolve() != self.raiz / 'instalador.py':
                    tmp = self.raiz / 'instalador.tmp'
                    shutil.copyfile(__file__, tmp)
                    os.replace(tmp, self.raiz / 'instalador.py')
                self._administrador(estado['python'])
                self._atajo(self.escritorio, python)
                self._atajo(self.inicio, python, quitar=not estado['auto'])
                json_guardar(self.estado, estado)
            except BaseException:
                eliminar_arbol(self.raiz, destino)
                if anterior:
                    try:
                        self._administrador(anterior['python'])
                        self._atajo(self.escritorio, anterior['python'])
                        self._atajo(self.inicio, anterior['python'], quitar=not anterior.get('auto', False))
                    except (OSError, ValueError, subprocess.SubprocessError):
                        pass
                else:
                    for carpeta in (self.escritorio, self.inicio):
                        try:
                            self._atajo(carpeta, python, quitar=True)
                        except (OSError, ValueError, subprocess.SubprocessError):
                            pass
                raise
            for carpeta in self.programas.iterdir():
                if re.fullmatch(r'[0-9a-f]{32}', carpeta.name) and carpeta.name not in (nombre, estado['anterior']):
                    eliminar_arbol(self.raiz, carpeta)
            return estado

    def arranque(self, activado):
        with self.operacion() as estado:
            if not estado:
                raise ValueError('Instala RemIA primero.')
            self._atajo(self.inicio, estado['python'], quitar=not activado)
            json_guardar(self.estado, dict(estado, auto=activado))

    def retroceder(self):
        with self.operacion() as estado:
            anterior = estado.get('anterior')
            if not anterior or not re.fullmatch(r'[0-9a-f]{32}', anterior) or not (self.programas / anterior).is_dir():
                raise ValueError('No hay una versión anterior conservada.')
            previo = {k: estado[k] for k in ('version', 'python', 'qt', 'recursos')}
            nuevo = dict(estado, generacion=anterior, anterior=estado['generacion'])
            nuevo.update(estado.get('runtime_anterior', {}))
            nuevo['runtime_anterior'] = previo
            self._administrador(nuevo['python'])
            self._atajo(self.escritorio, nuevo['python'])
            self._atajo(self.inicio, nuevo['python'], quitar=not nuevo.get('auto', False))
            json_guardar(self.estado, nuevo)

    def copia(self, archivo):
        archivo = Path(archivo)
        if archivo.resolve().is_relative_to(self.raiz):
            raise ValueError('Guarda la copia fuera de la instalación.')
        with self.operacion():
            if not self.datos.is_dir():
                raise ValueError('Todavía no hay datos que respaldar.')
            with tempfile.TemporaryDirectory() as t:
                carpeta = Path(t)
                instantanea(self.datos, carpeta)
                json_guardar(carpeta / 'copia.json', {'formato': 1})
                fd, nombre = tempfile.mkstemp(dir=archivo.parent, suffix='.tmp')
                os.close(fd)
                try:
                    with zipfile.ZipFile(nombre, 'w', zipfile.ZIP_DEFLATED) as z:
                        for p in carpeta.rglob('*'):
                            if p.is_file():
                                z.write(p, p.relative_to(carpeta).as_posix())
                    os.replace(nombre, archivo)
                finally:
                    Path(nombre).unlink(missing_ok=True)

    def restaurar(self, archivo):
        nuevo, viejo = self.raiz / 'datos-restaurar', self.raiz / 'datos-anteriores'
        with self.operacion():
            nuevo.mkdir()
            try:
                with zipfile.ZipFile(archivo) as z:
                    miembros = z.infolist()
                    nombres = {m.filename for m in miembros}
                    if (len(miembros) != len(nombres) or len(miembros) > 128 or 'copia.json' not in nombres
                            or sum(m.file_size for m in miembros) > 1_000_000_000):
                        raise ValueError('Copia inválida o demasiado grande.')
                    for m in miembros:
                        n = m.filename
                        if n not in JSON_DATOS | {'copia.json', 'memoria.sqlite3'} and not re.fullmatch(
                                r'gaming/[0-9a-f]{64}\.sqlite3', n):
                            raise ValueError('La copia contiene archivos fuera del formato admitido.')
                        p = nuevo / n
                        p.parent.mkdir(exist_ok=True)
                        with z.open(m) as origen, p.open('xb') as destino:
                            shutil.copyfileobj(origen, destino)
                if json_leer(nuevo / 'copia.json').get('formato') != 1:
                    raise ValueError('Formato de copia desconocido.')
                (nuevo / 'copia.json').unlink()
                for p in nuevo.iterdir():
                    if p.name in JSON_DATOS:
                        json_leer(p)
                cfg = nuevo / 'config.json'
                if cfg.exists():
                    contenido = json_leer(cfg)
                    if isinstance(contenido.get('memoria'), dict):
                        contenido['memoria']['ruta'] = 'memoria.sqlite3'
                        json_guardar(cfg, contenido)
                for p in nuevo.rglob('*.sqlite3'):
                    with sqlite3.connect(p.resolve().as_uri() + '?mode=ro', uri=True) as db:
                        if db.execute('PRAGMA quick_check').fetchone() != ('ok',):
                            raise ValueError('La copia contiene una base de memoria dañada.')
                    db.close()
                if self.datos.exists():
                    def omitir(carpeta, nombres):
                        rel = Path(carpeta).relative_to(self.datos)
                        if rel == Path('.'):
                            return set(nombres) & (JSON_DATOS | {'memoria.sqlite3', 'memoria.sqlite3-wal',
                                                                 'memoria.sqlite3-shm', 'memoria.sqlite3-journal'})
                        if rel == Path('gaming'):
                            return {n for n in nombres if re.fullmatch(r'[0-9a-f]{64}\.sqlite3(?:-wal|-shm|-journal)?', n)}
                        return set()
                    shutil.copytree(self.datos, nuevo, dirs_exist_ok=True, ignore=omitir, symlinks=True)
                    self.datos.rename(viejo)
                nuevo.rename(self.datos)
            finally:
                self._recuperar_datos()

    def desinstalar(self, conservar=True):
        with self.operacion() as estado:
            if not estado:
                raise ValueError('No hay una instalación de RemIA que retirar.')
            for carpeta in (self.escritorio, self.inicio):
                self._atajo(carpeta, estado['python'], quitar=True)
            eliminar_arbol(self.raiz, self.programas)
            if not conservar:
                eliminar_arbol(self.raiz, self.datos)
                (self.raiz / 'conservar.json').unlink(missing_ok=True)
            (self.raiz / 'sesion.json').unlink(missing_ok=True)
            self.estado.unlink()
            (self.raiz / 'Administrar RemIA.cmd').unlink(missing_ok=True)
            (self.raiz / 'instalador.py').unlink(missing_ok=True)
        for nombre in ('mantenimiento.lock', 'sesion.lock'):
            try:
                (self.raiz / nombre).unlink(missing_ok=True)
            except OSError:
                pass
        if not conservar:
            try:
                self.raiz.rmdir()
            except OSError:
                pass

    def diagnostico(self, salida):
        if Path(salida).resolve().is_relative_to(self.raiz):
            raise ValueError('Guarda el diagnóstico fuera de la instalación.')
        estado = self.leer()
        info = deteccion(estado.get('python', sys.executable), estado.get('qt', ''), estado.get('recursos', ''))
        eventos = self.datos / 'errores_rc.jsonl'
        json_guardar(salida, dict(formato=1, version=VERSION, dependencias=info,
                                  eventos=eventos_exportables(eventos.with_suffix('.anterior'))
                                  + eventos_exportables(eventos)))

    def abrir(self, normal=False, prueba=False):
        with bloqueo(self.raiz / 'mantenimiento.lock'):
            self._recuperar_datos()
            estado = self.leer()
            if not estado:
                raise ValueError('RemIA todavía no está instalada.')
            marca = self.raiz / 'sesion.json'
            bitacora = self.datos / 'errores_rc.jsonl'
            with bloqueo(self.raiz / 'sesion.lock'):
                seguro = marca.exists() and not normal
                json_guardar(marca, {'pendiente': True})
                evento(bitacora, 'recuperacion' if seguro else 'inicio')
            try:
                cmd = [estado['python'], '-B', str(self.raiz / 'instalador.py'),
                       '--raiz', str(self.raiz), '--hijo']
                if prueba:
                    cmd.append('--prueba-arranque')
                resultado = subprocess.run(cmd, cwd=self.programas / estado['generacion'],
                                           env=entorno(estado, self.datos, seguro), stdin=subprocess.DEVNULL,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                           creationflags=SIN_VENTANA)
            except OSError:
                evento(bitacora, 'error_inicio')
                raise RuntimeError('No se pudo iniciar Python. Revisa la instalación.') from None
            if resultado.returncode == 0:
                marca.unlink(missing_ok=True)
            else:
                evento(bitacora, 'salida_anormal', resultado.returncode)
                if not sys.stderr:
                    raise RuntimeError('RemIA se cerró de forma inesperada. Vuelve a abrir para iniciar en recuperación.')
            return resultado.returncode


def ejecutar_app(raiz, prueba=False):
    import threading

    log = Path(os.environ['REMIA_DIAGNOSTICO'])
    sys.excepthook = lambda *_: evento(log, 'error_python')
    threading.excepthook = lambda _: evento(log, 'error_hilo')
    with bloqueo(Path(raiz) / 'sesion.lock'):
        sys.path.insert(0, str(Path.cwd()))
        try:
            from rem import grafica

            if prueba:
                from PySide6.QtCore import QTimer
                from PySide6.QtWidgets import QApplication

                app = QApplication([])
                QTimer.singleShot(500, app.quit)
            if os.environ.get('REMIA_MODO_SEGURO'):
                # El aviso es local y los ajustes en disco se conservan.
                mostrar = grafica.Ventana.show

                def show(ventana):
                    ventana.chat.agregar('Aviso', 'Recuperación de RemIA · Inicio sin avatar. '
                                         'Cierra y vuelve a abrir para recuperar la configuración habitual.')
                    mostrar(ventana)

                grafica.Ventana.show = show
            return grafica.main()
        except ImportError:
            evento(log, 'faltan_dependencias')
            return 2
        except Exception:
            evento(log, 'error_inicio')
            return 1


def origen_qt(recursos):
    candidato = Path(recursos) / '.venv/live2d_web'
    return str(candidato) if (candidato / 'PySide6').is_dir() else ''


def detectar_python(qt, recursos):
    """Prioriza el intérprete actual y comprueba los registrados si Qt no es compatible."""
    mejor = deteccion(sys.executable, qt, recursos)
    if mejor['qt'] and mejor['python'][:2] >= [3, 10]:
        return sys.executable, mejor
    candidatos = [shutil.which(n) for n in ('python3.15', 'python3.14', 'python3.13', 'python')]
    if py := shutil.which('py'):
        try:
            salida = subprocess.check_output([py, '-0p'], timeout=4, text=True, creationflags=SIN_VENTANA)
            for linea in salida.splitlines():
                m = re.search(r'\s([A-Z]:\\.+\.exe)\s*$', linea, re.I)
                if m:
                    candidatos.append(m[1])
        except (OSError, subprocess.SubprocessError):
            pass
    vistos = {Path(sys.executable).resolve()}
    for candidato in candidatos:
        if not candidato:
            continue
        ruta = Path(candidato).resolve()
        if ruta in vistos or 'windowsapps' in {p.lower() for p in ruta.parts}:
            continue
        vistos.add(ruta)
        info = deteccion(ruta, qt, recursos)
        if info['qt'] and info['python'][:2] >= [3, 10]:
            return str(ruta), info
    return sys.executable, mejor


def paquete(fuente, salida):
    fuente, salida = Path(fuente), Path(salida)
    entradas = list(archivos_programa(fuente))
    extras = ('Instalar RemIA.cmd', 'windows/instalador.py', 'RELEASE.md')
    with zipfile.ZipFile(salida, 'w', zipfile.ZIP_DEFLATED) as z:
        for ruta, rel in entradas:
            z.write(ruta, rel.as_posix())
        for n in extras:
            z.write(fuente / n, n)


def asistente(inst, fuente):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title('RemIA 1.0 · Asistente para Windows')
    root.minsize(660, 480)
    panel = ttk.Frame(root, padding=22)
    panel.pack(fill='both', expand=True)
    instalado = inst.leer()
    disponibles = (fuente / 'rem/grafica.py').is_file()
    recursos = tk.StringVar(value=instalado.get('recursos', str(fuente)))
    qt = tk.StringVar(value=instalado.get('qt', origen_qt(recursos.get())))
    auto = tk.BooleanVar(value=instalado.get('auto', False))
    migrar = tk.BooleanVar(value=(Path(recursos.get()) / 'datos/config.json').is_file() and not instalado)
    estado = tk.StringVar()
    ttk.Label(panel, text='RemIA 1.0 RC1', font=('Segoe UI', 20, 'bold')).pack(anchor='w')
    ttk.Label(panel, text='Instalación local y mantenimiento', padding=(0, 2, 0, 12)).pack(anchor='w')

    def ejecutar(fn):
        root.configure(cursor='wait')
        root.update_idletasks()
        try:
            fn()
            return True
        except (OSError, ValueError, RuntimeError, sqlite3.Error, zipfile.BadZipFile, subprocess.SubprocessError) as e:
            messagebox.showerror('RemIA', str(e), parent=root)
            return False
        finally:
            root.configure(cursor='')

    def revisar():
        _, info = detectar_python(qt.get(), recursos.get())
        version = '.'.join(map(str, info['python'])) if info['python'] else 'no disponible'
        texto = 'Ollama activo' if info['ollama_activo'] else 'Ollama instalado, servicio inactivo' if info['ollama'] else 'Ollama no detectado'
        estado.set(f"Python {version} · Qt {info['qt'] or 'no disponible'} · {texto}\n"
                   f"CUDA/NVIDIA {'detectada' if info['cuda'] else 'no detectada'} · "
                   f"micrófono {'disponible' if info['microfono'] else 'opcional, sin dependencia'} · "
                   f"WebEngine {'disponible' if info['web'] else 'opcional, sin dependencia'}\n"
                   + ' · '.join(f"{n} {'detectado' if info[k] else 'sin detectar'}"
                                for n, k in (('Kokoro', 'kokoro'), ('Whisper', 'whisper'), ('Live2D', 'live2d'))))

    def elegir():
        ruta = filedialog.askdirectory(parent=root, title='Carpeta con entornos y modelos instalados')
        if ruta:
            recursos.set(ruta)
            qt.set(origen_qt(ruta))
            migrar.set((Path(ruta) / 'datos/config.json').is_file() and not inst.leer())
            ejecutar(revisar)

    ttk.Label(panel, textvariable=estado, padding=(0, 0, 0, 10), wraplength=610).pack(anchor='w')
    ttk.Label(panel, text='Carpeta de recursos existentes').pack(anchor='w')
    fila = ttk.Frame(panel)
    fila.pack(fill='x', pady=(2, 8))
    ttk.Entry(fila, textvariable=recursos).pack(side='left', fill='x', expand=True)
    ttk.Button(fila, text='Elegir…', command=elegir).pack(side='left', padx=(7, 0))
    ttk.Label(panel, text='Carpeta de PySide6, si se instaló fuera de Python').pack(anchor='w')
    ttk.Entry(panel, textvariable=qt).pack(fill='x', pady=(2, 8))
    ttk.Checkbutton(panel, text='Iniciar RemIA al iniciar sesión en Windows', variable=auto).pack(anchor='w')
    ttk.Checkbutton(panel, text='Importar copia de ajustes, memoria y perfiles en la primera instalación',
                    variable=migrar).pack(anchor='w')

    def instalar():
        def aplicar():
            python, _ = detectar_python(qt.get(), recursos.get())
            inst.instalar(fuente, python, qt.get(), recursos.get(), bool(auto.get()), bool(migrar.get()))
        if ejecutar(aplicar):
            messagebox.showinfo('RemIA', 'Instalación lista. Usa RemIA 1.0 en el Escritorio.', parent=root)

    def archivo(modo, extension, nombre=''):
        dialogo = filedialog.asksaveasfilename if modo == 'guardar' else filedialog.askopenfilename
        return dialogo(parent=root, defaultextension=extension, initialfile=nombre,
                       filetypes=[(extension.upper().lstrip('.'), '*' + extension)])

    def respaldo():
        ruta = archivo('guardar', '.zip', 'RemIA-copia.zip')
        if ruta and messagebox.askokcancel('Copia privada', 'La copia contiene tus ajustes y recuerdos. '
                                          'Guárdala en un lugar privado.', parent=root):
            ejecutar(lambda: inst.copia(ruta))

    def restaurar():
        ruta = archivo('abrir', '.zip')
        if ruta and messagebox.askokcancel('Restaurar', 'Se sustituirán los ajustes, recuerdos y perfiles '
                                          'de esta instalación. Puedes crear una copia ahora y volver.', parent=root):
            ejecutar(lambda: inst.restaurar(ruta))

    def exportar():
        ruta = archivo('guardar', '.json', 'RemIA-diagnostico.json')
        if ruta:
            ejecutar(lambda: inst.diagnostico(ruta))

    def quitar():
        decision = messagebox.askyesnocancel('Desinstalar RemIA', '¿Quieres conservar los datos?\n\n'
                                             'Sí conserva los datos. No los elimina. Cancelar vuelve al asistente.',
                                             parent=root)
        if decision is not None and ejecutar(lambda: inst.desinstalar(decision)):
            root.destroy()

    botones = [
        ('Instalar o actualizar', instalar, disponibles),
        ('Guardar inicio automático', lambda: ejecutar(lambda: inst.arranque(bool(auto.get()))), bool(instalado)),
        ('Crear copia privada', respaldo, inst.datos.is_dir()),
        ('Restaurar copia', restaurar, bool(instalado)),
        ('Exportar diagnóstico', exportar, True),
        ('Volver a la versión anterior', lambda: ejecutar(inst.retroceder), bool(instalado.get('anterior'))),
        ('Desinstalar', quitar, bool(instalado)),
        ('Volver a detectar', lambda: ejecutar(revisar), True),
    ]
    rejilla = ttk.Frame(panel)
    rejilla.pack(fill='x', pady=(13, 0))
    for i, (titulo, orden, habilitado) in enumerate(botones):
        ttk.Button(rejilla, text=titulo, command=orden, state='normal' if habilitado else 'disabled').grid(
            row=i // 2, column=i % 2, sticky='ew', padx=4, pady=3)
    for c in (0, 1):
        rejilla.columnconfigure(c, weight=1)
    root.after(50, lambda: ejecutar(revisar))
    root.mainloop()


def main():
    ap = argparse.ArgumentParser(description='RemIA 1.0 · Instalación local')
    ap.add_argument('--raiz', type=Path, default=Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'RemIA-1.0')
    ap.add_argument('--escritorio', type=Path)
    ap.add_argument('--inicio', type=Path)
    ap.add_argument('--fuente', type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument('--recursos', type=Path)
    ap.add_argument('--qt')
    ap.add_argument('--auto', action=argparse.BooleanOptionalAction, default=None)
    ap.add_argument('--migrar', action='store_true')
    ap.add_argument('--borrar-datos', action='store_true')
    ap.add_argument('--normal', action='store_true')
    ap.add_argument('--hijo', action='store_true', help=argparse.SUPPRESS)
    ap.add_argument('--prueba-arranque', action='store_true', help=argparse.SUPPRESS)
    ap.add_argument('accion', nargs='?', default='asistente',
                    choices=['asistente', 'instalar', 'abrir', 'copia', 'restaurar', 'diagnostico',
                             'retroceder', 'desinstalar', 'empaquetar', 'detectar'])
    ap.add_argument('archivo', nargs='?', type=Path)
    args = ap.parse_args()
    if os.name != 'nt' and args.accion != 'empaquetar':
        ap.error('El instalador está diseñado para Windows.')
    if args.hijo:
        return ejecutar_app(args.raiz, args.prueba_arranque)
    if args.accion in ('copia', 'restaurar', 'diagnostico', 'empaquetar') and args.archivo is None:
        ap.error('Indica la ruta del archivo.')
    if args.accion == 'empaquetar':
        paquete(args.fuente, args.archivo)
        return 0
    inst = Instalacion(args.raiz, args.escritorio, args.inicio)
    try:
        if args.accion == 'asistente':
            asistente(inst, args.fuente)
        elif args.accion == 'abrir':
            return inst.abrir(args.normal, args.prueba_arranque)
        elif args.accion == 'detectar':
            recursos = args.recursos or args.fuente
            _, info = detectar_python(args.qt or origen_qt(recursos), recursos)
            print(json.dumps(info))
        elif args.accion == 'instalar':
            recursos = args.recursos or args.fuente
            qt = args.qt or origen_qt(recursos)
            python, _ = detectar_python(qt, recursos)
            inst.instalar(args.fuente, python, qt,
                          recursos, args.auto, args.migrar)
        elif args.accion == 'desinstalar':
            inst.desinstalar(not args.borrar_datos)
        elif args.accion == 'retroceder':
            inst.retroceder()
        else:
            getattr(inst, args.accion)(args.archivo)
    except (OSError, ValueError, RuntimeError, sqlite3.Error, zipfile.BadZipFile, subprocess.SubprocessError) as e:
        if sys.stderr:
            print(f'RemIA · {e}', file=sys.stderr)
        else:
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            messagebox.showerror('RemIA', str(e), parent=root)
            root.destroy()
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
