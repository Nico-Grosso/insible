"""Accès au client Incus de la collection pour les scripts de test à la racine.

Aucun chemin en dur : le socket est détecté automatiquement ou lu dans
INCUS_SOCKET (voir .env.example). `make doctor` vérifie la connexion.
"""

import os
import sys

sys.path.insert(
    0,
    os.path.join(os.path.dirname(os.path.abspath(__file__)),
                 "imt_atlantique", "incus", "plugins", "module_utils"),
)

from incus import (  # noqa: E402
    IncusClient,
    IncusError,
    candidate_unix_sockets,
    resolve_unix_socket,
)


def get_client():
    return IncusClient(unix_socket=resolve_unix_socket())


def doctor():
    print("Emplacements examinés, dans l'ordre :")
    for source, path in candidate_unix_sockets():
        print("  [%s] %s%s" % (source, path, "  <- existe" if os.path.exists(path) else ""))
    try:
        client = get_client()
        server = client.request("GET", "/1.0")
    except IncusError as e:
        print("\nKO : %s" % e)
        return 1
    print("\nOK : socket %s" % client.unix_socket)
    print("Serveur Incus %s" % server.get("environment", {}).get("server_version", "?"))
    return 0


if __name__ == "__main__":
    sys.exit(doctor())
