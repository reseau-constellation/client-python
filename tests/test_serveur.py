import pytest

from constellationPy.client import ouvrir_client
from src.constellationPy.serveur import obtenir_contexte
from tests.utils import Serveur


async def test_détecter_port():
    port_serveur = 5005
    with Serveur(port_serveur):
        contexte = obtenir_contexte()
        assert contexte is not None and contexte.port == port_serveur


async def test_erreur_deux_serveurs():
    with pytest.raises(ConnectionError):
        with Serveur():
            with Serveur():
                pass


async def test_avec_contexte():
    port_serveur = 5005
    with Serveur(port_serveur):
        async with ouvrir_client() as client:
            port_client = client.port
            assert port_client == port_serveur


async def test_trouver_port_libre():
    with Serveur() as serveur:
        port_serveur = serveur.port
        contexte = obtenir_contexte()
        assert contexte is not None and port_serveur == contexte.port
