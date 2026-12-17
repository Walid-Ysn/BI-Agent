# Assistant BI conversationnel — Text-to-SQL

Prototype local qui transforme une question en français ou en anglais en requête SQL, vérifie cette requête, puis affiche les résultats dans une interface React/Vite.

L’application comprend une API FastAPI, un modèle Ollama local et une base de données. Elle propose deux modes :

| Mode | Base de données | Modèle Ollama | Données |
|---|---|---|---|
| Local sous Windows | SQLite | `qwen2.5:3b` | Datamart construit à partir des fichiers CSV Olist |
| Docker Compose | PostgreSQL | `qwen3.8:27b` | Six lignes de démonstration synthétiques `DEMO-*` |

## Prérequis

### Pour le mode local sous Windows

- Windows et PowerShell.
- Python 3.12 ou plus récent.
- Node.js 22 ou plus récent pour l’interface React/Vite.
- Ollama installé et en cours d’exécution.
- Le modèle Ollama `qwen2.5:3b`.
- Les sept fichiers CSV Olist décrits à l’étape 3 ci-dessous. Ils ne sont pas inclus dans ce dépôt.

PostgreSQL et Docker ne sont pas nécessaires pour ce mode.

### Pour Docker Compose

- Docker Desktop avec Docker Compose v2.
- Une connexion Internet pour construire les images et télécharger le modèle.
- Le modèle `qwen3.8:27b`, téléchargé dans le conteneur Ollama.

Le modèle Docker est volumineux (environ 18 Go pour la variante standard) et nécessite de la mémoire supplémentaire pour l’inférence. La consommation dépend de la machine, de la quantification et du contexte utilisé. Sur une machine aux ressources limitées, privilégiez le mode local avec `qwen2.5:3b`.

## Démarrage local sous Windows

Les étapes suivantes utilisent PowerShell. Ouvrez deux fenêtres PowerShell dans le dossier du projet : une pour l’API et une pour l’interface.

### 1. Installer les dépendances Python

Si l’environnement `.venv` n’existe pas encore :

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Préparer Ollama

Assurez-vous que l’application Ollama fonctionne, puis téléchargez le modèle :

```powershell
ollama pull qwen2.5:3b
ollama list
```

Vérifiez que `qwen2.5:3b` apparaît dans la liste.

### 3. Préparer les données locales

Placez les sept fichiers CSV suivants dans le dossier `data/` à la racine du projet :

```text
olist_customers_dataset.csv
olist_orders_dataset.csv
olist_order_items_dataset.csv
olist_order_reviews_dataset.csv
olist_products_dataset.csv
olist_sellers_dataset.csv
product_category_name_translation.csv
```

Ces fichiers Olist ne sont pas fournis dans le dépôt. Une fois les fichiers obtenus et placés dans `data/`, créez le datamart SQLite :

```powershell
.\.venv\Scripts\python.exe -m scripts.import_olist
```

Le script crée `data/olist_mart.sqlite3`. Il affiche une erreur explicite si un fichier requis est manquant.

### 4. Démarrer l’API

Dans la première fenêtre PowerShell :

```powershell
$env:DATABASE_URL = "sqlite://"
$env:LOCAL_MART_PATH = "$PWD\data\olist_mart.sqlite3"
$env:OLLAMA_URL = "http://localhost:11434"
$env:OLLAMA_MODEL = "qwen2.5:3b"
$env:OLLAMA_NUM_CTX = "4096"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Laissez cette fenêtre ouverte. L’API est disponible à `http://localhost:8000`.

### 5. Démarrer l’interface

Dans la deuxième fenêtre PowerShell, toujours à la racine du projet :

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

Ouvrez l’interface à l’adresse **http://localhost:5173**. La documentation interactive de l’API est disponible à **http://localhost:8000/docs**.

## Démarrage avec Docker Compose

Depuis la racine du projet, copiez d’abord `.env.example` vers `.env`, puis démarrez PostgreSQL et Ollama :

```powershell
docker compose --env-file .env.example up -d db ollama
```

Téléchargez ensuite le modèle dans le service Ollama. Le modèle peut nécessiter un téléchargement long et plusieurs gigaoctets d’espace disque :

```powershell
docker compose --env-file .env.example exec ollama ollama pull qwen3.8:27b
```

Une fois le téléchargement terminé, construisez et démarrez l’application :

```powershell
docker compose --env-file .env.example up -d --build
docker compose --env-file .env.example ps
```

L’interface React/Vite est à **http://localhost:5173**. L’API est à **http://localhost:8000** et sa documentation interactive à **http://localhost:8000/docs**.

Le service `db-migrate` crée ou met à jour les tables de conversations dans le schéma PostgreSQL `app` avant le démarrage de l’API.

Pour arrêter les services sans supprimer les données persistantes :

```powershell
docker compose --env-file .env.example down
```

## Vérifier l’application et envoyer une question

Vérifiez l’API dans un navigateur à `http://localhost:8000/health`.

Pour envoyer une question en mode local depuis PowerShell :

```powershell
Invoke-RestMethod `
  -Uri "http://localhost:8000/api/ask" `
  -Method Post `
  -ContentType "application/json" `
  -Body (@{ question = "Quel est le chiffre d’affaires par catégorie ?" } | ConvertTo-Json)
```

En cas de succès, la réponse fournit le SQL utilisé, les colonnes, les lignes, les hypothèses et la durée. Une question ambiguë ou une incohérence entre l’indicateur demandé et le SQL produit renvoie une demande de précision.

## Conversations persistantes

L’interface crée une conversation au premier message, conserve les questions et réponses, recharge la conversation sélectionnée depuis la barre latérale et transmet les tours précédents au modèle pour les questions de suivi.

Les endpoints dédiés sont :

```text
POST /api/conversations
GET  /api/conversations
GET  /api/conversations/{conversation_id}
POST /api/conversations/{conversation_id}/ask
```

En mode local, les conversations sont stockées dans `data/conversations.sqlite3`, séparément du datamart ; les requêtes analytiques restent exécutées avec la connexion SQLite en lecture seule.

## Exécuter les tests

Depuis la racine du dépôt, sous Windows PowerShell :

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

La suite comprend les tests du validateur SQL, de l’intention, du datamart local et du pipeline API. Exécutez-la avec `\.venv\Scripts\python.exe -m pytest -q`.

## Fonctionnalités principales

- Génération de requêtes SQL à partir de questions en langage naturel, avec Ollama.
- Interface React/Vite et API FastAPI.
- Suggestion de visualisation retournée avec les résultats lorsque leur forme le permet.
- Validation SQL avec SQLGlot : une seule requête de lecture, tables, colonnes et fonctions autorisées, interdiction des écritures et du verrouillage, et limite du nombre de lignes.
- Analyse de l’intention en français et en anglais pour les indicateurs reconnus : chiffre d’affaires, frais de port, nombre de commandes, délai moyen de livraison et notes.
- Comparaison de l’indicateur demandé avec la requête SQL avant son exécution. En cas d’écart, l’application demande une précision et n’exécute pas la requête.
- Reconnaissance des projections provenant des CTE sélectionnées, sans accepter un indicateur présent uniquement dans une CTE non utilisée.
- Exécution en lecture seule : rôle PostgreSQL limité à `SELECT` et base SQLite ouverte en mode lecture seule.

Ces contrôles couvrent les règles explicitement implémentées ; ils ne garantissent pas que chaque requête générée représente parfaitement l’intention de l’utilisateur.

## Limites et sécurité

Le mode Docker est fourni avec des mots de passe de développement et des données synthétiques. Avant toute exposition à un réseau ou à des utilisateurs réels, configurez des secrets, mettez en place une authentification et un journal d’audit, puis effectuez une revue de sécurité. Les garde-fous du validateur et les instructions envoyées au modèle ne remplacent pas les permissions de la base de données.

## Fichiers principaux

```text
app/main.py                 API, appel Ollama et pipeline de requête
app/query_intent.py         règles de vérification des indicateurs demandés
app/validator.py            analyse et validation SQL avec SQLGlot
app/local_data.py           création du datamart SQLite et accès local en lecture seule
app/conversation_store.py   persistance des conversations et messages
frontend/                   interface React/Vite
scripts/import_olist.py     import des CSV Olist vers SQLite
db/init/001_demo.sql        schéma PostgreSQL et données synthétiques Docker
tests/                      tests du validateur, de l’intention et du pipeline API
```
