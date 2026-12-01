"""Reconoce en el micrófono el PCM que RemIA acaba de reproducir."""
import time
import wave

from .audio import TASA, _muestras, a_16k_mono


_PASO = 16  # 1 kHz: suficiente para comparar la forma de onda con un retardo breve.
_RETARDO = .4


def _banda(pcm):
    a = _muestras(pcm)
    return [sum(a[i:i + _PASO]) for i in range(0, len(a), _PASO)]


class Eco:
    def __init__(self):
        self._referencias = ()

    @staticmethod
    def preparar(ruta):
        try:
            with wave.open(str(ruta), "rb") as wav:
                if wav.getsampwidth() == 2:
                    return _banda(a_16k_mono(wav.readframes(wav.getnframes()),
                                             wav.getframerate(), wav.getnchannels()))
        except (OSError, EOFError, wave.Error):
            pass
        return []

    def iniciar(self, senal, ahora):
        self._referencias = (*self._referencias[-1:], (senal, ahora, float("inf")))

    def terminar(self, ahora):
        if self._referencias:
            senal, inicio, fin = self._referencias[-1]
            self._referencias = (*self._referencias[:-1], (senal, inicio, min(fin, ahora)))

    def coincide(self, pcm, nivel, ahora=None):
        if not self._referencias or nivel < 100:
            return False
        ahora = time.monotonic() if ahora is None else ahora
        for senal, inicio, fin in reversed(self._referencias):
            if ahora > fin + _RETARDO or not senal:
                continue
            micro = _banda(pcm)
            n = len(micro)
            energia = sum(x * x for x in micro)
            if not energia:
                return False
            posicion = round((ahora - inicio) * TASA / _PASO) - n
            minimo = max(0, posicion - round(_RETARDO * TASA / _PASO))
            maximo = min(len(senal) - n, posicion + 20, round((fin - inicio) * 1000)
                         if fin != float("inf") else len(senal))
            for i in range(minimo, maximo + 1):
                tramo = senal[i:i + n]
                producto = sum(x * y for x, y in zip(micro, tramo))
                if producto * producto > .36 * energia * sum(y * y for y in tramo):
                    return True
        return False
