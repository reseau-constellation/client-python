from importlib.metadata import version

from .client import ouvrir_client, Client
from .serveur import (
    Serveur,
    lancer_serveur,
    mettre_constellation_à_jour,
    désinstaller_constellation,
)
from .sync import ClientSync
from .utils import (
    fais_rien,
    une_fois,
    à_chameau,
    à_kebab,
    tableau_à_pandas,
    pandas_à_constellation,
    une_fois_avec_oublier,
)
from .const import (
    V_SERVEUR_NÉCESSAIRE,
    EXE_CONSTL,
    PAQUET_SERVEUR,
    LIEN_RAPPORTAGE_ERREURS,
)

__version__ = version
