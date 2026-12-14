import json
import unittest

import pytest
import trio
from _pytest.raises import RaisesGroup

from constellationPy.client import ouvrir_client, Client
from tests.utils import Serveur, VRAI_SERVEUR


@pytest.fixture
def serveur(tmpdir):
    print("ici serveur")
    serveur = Serveur(dossier=tmpdir, mode="dév")
    print("ici serveur 1")
    serveur.__enter__()
    yield serveur
    serveur.__exit__()


async def test_action(serveur):
    print("ici test action")
    async with ouvrir_client() as client:
        print("ici test action 1")
        id_compte = await client.compte.obtIdCompte()
    assert isinstance(id_compte, str)


async def test_kebab_et_chameau(serveur):
    async with ouvrir_client() as client:
        id_kebab = await client.compte.obt_id_compte()
        id_chameau = await client.compte.obtIdCompte()
        assert id_kebab == id_chameau


@unittest.skipIf(VRAI_SERVEUR, "Test uniquement pour le faux serveur.")
async def test_sousmodule(serveur):
    async with ouvrir_client() as client:
        test = await client.ceci_est_un_test.de_sous_module()
    assert test == "C'est beau"


async def test_fonction_qui_nexiste_pas(serveur):
    with RaisesGroup(AttributeError):
        async with ouvrir_client() as client:
            await client.cette_fonction_nexiste_pas()


async def test_sousmodule_qui_nexiste_pas(serveur):
    with RaisesGroup(AttributeError):
        async with ouvrir_client() as client:
            await client.ce_module_nexiste_pas.ni_cette_fonction()


@unittest.skipIf(VRAI_SERVEUR, "Test uniquement pour le faux serveur.")
async def test_suivre(serveur):
    résultat = {}

    def traiter_résultat(x):
        résultat["x"] = x

    async with ouvrir_client() as client:
        oublier = await client.fonction_suivi(f=traiter_résultat)
        await client.changer_valeur_suivie(x=3)
        assert résultat["x"] == 3

        await oublier()
        await client.changer_valeur_suivie(x=2)
        assert résultat["x"] != 2


@unittest.skipIf(not VRAI_SERVEUR, "Test uniquement pour le vrai serveur.")
async def test_suivre_données(serveur):
    async with ouvrir_client() as client:
        id_bd = await client.bds.créerBd(licence="ODBl-1.0")
        id_tableau = await client.bds.ajouterTableau(id_bd=id_bd)

        id_col = await client.bds.tableaux.ajouterColonne(
            id_structure=id_bd, id_tableau=id_tableau
        )

        résultat = {}

        def f_suivre_données(éléments):
            print("éléments", éléments)
            if éléments and len(éléments):
                print("éléments ici", éléments)
                résultat["données"] = éléments
                assert éléments[0]["données"][id_col] == 123
                oublier_données()

        oublier_données = await client.bds.tableaux.suivreDonnées(
            id_structure=id_bd, id_tableau=id_tableau, f=f_suivre_données
        )
        await client.bds.tableaux.ajouterÉléments(id_structure=id_bd, id_tableau=id_tableau, éléments=[{id_col: 123}])

        assert résultat["élément"] is not None


@unittest.skipIf(not VRAI_SERVEUR, "Test uniquement pour le vrai serveur.")
async def test_obt_données_tableau(serveur):
    async with ouvrir_client() as client:
        id_bd = await client.bds.créerBd(licence="ODBl-1.0")
        id_tableau = await client.bds.ajouterTableau(id_bd=id_bd)

        id_var = await client.variables.créerVariable(catégorie="numérique")
        id_col = await client.bds.tableaux.ajouterColonne(
            id_structure=id_bd, id_tableau=id_tableau, id_variable=id_var
        )
        ids_éléments = await client.bds.tableaux.ajouterÉléments(
            id_structure=id_bd, id_tableau=id_tableau, éléments=[{id_col: 123}]
        )

        données = await client.obt_données_tableau(id_bd=id_bd, id_tableau=id_tableau)
    print(données)
    assert données == [
        {
            "données": {id_col: 123},
            "id": ids_éléments[0],
        }
    ]


@unittest.skipIf(not VRAI_SERVEUR, "Test uniquement pour le vrai serveur.")
async def test_obt_données_tableau_noms_colonnes(serveur):
    raise NotImplementedError


@unittest.skipIf(not VRAI_SERVEUR, "Test uniquement pour le vrai serveur.")
async def test_obt_données_tableau_format_pandas(serveur):
    raise NotImplementedError


@unittest.skipIf(not VRAI_SERVEUR, "Test uniquement pour le vrai serveur.")
async def test_obt_données_réseau(serveur):
    # async with ouvrir_client() as client:
    #     données = await client.obt_données_réseau("clef unique bd", "clef unique tableau")
    raise NotImplementedError
    # soimême.assertEqual(expected, result)


@unittest.skipIf(VRAI_SERVEUR, "Test uniquement pour le faux serveur.")
async def test_fonctions_retour(serveur):
    raise NotImplementedError


@unittest.skipIf(not VRAI_SERVEUR, "Test uniquement pour le vrai serveur.")
async def test_recherche():
    raise NotImplementedError


async def test_canal_erreurs(serveur):
    async def coroutine_client(pouponnière_, canal_envoie_erreur_):
        async with canal_envoie_erreur_:
            async with Client(pouponnière_) as client:
                await client.connecter(canal_envoie_erreur_)
                await client.cette_fonction_nexiste_pas()

    erreurs = []

    async def coroutine_erreurs(canal_reçoie_erreur_):
        async with canal_reçoie_erreur_:
            async for erreur in canal_reçoie_erreur_:
                erreurs.append(json.loads(erreur))

    async with trio.open_nursery() as pouponnière:
        canal_envoie_erreur, canal_reçoit_erreur = trio.open_memory_channel(0)

        pouponnière.start_soon(coroutine_client, pouponnière, canal_envoie_erreur)
        pouponnière.start_soon(coroutine_erreurs, canal_reçoit_erreur)

    assert len(erreurs) == 1
