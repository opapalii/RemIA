"""Modelo del chat y envolvente de voz para Qt Quick."""
from html import escape

from PySide6.QtCore import Property, QAbstractListModel, QModelIndex, QTimer, Signal
from PySide6.QtGui import QTextCursor, QTextDocument, QTextFormat


def markdown(texto):
    documento = QTextDocument()
    documento.setMarkdown(texto, QTextDocument.MarkdownFeature.MarkdownDialectGitHub
                          | QTextDocument.MarkdownFeature.MarkdownNoHTML)
    imagenes = []
    bloque = documento.firstBlock()
    while bloque.isValid():
        for iterador in bloque:
            fragmento = iterador.fragment()
            formato = fragmento.charFormat()
            if formato.isImageFormat():
                alt = formato.stringProperty(QTextFormat.Property.ImageAltText)
                imagenes.append((fragmento.position(), fragmento.length(), alt or '[Imagen]'))
        bloque = bloque.next()
    for inicio, longitud, alt in reversed(imagenes):
        cursor = QTextCursor(documento)
        cursor.setPosition(inicio)
        cursor.setPosition(inicio + longitud, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(alt, QTextFormat(QTextFormat.FormatType.CharFormat).toCharFormat())
    html = documento.toHtml()
    return html[html.index('>', html.index('<body')) + 1:html.index('</body>')]


class Conversacion(QAbstractListModel):
    ultimaCambiada = Signal()
    roles = {257: b'autor', 258: b'mensaje', 259: b'formato', 260: b'conRecuerdos'}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.filas = []
        self.trazas_memoria = {}
        self.actual = None
        self.pendiente = ''
        self.enlaces_consulta = None
        self.timer = QTimer(self, interval=42, singleShot=True)
        self.timer.timeout.connect(self.volcar)

    def roleNames(self):
        return self.roles

    @Property('QVariantMap', notify=ultimaCambiada)
    def ultima(self):
        autor, texto, _ = self.filas[-1] if self.filas else ('RemIA', '', '')
        return dict(autor=autor, texto=texto, fila=len(self.filas))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.filas)

    def data(self, index, role):
        if index.isValid() and role in self.roles:
            if role == 260:
                return index.row() in self.trazas_memoria
            return self.filas[index.row()][role - 257]
        return None

    def agregar(self, autor, texto, formato=''):
        fila = len(self.filas)
        self.beginInsertRows(QModelIndex(), fila, fila)
        self.filas.append((autor, texto, formato))
        self.endInsertRows()
        self.ultimaCambiada.emit()
        return fila

    def iniciar_turno(self, texto):
        self.terminar()
        self.agregar('Tú', texto)

    def insertar(self, texto):
        self.pendiente += texto
        if self.actual is None:
            self.volcar()
        elif not self.timer.isActive():
            self.timer.start()

    def volcar(self):
        texto, self.pendiente = self.pendiente, ''
        if not texto:
            return
        if self.actual is None:
            self.actual = self.agregar('RemIA', texto)
        else:
            self.actualizar(self.filas[self.actual][1] + texto)

    def actualizar(self, texto, formato=''):
        self.filas[self.actual] = ('RemIA', texto, formato)
        indice = self.index(self.actual, 0)
        self.dataChanged.emit(indice, indice, [258, 259])
        self.ultimaCambiada.emit()

    def registrar_memoria(self, referencias, ruta):
        if referencias:
            self.volcar()
            if self.actual is not None:
                self.trazas_memoria[self.actual] = (referencias, ruta)
                indice = self.index(self.actual, 0)
                self.dataChanged.emit(indice, indice, [260])

    def terminar(self):
        self.timer.stop()
        self.volcar()
        if self.actual is not None:
            texto = self.filas[self.actual][1]
            if self.enlaces_consulta is None:
                formato = markdown(texto)
            else:
                lineas = [f'<a href="{escape(linea)}">{escape(linea)}</a>'
                          if linea in self.enlaces_consulta else escape(linea) for linea in texto.splitlines()]
                formato = '<div id="fuentesConsulta">' + '<br>'.join(lineas) + '</div>' if self.enlaces_consulta else ''
            self.actualizar(texto, formato)
            self.actual = None
        self.enlaces_consulta = None


class Envolvente:
    def __init__(self, reloj, al_cambiar, parent):
        self.reloj = reloj
        self.al_cambiar = al_cambiar
        self.nivel = 0.
        self.activa = False
        self.timer = QTimer(parent, interval=40)
        self.timer.timeout.connect(self.actualizar_nivel)

    def evento(self, evento):
        if evento.get('tipo') == 'inicio':
            self.muestras = evento.get('envolvente') or []
            self.paso = max(evento.get('paso_s', .02), .001)
            self.inicio = evento.get('t0', self.reloj())
            self.nivel = 0.
            self.activa = True
            if self.muestras:
                self.timer.start()
            else:
                self.timer.stop()
        elif evento.get('tipo') in ('fin', 'fin_fragmento', 'silencio'):
            self.activa = False
            self.timer.stop()
            self.nivel = 0.
        self.al_cambiar()

    def actualizar_nivel(self):
        indice = int(max(0, self.reloj() - self.inicio) / self.paso)
        if indice >= len(self.muestras):
            self.timer.stop()
            self.nivel = 0.
        else:
            self.nivel += (self.muestras[indice] - self.nivel) * .65
        self.al_cambiar()
