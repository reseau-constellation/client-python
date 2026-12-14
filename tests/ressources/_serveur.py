import json
import sys

import click
import trio
from click_default_group import DefaultGroup
from pandas.core import flags
from trio_websocket import serve_websocket, ConnectionClosed, WebSocketConnection

try:
    from constellationPy import V_SERVEUR_NÉCESSAIRE
except ModuleNotFoundError:
    # Pour tests sur Ubuntu... pas sûr pourquoi ça ne fonctionne pas...
    V_SERVEUR_NÉCESSAIRE = "^0.1.0"

_données = {}


def erreur_fonction_non_définie(message):
    return {
        "type": "erreur",
        "idRequête": message["idRequête"],
        "erreur": f"Fonction `Client.{'.'.join(message['fonction'])}()` n'existe pas ou n'est pas une fonction.",
    }


async def envoyer_message_à_ws(message, ws: WebSocketConnection):
    await ws.send_message(json.dumps(message, ensure_ascii=False))


class Suiveur(object):
    def __init__(soimême):
        soimême.connexions = {}
        soimême.valeur = None

    async def suivre(soimême, idRequête, ws):
        soimême.connexions[idRequête] = ws
        await envoyer_message_à_ws(
            {"type": "suivre", "idRequête": idRequête, "données": soimême.valeur}, ws
        )

    def oublier(soimême, id):
        soimême.connexions.pop(id)

    async def changerValeur(soimême, val):
        soimême.valeur = val
        for idRequête, ws in soimême.connexions.items():
            await envoyer_message_à_ws(
                {"type": "suivre", "idRequête": idRequête, "données": soimême.valeur}, ws
            )


suiveur = Suiveur()


async def traiter_message(message, ws: WebSocketConnection):
    message = json.loads(message)
    type_ = message["type"]

    if type_ == "suivre":
        fonction = tuple(message["fonction"])
        if fonction == ("fonctionSuivi",):
            await envoyer_message_à_ws({"type": "suivrePrêt", "idRequête": message["idRequête"]}, ws)
            await suiveur.suivre(message["idRequête"], ws)
        else:
            await envoyer_message_à_ws(erreur_fonction_non_définie(message), ws)

    elif type_ == "oublier":
        idRequête = message["idRequête"]
        suiveur.oublier(idRequête)
    elif type_ == "action":
        fonction = tuple(message["fonction"])
        if fonction == ("compte", "obtIdCompte"):
            résultat = "/nébuleuse/compte/1234567890"
            await envoyer_message_à_ws(
                {
                    "type": "action",
                    "idRequête": message["idRequête"],
                    "résultat": résultat,
                },
                ws,
            )
        elif fonction == ("ceciEstUnTest", "deSousModule"):
            résultat = "C'est beau"
            await envoyer_message_à_ws(
                {
                    "type": "action",
                    "idRequête": message["idRequête"],
                    "résultat": résultat,
                },
                ws,
            )
        elif fonction == ("changerValeurSuivie",):
            await suiveur.changerValeur(message["args"]["x"])
            await envoyer_message_à_ws(
                {
                    "type": "action",
                    "idRequête": message["idRequête"],
                },
                ws,
            )
        else:
            await envoyer_message_à_ws(erreur_fonction_non_définie(message), ws)

    else:
        raise {
            "type": "action",
            "idRequête": message["idRequête"] if "idRequête" in message else None,
            "résultat": f"Type `{type_}` inconnu.",
        }


async def serveur(request):
    ws = await request.accept()
    while True:
        try:
            message = await ws.get_message()
            await traiter_message(message, ws)
        except ConnectionClosed:
            break


def écrire_à_stdout(*message: str):
    print(*message)
    sys.stdout.flush()


@click.group(cls=DefaultGroup, default="lancer", default_if_no_args=True)
def cli():
    pass


@cli.command("v-constl")
def v_constl():
    écrire_à_stdout("2.0.14")

@cli.command("version")
def version():
    écrire_à_stdout(V_SERVEUR_NÉCESSAIRE.strip("^"))

@cli.command("lancer")
@click.option("-p", "--port", default=None)
@click.option("--mode", default=None)
@click.option("-m", 'modeMachine', flag_value=True)
def lancer(port, mode, modeMachine):
    async def main():
        écrire_à_stdout("Initialisation du serveur")
        port_ = port or 5000

        async with trio.open_nursery() as pouponnière:

            async def _lancer_port_ws(p):
                await pouponnière.start(
                    serve_websocket, serveur, "localhost", int(p), None
                )

            if port:
                await _lancer_port_ws(port_)
            else:
                while True:
                    try:
                        await _lancer_port_ws(port_)
                        break
                    except OSError as e:
                        if e.args[1] == "Address already in use":
                            port_ += 1
                        else:
                            raise e
            écrire_à_stdout(f"MESSAGE MACHINE : {json.dumps({'type': 'NŒUD PRÊT', 'port': port_, 'codeSecret': 'très secret'}, ensure_ascii=False)}")
            sys.stdout.flush()

    trio.run(main)


if __name__ == "__main__":
    cli()
