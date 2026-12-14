from __future__ import annotations

import inspect
import json
from contextlib import asynccontextmanager
from typing import (
    Optional,
    List,
    Any,
    Callable,
    Dict,
    Union,
    Tuple,
    Awaitable,
    AsyncGenerator,
)
from uuid import uuid4
import urllib.parse
import trio
import trio_websocket as tw

from .const import LIEN_RAPPORTAGE_ERREURS
from src.constellationPy.serveur import obtenir_contexte, InfosServeur
from .utils import (
    à_chameau,
    à_kebab,
    une_fois,
    fais_rien_asynchrone,
    une_fois_avec_oublier,
)


# Idée de https://stackoverflow.com/questions/48282841/in-trio-how-can-i-have-a-background-task-that-lives-as-long-as-my-object-does
@asynccontextmanager
async def ouvrir_client(port: Optional[int] = None) -> AsyncGenerator[Client, Any]:
    port = port or obtenir_contexte()
    async with trio.open_nursery() as pouponnière:
        async with Client(pouponnière, port) as client:
            await client.connecter()
            yield client


ErreurClientNonInitialisé = trio.ClosedResourceError(
    "Vous devez appeler `Client` ainsi:"
    "\n"
    "\nasync with trio.open_nursery() as pouponnière:"
    "\n\tasync with Client(pouponnière) as client:"
    "\n\t\tawait client.connecter()"
    "\n\t\tclient.faire_quelque_chose()  # par exemple"
    "\n\t\t..."
)


class Client(trio.abc.AsyncResource):
    def __init__(
        soimême,
        pouponnière: trio.Nursery,
        infos_serveur: Optional[InfosServeur] = None,
        _client_original: Optional[Client] = None,
        _liste_attributs: Optional[List[str]] = None,
    ):
        soimême.pouponnière = pouponnière
        soimême._client_original = _client_original or soimême
        soimême._infos_serveur = infos_serveur

        soimême._connexion: Optional[tw.WebSocketConnection] = None
        soimême._canaux: Optional[
            Tuple[trio.MemorySendChannel, trio.MemoryReceiveChannel]
        ] = None
        soimême._canal_erreurs: Optional[trio.MemorySendChannel] = None
        soimême._liste_attributs = _liste_attributs or []
        soimême._context_annuler_écoute: Optional[trio.CancelScope] = None

        soimême.erreurs: List[str] = []

    @property
    def infos_serveur(soimême) -> InfosServeur:
        # trouver les infos
        infos = soimême._infos_serveur or soimême._client_original._infos_serveur or obtenir_contexte()
        print("ici port client", infos)

        if infos is None:
            raise ValueError(
                "Vous devez ou bien lancer `Client` de l'intérieur d'un bloc `with Serveur()...`, "
                "ou bien spécifier le numéro de port et le code secret lors de son instantiation : "
                "`Client(infos_serveur=InfosServeur(port=5123, codeSecret=\"...\"))`."
            )
        return infos

    @property
    def port(soimême) -> int:
        return soimême.infos_serveur.port

    @property
    def codeSecret(soimême) -> str:
        return soimême.infos_serveur.codeSecret

    @property
    def connexion(soimême) -> tw.WebSocketConnection:
        connexion = soimême._client_original._connexion
        if not connexion:
            raise ErreurClientNonInitialisé
        return connexion

    @connexion.setter
    def connexion(soimême, val):
        soimême._client_original._connexion = val

    @property
    def canaux(soimême) -> Tuple[trio.MemorySendChannel, trio.MemoryReceiveChannel]:
        canaux = soimême._client_original._canaux
        if not canaux:
            raise ErreurClientNonInitialisé
        return canaux

    @canaux.setter
    def canaux(soimême, val):
        soimême._client_original._canaux = val

    @property
    def canal_envoie(soimême) -> trio.MemorySendChannel:
        return soimême.canaux[0]

    @property
    def canal_réception(soimême) -> trio.MemoryReceiveChannel:
        return soimême.canaux[1]

    @property
    def canal_erreurs(soimême) -> trio.MemorySendChannel:
        return soimême._client_original._canal_erreurs

    async def connecter(
        soimême, canal_erreurs: Optional[trio.MemorySendChannel] = None
    ):
        # établir le canal pour les erreurs éventuelles
        soimême._canal_erreurs = canal_erreurs
        print("ici connecter", soimême.port, soimême.codeSecret)
        # établir la connexion
        url = f"ws://localhost:{soimême.port}?code={urllib.parse.quote(soimême.codeSecret)}"
        print(url)
        soimême.connexion = await tw.connect_websocket_url(soimême.pouponnière, url)

        # démarrer l'écoute
        soimême.canaux = trio.open_memory_channel(0)
        soimême._context_annuler_écoute = await soimême.pouponnière.start(
            soimême._écouter
        )

    async def aclose(soimême):
        print("On ferme tout")
        if soimême is not soimême._client_original:
            return

        if soimême._context_annuler_écoute:
            soimême._context_annuler_écoute.cancel()

        if soimême._connexion:
            await soimême._connexion.aclose()
            soimême._connexion = None

    async def _écouter(soimême, task_status=trio.TASK_STATUS_IGNORED):
        with trio.CancelScope() as _context:
            task_status.started(_context)
            async with soimême.canal_envoie as canal_envoie:
                while True:
                    try:
                        message = await soimême.connexion.get_message()
                    except tw.ConnectionClosed:
                        break
                    m_json = json.loads(message)
                    print("Message reçu par écouter: ", m_json)
                    type_ = m_json["type"]

                    if type_ == "suivre":
                        m_json["résultat"] = m_json.pop("données")
                        await canal_envoie.send(json.dumps(m_json, ensure_ascii=False))

                    elif type_ == "suivrePrêt":
                        await canal_envoie.send(json.dumps(m_json, ensure_ascii=False))

                    elif type_ == "action":
                        await canal_envoie.send(json.dumps(m_json, ensure_ascii=False))

                    elif type_ == "erreur":
                        await canal_envoie.send(json.dumps(m_json, ensure_ascii=False))
                        # On rapporte ici uniquement les erreurs génériques (non spécifiques à une requête)
                        if "idRequête" in m_json and soimême.canal_erreurs:
                            m = {"erreur": m_json["erreur"]}
                            print("erreure envoyée : ", m)
                            await soimême.canal_erreurs.send(json.dumps(m, ensure_ascii=False))

                        soimême._erreur(m_json["erreur"])

                    else:
                        soimême._erreur(f"Type inconnu {type_} dans message {m_json}")

    def _erreur(soimême, e: str) -> None:
        print("erreur reçue : ", e)
        soimême.erreurs.insert(0, e)

        # On envoie les erreurs au canal s'il existe. Sinon, on arrête l'exécution.
        if not soimême.canal_erreurs:
            if isinstance(e, str) and "n'existe pas" in e:
                raise AttributeError(e)
            else:
                raise RuntimeError(e)

    async def _envoyer_message(soimême, message: Dict) -> None:
        await soimême.connexion.send_message(json.dumps(message, ensure_ascii=False))

    async def _appeler_fonction_action(
        soimême, idRequête: str, adresse_fonction: List[str], args: Dict[str, Any]
    ) -> Any:
        message = {
            "type": "action",
            "idRequête": idRequête,
            "fonction": adresse_fonction,
            "args": args,
        }
        print("_appeler_fonction_action", adresse_fonction)
        await soimême._envoyer_message(message)
        print("On attend le résultat de : ", message)
        val = await soimême._attendre_message(idRequête, soimême.canal_réception.clone())

        if val and val["type"] == "action":
            return val["résultat"] if "résultat" in val else None
        else:
            soimême._erreur(
                json.dumps(val, ensure_ascii=False, indent=2)
                + "Avez-vous utilisés les bons arguments pour la fonction que vous venez d'appeler ?. \n"
                "Le serveur local Constellation semble être en grève. \n"
                "Si les négotiations n'aboutissent pas, n'hésitez pas à "
                "nous demander de l'aide :\n"
                f"\t{LIEN_RAPPORTAGE_ERREURS}"
            )

    async def _appeler_fonction_suivre(
        soimême,
        idRequête: str,
        adresse_fonction: List[str],
        args: Dict[str, any],
        nom_arg_fonction: str,
    ) -> Union[
        Callable[[], Awaitable[None]], Dict[str, Callable[[Any], Awaitable[None]]]
    ]:

        f = args.pop(nom_arg_fonction)
        args = {c: v for c, v in args.items() if not callable(v)}
        if any(callable(v) for v in args.values()):
            soimême._erreur("Plus d'un argument est une fonction.")
            return fais_rien_asynchrone

        message = {
            "type": "suivre",
            "idRequête": idRequête,
            "fonction": adresse_fonction,
            "args": args,
            "nomArgFonction": nom_arg_fonction,
        }

        # https://stackoverflow.com/questions/60674136/python-how-to-cancel-a-specific-task-spawned-by-a-nursery-in-python-trio
        # https://trio.readthedocs.io/en/stable/reference-core.html#trio.CancelScope
        prêt = {"statut": False}

        async def _suiveur(canal, task_status=trio.TASK_STATUS_IGNORED):
            print("suiveur")
            with trio.CancelScope() as _context:
                task_status.started(_context)
                async with canal:
                    async for val in canal:
                        val = json.loads(val)
                        print("val", val)
                        if "idRequête" in val and val["idRequête"] == idRequête:
                            if val["type"] == "suivrePrêt":
                                prêt["statut"] = val
                            elif val["type"] == "suivre":
                                print("message suivi reçu !", val["résultat"])
                                if inspect.iscoroutinefunction(f):
                                    soimême.pouponnière.start_soon(f, val["résultat"])
                                else:
                                    f(val["résultat"])

        context = await soimême.pouponnière.start(
            _suiveur, soimême.canal_réception.clone()
        )
        await soimême._envoyer_message(message)

        async def f_oublier():
            message_oublier = {
                "type": "oublier",
                "idRequête": idRequête,
            }
            await soimême._envoyer_message(message_oublier)
            context.cancel()

        while not prêt["statut"]:
            await soimême._attendre_message(idRequête, soimême.canal_réception.clone(), "suivrePrêt")

        print(prêt)
        fonctions_retour = prêt["statut"]
        print("fonctions_retour", fonctions_retour)

        def générer_f_retour(nom: str):
            def f_retour(*args_):
                message_retour = {
                    "type": "retour",
                    "idRequête": idRequête,
                    "fonction": nom,
                    "args": args_,
                }
                soimême.pouponnière.start_soon(soimême._envoyer_message, message_retour)

            return f_retour

        if "fonctions" in fonctions_retour and fonctions_retour["fonctions"]:
            print("fonctions_retour", fonctions_retour)
            return {
                "oublier": f_oublier,
                **{fn: générer_f_retour(fn) for fn in fonctions_retour},
            }
        return f_oublier

    async def _attendre_message(soimême, idRequête: str, canal_réception, type_: Optional[str] = None):
        print("On attend le message : ", idRequête)
        async with canal_réception:
            async for val in canal_réception:
                message = json.loads(val)
                print("On a reçu un message : ", message, message["idRequête"], idRequête)
                if "idRequête" in message and message["idRequête"] == idRequête:
                    if message["type"] == "erreur":
                        soimême._erreur(message["erreur"])
                    if not type_ or message["type"] == type_:
                        return message

    async def obt_données_tableau(soimême, id_bd: str, id_tableau: str):
        async def f_suivi(f):
            return await soimême.bds.tableaux.suivre_données(id_structure=id_bd, id_tableau=id_tableau, f=f)

        return await une_fois_avec_oublier(f_suivi, soimême.pouponnière)

    async def obt_données_réseau(soimême, motclef_unique: str, nom_unique_tableau: str):
        async def f_async(f):
            return await soimême.réseau.suivre_données(
                motclef_unique, nom_unique_tableau, f
            )

        return await une_fois(f_async, soimême.pouponnière)

    async def __call__(soimême, **argsmc: Any) -> Union[Any, Callable[[], None]]:

        idRequête = str(uuid4())
        nom_arg_fonction = next((c for c, v in argsmc.items() if callable(v)), None)
        adresse_fonction = [à_chameau(x) for x in soimême._liste_attributs]
        argsmc = {à_chameau(c): v for c, v in argsmc.items()}

        if nom_arg_fonction is not None:
            return await soimême._appeler_fonction_suivre(
                idRequête,
                adresse_fonction=adresse_fonction,
                args=argsmc,
                nom_arg_fonction=nom_arg_fonction,
            )
        else:
            return await soimême._appeler_fonction_action(
                idRequête, adresse_fonction=adresse_fonction, args=argsmc
            )

    def __getattr__(soimême, item):
        return Client(
            soimême.pouponnière,
            _client_original=soimême._client_original,
            _liste_attributs=soimême._liste_attributs + [à_kebab(item)],
        )
