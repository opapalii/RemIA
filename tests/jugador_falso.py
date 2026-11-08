"""Reproductor FALSO: apunta la ruta que le piden en $FAKE_PLAYER_LOG y espera $FAKE_PLAYER_SEG segundos."""
import os
import sys
import time

with open(os.environ["FAKE_PLAYER_LOG"], "a", encoding="utf-8") as f:
    f.write(sys.argv[-1] + "\n")
time.sleep(float(os.environ.get("FAKE_PLAYER_SEG", "0.05")))
