# insible — collection Ansible pour Incus (PROCOM IMT Atlantique)

La collection est dans [`imt_atlantique/incus`](imt_atlantique/incus/README.md).

## Mettre en place son environnement

Le code ne contient **aucun chemin personnel** : le socket Incus est détecté
automatiquement, dans le même ordre que la commande `incus` :

1. le paramètre `unix_socket` du module, s'il est donné ;
2. la variable d'environnement `INCUS_SOCKET` ;
3. les chemins Linux standards (`/var/lib/incus/unix.socket`, `/run/incus/unix.socket`) ;
4. les sockets Colima sur macOS (`~/.colima/<profil>/incus.sock`).

### 1. Avoir Incus sur un Linux (une seule fois)

**macOS** — via Colima, dans un profil dédié (le profil `default` est souvent en Docker,
et le runtime d'un profil ne peut pas être changé) :

```sh
colima start incus --runtime incus
```

**Windows** — via WSL2 (Ansible et Incus ne tournent pas nativement sous Windows) :

1. PowerShell en administrateur : `wsl --install -d Ubuntu`, puis redémarrer.
2. Dans Ubuntu, ajouter à `/etc/wsl.conf` :
   ```ini
   [boot]
   systemd=true
   ```
   puis `wsl --shutdown` dans PowerShell et rouvrir Ubuntu.
3. Installer Incus (paquet disponible à partir d'Ubuntu 24.04) :
   ```sh
   sudo apt install incus
   sudo incus admin init --minimal
   sudo usermod -aG incus-admin $USER   # puis rouvrir le terminal
   ```
4. Cloner le dépôt dans `~/` (pas dans `/mnt/c/`, lent et source de problèmes de droits).

Les machines virtuelles Incus ne fonctionnent probablement pas sous WSL2 ; les conteneurs suffisent pour développer.

**Linux** — `sudo apt install incus`, puis les commandes `incus admin init` et `usermod` ci-dessus.

### 2. Vérifier

```sh
incus launch images:debian/12 test   # une instance de test si besoin
make doctor                          # doit afficher "OK : socket ..."
make test-api                        # liste les instances
```

### 3. Si `make doctor` affiche KO

```sh
make env    # crée .env à partir de .env.example
```

Puis indiquer son chemin dans `.env`, par exemple `INCUS_SOCKET=~/.colima/incus/incus.sock`.
Ce fichier n'est pas versionné : chacun garde le sien.

**Règle :** ne jamais committer de chemin personnel. Tout passe par la détection ou par `.env`.
