"""
Comparación de nombres de alimentos.

La misma cosa se escribe de muchas maneras ("Tomate", "tomates", "TOMATE"), y
comparar los textos tal cual sacaba una línea de la compra por cada una.
"""

import re
import unicodedata

_VACIAS = {'de', 'del', 'la', 'el', 'los', 'las', 'y', 'con', 'en', 'al', 'a', 'para', 'un', 'una'}

# Lo que no se resuelve quitando la terminación.
_IRREGULARES = {
    'nueces': 'nuez', 'arroces': 'arroz', 'peces': 'pez', 'raices': 'raiz',
    # El catálogo los llama en italiano.
    'espagueti': 'spaghetti', 'espaguetis': 'spaghetti', 'espaghetti': 'spaghetti',
    'espaghetis': 'spaghetti', 'espaguettis': 'spaghetti', 'spaguetti': 'spaghetti',
    'beicon': 'bacon',
    # Lo mismo con dos nombres.
    'banana': 'platano', 'bananas': 'platano',
}


def sin_acentos(texto):
    descompuesto = unicodedata.normalize('NFKD', str(texto or '').lower())
    return ''.join(c for c in descompuesto if not unicodedata.combining(c))


def _singular(palabra):
    if palabra in _IRREGULARES:
        return _IRREGULARES[palabra]
    if len(palabra) > 4 and palabra.endswith('es') and palabra[-3] in 'lrn':
        return palabra[:-2]          # limones -> limon, coles -> col
    if len(palabra) > 3 and palabra.endswith('s'):
        return palabra[:-1]          # tomates -> tomate, huevos -> huevo
    return palabra


def palabras(texto):
    """Palabras con significado, sin acentos y en singular."""
    return [
        _singular(p) for p in re.findall(r'[a-z0-9]+', sin_acentos(texto))
        if p not in _VACIAS
    ]


def clave(texto):
    """Dos nombres con la misma clave son el mismo alimento."""
    return ' '.join(palabras(texto)) or sin_acentos(texto).strip()
