import json
import platform
import subprocess
from functools import lru_cache
from typing import Optional, TypedDict, Union, List, Tuple

import urllib3
from semantic_version import SimpleSpec, Version

from .const import V_SERVEUR_NÉCESSAIRE, PAQUET_SERVEUR, EXE_CONSTL

TypeExe = Union[str, List[str]]
versions_serveur_compatibles = SimpleSpec(V_SERVEUR_NÉCESSAIRE)

class InfosServeur:
    def __init__(soimême, port: int, codeSecret: str):
        soimême.port = port
        soimême.codeSecret = codeSecret

class ErreurInstallationConstellation(ChildProcessError):
    pass

def lire_message(message: str):
    if message.startswith("MESSAGE MACHINE"):
        return json.loads(message.split(":", 1)[1])
    return None

def obtenir_infos(message) -> Optional[InfosServeur]:
    if message["type"] == "NŒUD PRÊT":
        port = int(message["port"])
        codeSecret = message["codeSecret"]
        return InfosServeur(port, codeSecret)
    return None

def lancer_serveur(
    port=None,
    autoinstaller=True,
    dossier: Optional[str] = None,
    mode: str = "prod",
    exe: TypeExe = EXE_CONSTL,
) -> Tuple[subprocess.Popen, InfosServeur]:
    if isinstance(exe, str):
        exe = [exe]

    if autoinstaller:
        try:
            vérifier_installation_constellation(exe)
        except ErreurInstallationConstellation:
            mettre_constellation_à_jour(exe)

    vérifier_installation_constellation(exe)

    cmd = [*exe, "lancer", "--mode", mode, '-m']
    if port:
        cmd += ["-p", str(port)]
    if dossier:
        cmd += ["--dossier", dossier]

    p = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, bufsize=0, universal_newlines=True
    )
    for ligne in iter(p.stdout.readline, b""):
        print("ici", ligne)
        if not ligne:
            break
        if message := lire_message(ligne):
            if infos := obtenir_infos(message):
                return p, infos
    raise ConnectionError("Erreur de connexion au serveur")


type_contexte = TypedDict("type_contexte", {"infos_serveur": Optional[InfosServeur]})
contexte: type_contexte = {"infos_serveur": None}

ErreurConnexionContexteExistant = ConnectionError(
    "On ne peut avoir qu'un seule serveur en contexte à la fois."
)


def changer_contexte(infos: InfosServeur):
    print("changer contexte", contexte, infos)
    if contexte["infos_serveur"] is not None:
        raise ErreurConnexionContexteExistant

    contexte["infos_serveur"] = infos
    print("contexte bien changé", contexte, id(contexte))


def effacer_contexte():
    print("effacer contexte")
    contexte["infos_serveur"] = None


def obtenir_contexte() -> Optional[InfosServeur]:
    print("contexte", contexte, id(contexte))
    return contexte["infos_serveur"]


def mettre_constellation_à_jour(exe: TypeExe = EXE_CONSTL):
    print("Mise à jour de Constellation")
    assurer_npm_yarn_installés()

    mettre_serveur_à_jour(exe)

def mettre_serveur_à_jour(exe: TypeExe = EXE_CONSTL):
    version_serveur = obt_version_serveur(exe)
    if not serveur_compatible(version_serveur):
        version_serveur_désirée = obt_version_serveur_plus_récente_compatible()
        print(
            f"Mise à jour du serveur Constellation (version présente : {version_serveur}; "
            f"version désirée : {version_serveur_désirée})"
        )
        installer_serveur(version_serveur_désirée)


def obt_version_serveur(exe: TypeExe = EXE_CONSTL) -> Optional[Version]:
    if v := _obt_version(exe):
        return Version(v)


def serveur_compatible(version: Version) -> bool:
    return version_compatible(version, versions_serveur_compatibles)


def version_compatible(v: Optional[Version], réf: SimpleSpec) -> bool:
    return v and (v in réf)


def obt_version_serveur_plus_récente_compatible() -> Version:
    versions_disponibles = obt_versions_dispo_npm(PAQUET_SERVEUR)
    versions_disponibles.sort(reverse=True)
    return next(v for v in versions_disponibles if serveur_compatible(v))


def obt_versions_dispo_npm(paquet: str) -> List[Version]:
    http = urllib3.PoolManager()
    r = http.request("GET", f"https://registry.npmjs.org/{paquet}")
    return [Version(v) for v in json.loads(r.data.decode())["versions"].keys()]


def _obt_version(commande: TypeExe, arg="version") -> Optional[str]:
    if isinstance(commande, str):
        commande = [commande]

    try:
        résultat = subprocess.run([*commande, arg], capture_output=True)
    except FileNotFoundError:
        return None

    if résultat.returncode == 0:
        return résultat.stdout.decode().replace("\r", "").replace("\n", "")

    raise ChildProcessError(
        f"Erreur obtention de version pour {commande}: {résultat.stdout.decode()} {résultat.stderr.decode()}"
    )


def installer_serveur(version: Version):
    installer_de_yarn(PAQUET_SERVEUR, version)

def désinstaller_constellation():
    try:
        désinstaller_serveur()
    except ConnectionError as é:
        if "This module isn't specified in a package.json file." in str(é):
            pass
        else:
            raise é

def désinstaller_serveur():
    désinstaller_de_yarn(PAQUET_SERVEUR)

def obt_version_ipa(exe: TypeExe = EXE_CONSTL) -> Optional[Version]:
    return Version(_obt_version(exe, "v-constl"))


@lru_cache
def _vérifier_installation(exe_: Union[str, Tuple[str]]) -> True:
    message_erreur = (
        "Constellation doit être installée et à jour sur votre appareil. "
        "Vous pouvez utiliser `mettre_constellation_à_jour()` pour ce faire. "
        "\nSi vous avez toujours des problèmes, vous pouvez utiliser `désinstaller_constellation()`"
        "pour nettoyer une installation brisée."
    )

    if isinstance(exe_, tuple):
        exe_ = list(exe_)

    # Obtenir version serveur
    version_serveur = obt_version_serveur(exe_)

    # Si serveur non installé, erreur
    if not version_serveur:
        raise ErreurInstallationConstellation(message_erreur)

    # Vérifier version @constl/serveur compatible avec client python
    if not serveur_compatible(version_serveur):
        raise ErreurInstallationConstellation(message_erreur)


def vérifier_installation_constellation(exe: TypeExe = EXE_CONSTL):
    return _vérifier_installation(exe if isinstance(exe, str) else tuple(exe))


def assurer_npm_yarn_installés():
    version_npm = obt_version_npm()
    if not version_npm:
        print("Installation de NPM")
        try:
            _installer_nodejs()
        except Exception:
            # Si on n'a pas réussi à l'installer pour vous, vous devrez le faire manuellement.
            raise FileNotFoundError(
                "Vous devez installer Node.js au https://nodejs.org/fr/download/."
            )

    version_yarn = obt_version_yarn()
    if not version_yarn:
        print("Installation de Yarn")
        résultat_yarn = subprocess.run(
            ["npm", "install", "-g", "yarn"], capture_output=True
        )
        if résultat_yarn.returncode != 0:
            raise ConnectionError(
                f"Erreur d'installation de Yarn :\n\t{résultat_yarn.stderr.decode()}"
            )


def _installer_nodejs():
    système_opératoire = platform.system()

    options_installation = {
        "Linux": [["sudo apt install nodejs npm"]],
        "Darwin": [["brew update", "brew doctor", "brew install node"]],
        "Windows": [["scoop install nodejs"], ["cinst nodejs.install"]],
    }

    for option in options_installation[système_opératoire]:
        try:
            for cmd in option:
                subprocess.run(cmd.split())
            if obt_version_npm():
                return
        except FileNotFoundError:
            pass  # Si ça n'a pas fonctionné, on essayera la prochaine !

    # Système opératoire inconnu, ou bien rien n'a fonctionné
    raise OSError(système_opératoire)


def installer_de_yarn(paquet: str, version: Union[Version, SimpleSpec, str] = "latest"):
    assurer_npm_yarn_installés()
    résultat_yarn = subprocess.run(
        ["yarn", "global", "add", paquet + "@" + str(version)], capture_output=True
    )

    if résultat_yarn.returncode != 0:
        raise ConnectionError(
            f"Erreur d'installation du paquet {paquet} :\n\t{résultat_yarn.stderr.decode()}"
        )


def désinstaller_de_yarn(paquet):
    assurer_npm_yarn_installés()
    résultat_constellation = subprocess.run(
        ["yarn", "global", "remove", paquet], capture_output=True
    )

    if résultat_constellation.returncode != 0:
        raise ConnectionError(
            f"Erreur de désinstallation du paquet {paquet} :\n\t{résultat_constellation.stderr.decode()}"
        )


def obt_version_yarn() -> Optional[str]:
    return _obt_version("yarn")


def obt_version_npm() -> Optional[str]:
    return _obt_version("npm", "version")


class Serveur(object):
    def __init__(
        soimême,
        port: Optional[int] = None,
        autoinstaller=True,
        dossier: Optional[str] = None,
        mode: str = "prod",
        exe: TypeExe = EXE_CONSTL,
    ):
        print("ici Serveur")
        soimême.port = port
        soimême.autoinstaller = autoinstaller
        soimême.exe = exe

        soimême.dossier = dossier
        soimême.mode = mode
        soimême.serveur: Optional[subprocess.Popen] = None

    def __enter__(soimême):
        if obtenir_contexte():
            raise ErreurConnexionContexteExistant
        print("ici Serveur __enter__")
        soimême.serveur, soimême.infos = lancer_serveur(
            port=soimême.port,
            autoinstaller=soimême.autoinstaller,
            dossier=soimême.dossier,
            mode=soimême.mode,
            exe=soimême.exe,
        )
        soimême.port = soimême.infos.port
        try:
            changer_contexte(soimême.infos)
        except BaseException as e:
            soimême.serveur.terminate()
            raise e

        return soimême

    def __exit__(soimême, *args):
        effacer_contexte()
        soimême.serveur.terminate()
