# Guide de contribution — Projet Incus × Ansible

**Version :** 1.0 (document de travail)  
**Date :** 3 novembre 2026  
**Destinataires :** équipe de développement (4 personnes)

> Ce document énonce des conventions internes. En cas de contribution externe, les règles du dépôt d’accueil prévalent.

## 01 — Objet et statut du guide

Ce guide fixe les règles de travail communes pour le projet de collection Ansible dédiée à Incus. Il vise un code fiable, lisible, testable, documenté et potentiellement proposable à un dépôt public de l’écosystème Ansible.

Statut : convention interne de l’équipe, inspirée des règles officielles d’Ansible. Elle ne garantit ni l’acceptation d’une contribution par community.general, ni la publication sous une organisation Ansible. Avant toute contribution externe, les règles du dépôt cible prévalent.

> **À décider :** Décision préalable : confirmer avec l’encadrant si l’objectif est de créer une collection indépendante ou de contribuer à une collection existante. Vérifier les fonctionnalités Incus déjà disponibles.


## 02 — Principes obligatoires

- Concevoir des modules déclaratifs : décrire l’état souhaité (present, absent, started, stopped), et non une suite de commandes impératives.
- Garantir l’idempotence : une seconde exécution sur un système déjà conforme ne doit pas produire de modification ; changed doit alors valoir false.
- Gérer les erreurs explicitement : messages utiles, exceptions prévues et retours JSON compatibles Ansible (exit_json / fail_json). Ne pas utiliser print pour les journaux.
- Préserver la sécurité : ne jamais committer des secrets ; employer no_log pour les paramètres sensibles ; valider les certificats TLS par défaut ; éviter les suppressions implicites.
- Écrire un code simple et maintenable ; éviter les appels shell Incus lorsque l’API documentée convient et isoler les opérations de communication dans module_utils.
- Rendre chaque fonctionnalité observable, documentée et couverte par des tests adaptés.

## 03 — Structure et conventions de nommage

Une collection Ansible comporte un fichier galaxy.yml à sa racine et peut organiser son code selon la structure ci-dessous. Le namespace définitif reste à choisir après vérification de sa disponibilité et du dépôt cible.

```text
ansible_collections/<namespace>/incus/
├── galaxy.yml
├── README.md
├── CONTRIBUTING.md
├── LICENSE
├── meta/runtime.yml
├── plugins/
│   ├── modules/
│   │   ├── instance.py
│   │   └── instance_info.py
│   └── module_utils/
│       └── incus_api.py
├── tests/
│   ├── unit/
│   └── integration/targets/
├── docs/
└── changelogs/fragments/
```

- Noms de fichiers et de modules : minuscules, ASCII, snake_case ; un module = une responsabilité claire. Préférer les suffixes _info pour les modules de lecture.
- Noms d’arguments et valeurs de state identiques pour des opérations équivalentes ; noms complets FQCN dans les exemples : <namespace>.incus.instance.
- Commentaires et documentation publique en anglais ; échanges internes et rapport étudiant possibles en français.
- galaxy.yml : namespace, name, version, readme et autres métadonnées exigées ; meta/runtime.yml : compatibilité ansible-core ; ne pas inventer de contraintes de versions non testées.

## 04 — Normes de développement Python et Ansible

- Utiliser AnsibleModule et argument_spec pour déclarer les paramètres, leurs types, valeurs autorisées, défauts et exigences.
- Documenter DOCUMENTATION, EXAMPLES et RETURN dans chaque module, avec version_added et options cohérentes ; respecter la forme attendue par les outils Ansible.
- Mettre les interactions communes avec l’API Incus dans plugins/module_utils ; distinguer l’état actuel, l’état cible et les modifications nécessaires.
- Implémenter check_mode chaque fois que possible : annoncer les changements prévus sans les exécuter. Les modules *_info doivent accepter check_mode et ne rien modifier.
- Implémenter diff_mode lorsque pertinent ; ne jamais renvoyer d’objets non sérialisables et limiter les données de retour à ce qui est utile.
- Exposer changed=false lorsqu’aucun changement réel n’est nécessaire ; retourner des erreurs explicites lorsque la requête Incus échoue.
- Respecter la mise en forme du dépôt cible. Pour community.general, utiliser ruff format ; ne pas supposer qu’une configuration générique de Ruff suffit pour tous les dépôts.
```python
# Exemple conceptuel : logique attendue
current = get_current_state(name)
desired = module.params["state"]
needs_change = not matches(current, desired)
if module.check_mode:
    module.exit_json(changed=needs_change)
if needs_change:
    apply_change(name, desired)
module.exit_json(changed=needs_change)
```


## 05 — Contrat minimal pour chaque module

- Objectif précis, paramètres décrits, prérequis Incus et versions compatibles.
- Exemples exécutables : création, modification, lecture, suppression et second lancement idempotent lorsque ces opérations sont applicables.
- Comportement prévu en check_mode et, si applicable, en diff_mode.
- Gestion des cas limites : ressource inexistante, déjà conforme, état incompatible, API indisponible, délai d’attente, permissions insuffisantes.
- Résultats stables et documentés : changed, informations utiles sur la ressource, indication claire des erreurs.
Attention : le nom exact des modules (instance, instance_info, etc.) reste une proposition d’architecture. Vérifier les collisions avec les collections existantes avant de figer l’API publique.


## 06 — Tests, qualité et intégration continue

Les commandes ansible-test doivent être exécutées depuis la racine de la collection, dans une arborescence contenant ansible_collections/<namespace>/<collection>. Adapter les commandes et les versions au dépôt cible.

```bash
ansible-test sanity --docker
ansible-test units --docker
ansible-test integration --docker
```

- Tests unitaires : comparaison état actuel / état attendu, erreurs et sérialisation, sans dépendre d’un serveur Incus réel lorsque cela est possible.
- Tests d’intégration : cycle de vie réel sur un Incus de laboratoire isolé ; vérifier exécution initiale, deuxième exécution (changed=false), check_mode, erreurs et nettoyage.
- CI recommandée : vérification du format, sanity, unités, puis intégration sur un environnement compatible. Une PR ne doit pas être fusionnée avec des vérifications bloquantes en échec.
- Ne pas effacer des tests défaillants pour faire passer la CI ; expliquer et corriger la cause.

## 07 — Git, issues et revue entre pairs

- Une issue = un problème ou une fonctionnalité délimités, avec contexte, critères d’acceptation et responsable.
- Une branche par tâche : feat/instance-create, fix/idempotence-start, docs/module-examples.
- Commits courts et explicites, par exemple « feat: add instance information module » ; éviter les commits « update » ou « fix stuff ».
- Pull requests ciblées, accompagnées d’une explication de l’usage, des tests lancés et des éventuelles limites.
- Au moins une revue par un autre membre avant fusion : exactitude, idempotence, sécurité, documentation et tests.
- Ne pas réécrire inutilement l’historique d’une PR en cours de revue. Respecter la politique de rebase/squash du dépôt cible.
Si la cible est community.general : consulter son CONTRIBUTING.md, ses exigences BOTMETA, l’outillage antsibull-nox et les règles spécifiques de fragments de changelog. Une nouvelle collection indépendante peut avoir des conventions différentes.


## 08 — Documentation et langue

- Le README.md doit présenter l’objectif, les dépendances, l’installation, une première exécution et la procédure de test.
- Pour chaque module : paramètres, types, valeurs par défaut, comportement, restrictions, exemples réalistes et valeurs retournées.
- Écrire la documentation destinée à l’écosystème Ansible en anglais ; rester précis, neutre et compréhensible pour des utilisateurs débutants.
- Mettre à jour la documentation dans la même PR que le comportement concerné.
- Ajouter un fragment de changelog lorsque le dépôt cible l’exige. community.general demande notamment des fragments pour les corrections et nouvelles fonctionnalités, mais pas pour les nouveaux modules/plugins ni les modifications uniquement documentaires.

## 09 — Licence, provenance et utilisation de l’IA

- Choisir la licence avec l’encadrant avant publication. Vérifier la compatibilité de chaque dépendance et de tout code réutilisé ; conserver les avis de copyright requis.
- Pour une proposition à community.general : vérifier les conditions exactes, notamment la licence GPL-3.0-or-later applicable aux nouveaux modules/plugins et les exceptions propres à certains module_utils.
- Ne pas copier des extraits provenant de projets tiers sans vérifier leurs licences et obligations d’attribution.
- L’assistance par IA est permise dans les projets Ansible concernés, mais les auteurs restent responsables de vérifier le code, les licences, les tests et la documentation.
- Si une part importante d’une contribution provient de l’IA sans modifications substantielles, la politique Ansible recommande une divulgation explicite (par exemple « Assisted-by: ... »).

## 10 — Critères de validation avant fusion (Definition of Done)

- [ ] Le besoin et les critères d’acceptation sont documentés dans une issue.
- [ ] Le module possède une interface claire et respecte les conventions de nommage.
- [ ] L’idempotence et check_mode sont vérifiés pour les opérations concernées.
- [ ] Les erreurs, permissions et informations sensibles sont correctement gérées.
- [ ] DOCUMENTATION, EXAMPLES et RETURN sont complets et justes.
- [ ] Le formatage et les tests applicables passent ; les limites connues sont signalées.
- [ ] La documentation publique et les notes de changement requises sont actualisées.
- [ ] Une autre personne a revu la PR ; les remarques sont résolues.

## 11 — Références officielles (consultées le 3 novembre 2026)

- Guide de contribution community.general — https://github.com/ansible-collections/community.general/blob/main/CONTRIBUTING.md
- Développement des collections — https://docs.ansible.com/projects/ansible/latest/dev_guide/developing_collections.html
- Structure des collections — https://docs.ansible.com/projects/ansible-core/devel/dev_guide/developing_collections_structure.html
- Documentation des modules — https://docs.ansible.com/projects/ansible-core/devel/dev_guide/developing_modules_documenting.html
- Bonnes pratiques des modules — https://docs.ansible.com/projects/ansible/latest/dev_guide/developing_modules_best_practices.html
- Tests de collection — https://docs.ansible.com/projects/ansible-core/devel/dev_guide/developing_collections_testing.html
- Politique relative aux contributions assistées par IA — https://docs.ansible.com/projects/ansible-core/devel/community/ai_policy.html
