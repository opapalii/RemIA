"""Reconoce en el micrófono el PCM que RemIA acaba de reproducir."""
import time
from .audio import TASA, _muestras


_PASO = 16  # 1 kHz: suficiente para comparar la forma de onda con un retardo breve.
_RETARDO = .4


def _banda(pcm):
    a = _muestras(pcm)
    return [sum(a[i:i + _PASO]) for i in range(0, len(a), _PASO)]


class Eco:
    def __init__(self):
        self._referencias = ()

    @staticmethod
    def preparar(muestras, tasa, canales):
        n = len(muestras) * 1000 // (tasa * canales)
        limites = [i * tasa // 1000 * canales for i in range(n + 1)]
        return [sum(muestras[a:b]) for a, b in zip(limites, limites[1:])]

    def iniciar(self, senal, ahora):
        energia = [0]
        for x in senal:
            energia.append(energia[-1] + x * x)
        self._referencias = (*self._referencias[-1:], (senal, energia, ahora, float("inf")))

    def terminar(self, ahora):
        if self._referencias:
            senal, energia, inicio, fin = self._referencias[-1]
            self._referencias = (*self._referencias[:-1], (senal, energia, inicio, min(fin, ahora)))

    def coincide(self, pcm, nivel, ahora=None):
        if not self._referencias or nivel < 100:
            return False
        ahora = time.monotonic() if ahora is None else ahora
        referencias = tuple(r for r in self._referencias if ahora <= r[3] + _RETARDO and r[0])
        if not referencias:
            return False
        micro = _banda(pcm)
        n = len(micro)
        energia = sum(x * x for x in micro)
        if not energia:
            return False
        minimo_coef = .36 * energia
        for senal, acumulada, inicio, fin in reversed(referencias):
            posicion = round((ahora - inicio) * TASA / _PASO) - n
            minimo = max(0, posicion - round(_RETARDO * TASA / _PASO))
            maximo = min(len(senal) - n, posicion + 20, round((fin - inicio) * 1000)
                         if fin != float("inf") else len(senal))
            for i in range(minimo, maximo + 1):
                producto = sum(x * y for x, y in zip(micro, senal[i:i + n]))
                if producto * producto > minimo_coef * (acumulada[i + n] - acumulada[i]):
                    return True
        return False
