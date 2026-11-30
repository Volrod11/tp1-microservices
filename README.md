# API REST de gestion de tâches

TP du jour 1 du cours de microservices, réalisé en Python avec FastAPI et Pydantic.
L'API permet de créer, consulter, remplacer, modifier et supprimer des tâches.

## Installation et démarrage

Prérequis : Python 3.13 ou supérieur, `uv` et `curl`. `jq` est facultatif et sert à afficher le JSON lisiblement.

Depuis le dossier du projet :

```bash
uv sync --locked
uv run fastapi dev main.py
```

Le serveur de développement écoute sur `http://127.0.0.1:8000`.
Garder ce terminal ouvert et utiliser un autre terminal pour les commandes ci-dessous.
Arrêter le serveur avec `Ctrl+C`.

- Documentation interactive : <http://127.0.0.1:8000/docs>
- Contrat OpenAPI généré : <http://127.0.0.1:8000/openapi.json>

La commande `uv run apirest` correspond encore au programme d'exemple dans `src/apirest` ; utiliser la commande FastAPI ci-dessus pour lancer l'API.

## Structure du projet

| Fichier | Rôle |
|---|---|
| `main.py` | Routes HTTP, pagination et gestion des erreurs |
| `models.py` | Modèles Pydantic et enum des statuts |
| `storage.py` | Dictionnaire de tâches en mémoire et données d'exemple |
| `pyproject.toml` | Configuration du projet et dépendances |
| `uv.lock` | Versions verrouillées des dépendances |
| `openapi.json` | Export du contrat OpenAPI |

## Données et routes

Une tâche contient `id` (UUID sous forme de chaîne), `description`, `status` et `created_at` (date avec fuseau horaire).
Le serveur génère l'identifiant et la date de création. Une nouvelle tâche a le statut `todo`.

Statuts autorisés : `todo`, `in_progress`, `done`.

Les données de création et de modification sont actuellement transmises dans les **paramètres de l'URL**, sans corps JSON.
Une description fournie doit contenir au moins un caractère ; une chaîne composée uniquement d'espaces reste acceptée.

| Méthode | Route | Paramètres de requête | Succès |
|---|---|---|---|
| GET | `/tasks` | `limit` (1 à 100, défaut 20), `after` facultatif | 200, page de tâches |
| GET | `/tasks/{task_id}` | Aucun | 200, tâche |
| POST | `/tasks` | `description` obligatoire | 201, corps vide et en-tête `Location` |
| PUT | `/tasks/{task_id}` | `description` et `status` obligatoires | 200, tâche modifiée |
| PUT | `/tasks/{task_id}/status` | `status` obligatoire | 200, tâche modifiée |
| PATCH | `/tasks/{task_id}` | `description` et `status` facultatifs | 200, tâche modifiée |
| DELETE | `/tasks/{task_id}` | Aucun | 204, corps vide |

`PUT /tasks/{task_id}` remplace les deux champs modifiables. `PATCH` ne change que les champs fournis.
L'identifiant et la date de création sont conservés. Les modifications et suppressions d'une tâche absente renvoient `404`.

## Tester avec curl

### Créer une tâche

```bash
curl -i -X POST -G 'http://127.0.0.1:8000/tasks' \
  --data-urlencode 'description=Réviser HTTP et REST'
```

La réponse attendue est `201 Created`, sans corps. Copier le chemin de l'en-tête `Location`, puis le définir dans le terminal :

```bash
# Remplacer cet exemple par le chemin réellement reçu.
TASK_PATH='/tasks/IDENTIFIANT_RECU'
```

### Lire, remplacer et modifier

```bash
# Lecture : 200.
curl -i "http://127.0.0.1:8000${TASK_PATH}"

# Remplacement des deux champs modifiables : 200.
curl -i -X PUT -G "http://127.0.0.1:8000${TASK_PATH}" \
  --data-urlencode 'description=Tester la todolist' \
  --data-urlencode 'status=in_progress'

# Modification du statut seul : 200 ; la description reste inchangée.
curl -i -X PATCH -G "http://127.0.0.1:8000${TASK_PATH}" \
  --data-urlencode 'status=done'
```

### Supprimer

```bash
# Suppression : 204, sans corps.
curl -i -X DELETE "http://127.0.0.1:8000${TASK_PATH}"

# Lecture après suppression : 404.
curl -i "http://127.0.0.1:8000${TASK_PATH}"
```

## Pagination par curseur

```bash
curl -sS 'http://127.0.0.1:8000/tasks?limit=2' | jq
```

La réponse contient `items` (les tâches de la page) et `next` (le curseur de la page suivante, ou `null` à la fin).
Si `next` est une chaîne, la copier sans les guillemets JSON dans la commande suivante :

```bash
curl -sS -G 'http://127.0.0.1:8000/tasks' \
  --data-urlencode 'limit=2' \
  --data-urlencode 'after=CURSEUR_RECU' | jq
```

Les tâches sont triées par date de création croissante, puis par identifiant.
Le curseur encode la date et l'identifiant de la dernière tâche renvoyée en Base64 URL-safe.
Il n'est pas chiffré ; le client doit le retransmettre sans le modifier.
Si la collection est vide, la réponse reste `200`, avec `items: []` et `next: null`.

## Erreurs

Les erreurs HTTP et de validation gérées par l'application utilisent le format Problem Details et le type `application/problem+json`.

```json
{
  "type": "about:blank",
  "title": "Not Found",
  "status": 404,
  "detail": "Tache introuvable",
  "instance": "/tasks/inexistant"
}
```

| Statut | Cas |
|---|---|
| 400 | Curseur illisible ou position invalide |
| 404 | Tâche absente ou URL inconnue |
| 422 | Paramètre obligatoire absent, type invalide, statut inconnu, description vide ou limite hors bornes |

Exemples de tests :

```bash
curl -i 'http://127.0.0.1:8000/tasks?after=invalide!'
curl -i 'http://127.0.0.1:8000/tasks/inexistant'
curl -i 'http://127.0.0.1:8000/tasks?limit=0'
curl -i -X POST 'http://127.0.0.1:8000/tasks?description='
curl -i -X PATCH 'http://127.0.0.1:8000/tasks/inexistant?status=inconnu'
```

Le dernier exemple produit `422` : FastAPI valide le statut avant d'exécuter la recherche de la tâche.

## Actualiser le contrat OpenAPI

FastAPI génère le contrat à partir des modèles et des décorateurs. Le fichier local est un export indépendant.
Après une modification de l'API, avec le serveur démarré :

```bash
curl --fail --silent --show-error \
  http://127.0.0.1:8000/openapi.json \
  -o /tmp/todolist-openapi.json
```

Si le téléchargement réussit, mettre en forme l'export et remplacer le fichier local :

```bash
jq . /tmp/todolist-openapi.json > openapi.json
```

## Limites du TP

- Stockage en mémoire : les ajouts, modifications et suppressions sont perdus au redémarrage. Les tâches d'exemple de `storage.py` sont recréées.
- Une seule instance de serveur : plusieurs processus auraient des dictionnaires indépendants.
- Pas d'authentification, prévue pour la suite du cours.
- La pagination trie le dictionnaire en mémoire à chaque requête ; elle ne vise pas de gros volumes.
- Les commandes de test sont manuelles ; elles ne constituent pas une suite de tests automatisés.

Pour réinitialiser les données, arrêter le serveur puis relancer `uv run fastapi dev main.py`.
