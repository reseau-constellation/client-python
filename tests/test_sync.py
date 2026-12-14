import unittest

import pytest
from _pytest.raises import RaisesGroup

from src.constellationPy import ClientSync, fais_rien
from tests.utils import Serveur, VRAI_SERVEUR


@pytest.fixture
def serveur(tmpdir):
    serveur = Serveur(dossier=tmpdir, mode="dév")
    serveur.__enter__()
    yield serveur
    serveur.__exit__()

@pytest.fixture
def client(serveur):
    return ClientSync()

def test_action_sync(client):
    id_compte = client.compte.obtIdCompte()
    assert isinstance(id_compte, str)

@unittest.skipIf(VRAI_SERVEUR, "Test uniquement pour le faux serveur.")
def test_sousmodule(client):
    test = client.ceci_est_un_test.de_sous_module()
    assert test == "C'est beau"

def test_fonction_qui_nexiste_pas(client):
    with RaisesGroup(AttributeError):
        client.cette_fonction_nexiste_pas()

def test_sousmodule_qui_nexiste_pas(client):
    with RaisesGroup(AttributeError):
        client.ce_module_nexiste_pas.ni_cette_fonction()

@unittest.skipIf(VRAI_SERVEUR, "Test uniquement pour le faux serveur")
def test_suivre_sync(client):
    client.changer_valeur_suivie(x=3)
    résultat = client.fonction_suivi(f=fais_rien)
    assert résultat == 3

@unittest.skipIf(not VRAI_SERVEUR, "Test uniquement pour le vrai serveur")
def test_obt_données_tableau(client):
    id_bd = client.bds.créerBd(licence="ODBl-1.0")
    id_tableau = client.bds.ajouterTableau(id_bd=id_bd)

    id_var = client.variables.créerVariable(catégorie="numérique")
    id_col = client.bds.tableaux.ajouterColonne(
        id_structure=id_bd, id_tableau=id_tableau, id_variable=id_var
    )
    ids_éléments = client.bds.tableaux.ajouterÉléments(
        id_structure=id_bd, id_tableau=id_tableau, éléments=[{id_col: 123}]
    )
    données = client.obt_données_tableau(id_bd=id_bd, id_tableau=id_tableau)

    assert données == [
        {
            "données": {id_col: 123},
            "id": ids_éléments[0],
        }
    ]

@unittest.skipIf(not VRAI_SERVEUR, "Test uniquement pour le vrai serveur")
def test_obt_données_réseau(serveur):
    # client = ClientSync()
    # données = client.obt_données_réseau("clef unique bd", "clef unique tableau")
    # print(données)
    raise NotImplementedError
    # soimême.assertEqual(expected, result)
