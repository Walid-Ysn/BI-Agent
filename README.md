# Text-to-SQL MVP — Ollama

Prototype local pour tester une boucle question en français → SQL PostgreSQL → validation en lecture seule → résultat, avec une interface graphique Streamlit. Le mode Docker utilise `qwen3.8:27b` ; le démarrage local sous Windows utilise `qwen2.5:3b`.

> **Données :** le mode Docker initialise PostgreSQL avec six lignes synthétiques `DEMO-*`. Le mode local sans Docker peut utiliser les CSV Olist présents dans `data/` pour construire un datamart SQLite local.

## Prérequis

- Pour Docker : Docker Desktop avec Docker Compose v2.
- Pour le mode local sans Docker : Python 3.11+ et Ollama installés ; PostgreSQL n’est pas requis.
- Pour Docker : le modèle `qwen3.8:27b` doit être téléchargé dans le service Ollama. La variante standard fait environ **18 Go** ; il faut aussi de la mémoire supplémentaire pour l’inférence et le contexte. La consommation exacte dépend du matériel, de la quantification et de la longueur de contexte. Le MVP fixe `OLLAMA_NUM_CTX=8192` pour éviter d’allouer par défaut une très grande fenêtre de contexte.
- Pour le mode local sous Windows : Ollama doit être installé et `qwen2.5:3b` téléchargé dans le service Ollama de l’hôte.

La taille du modèle Docker peut rendre l’exécution lente ou impossible sur une machine disposant de peu de mémoire. Le modèle local `qwen2.5:3b` est plus léger.

## Démarrage avec Docker

Depuis la racine du projet :

```bash
docker compose up -d --build
docker compose exec ollama ollama pull qwen3.8:27b
```

Le téléchargement peut prendre du temps. L’interface graphique est disponible dans le navigateur à l’adresse **http://localhost:8501**. L’API est sur `http://localhost:8000`, et sa documentation interactive sur `http://localhost:8000/docs`.

Tester directement l’API :

```bash
curl -X POST http://localhost:8000/api/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"Quel est le chiffre d’affaires des articles par catégorie ?"}'
```

## Démarrage sans Docker sous Windows

Dans PowerShell, placez-vous à la racine du projet. Les dépendances sont disponibles dans `.venv`. Téléchargez le modèle utilisé pour le mode local, puis vérifiez qu’il est installé :

```powershell
ollama pull qwen2.5:3b
ollama list
$env:OLLAMA_MODEL = "qwen2.5:3b"
```

`qwen2.5:3b` doit apparaître dans la liste des modèles installés.

Vérifiez que les CSV sont présents dans `data/`, puis construisez le datamart local. Cette commande lit les CSV et crée `data/olist_mart.sqlite3` sans modifier les fichiers sources :

```powershell
.\.venv\Scripts\python.exe -m scripts.import_olist
```

Dans un terminal, démarrez l’API en mode SQLite local sur le port 8002 :

```powershell
$env:DATABASE_URL = "sqlite://"
$env:LOCAL_MART_PATH = "$PWD\data\olist_mart.sqlite3"
$env:OLLAMA_URL = "http://localhost:11434"
$env:OLLAMA_MODEL = "qwen2.5:3b"
$env:OLLAMA_NUM_CTX = "4096"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8002
```

Dans un autre terminal, démarrez l’interface Streamlit :

```powershell
$env:API_URL = "http://localhost:8002"
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py --server.port 8501
```

Ouvrez ensuite `http://localhost:8501` dans le navigateur. Vérifiez l’API avec `http://localhost:8002/health`.

## Tests

Sous Windows PowerShell :

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Sous Linux/macOS :

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
pytest -q
```

## API

- `GET /health` : état PostgreSQL et modèle configuré.
- `POST /api/ask` avec `{"question":"..."}` : génération locale, validation, exécution et restitution.

La réponse `ok` inclut le SQL réellement exécuté, les colonnes et lignes, l’indication de troncature, les hypothèses, le modèle et la durée. L’interface Streamlit permet de saisir une question et d’afficher le résultat ainsi que le SQL généré.

## Sécurité incluse

Le validateur SQLGlot autorise uniquement une instruction de lecture sur `mart.mart_ventes`, interdit les opérations d’écriture et le verrouillage, n’autorise qu’une liste réduite de fonctions analytiques et plafonne `LIMIT`. PostgreSQL utilise un rôle distinct limité à `SELECT` et une transaction en lecture seule. Le mode SQLite local ouvre le datamart sans autoriser les écritures.

**Limite à traiter avant exposition hors machine :** les mots de passe de Compose sont des valeurs de développement. Remplacez-les par des secrets, ajoutez authentification et journal d’audit persistant, et réalisez une revue de sécurité avant toute exposition réseau. Le validateur AST et les instructions du prompt ne remplacent jamais les permissions de la base.

## Structure

```text
app/main.py             API, appel Ollama et exécution SQL
app/validator.py        garde-fous AST SQL
streamlit_app.py        interface graphique Streamlit
scripts/setup_db.py     création de la base et du rôle applicatif
db/init/001_demo.sql   schéma et lignes de démonstration synthétiques
tests/test_validator.py tests des cas sûrs et des attaques
```

Les CSV Olist sont lus depuis `data/` et restent ignorés par Git ; le datamart SQLite généré dans ce dossier l’est également.
