"""Permite arrancar Rem con:  python -m rem"""
import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
