from __future__ import annotations

import os

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000").rstrip("/")

st.set_page_config(
    page_title="Assistant BI — Text-to-SQL",
    page_icon="📊",
    layout="wide",
)

st.title("Assistant BI conversationnel")
st.caption("Posez une question sur les ventes, les commandes ou les livraisons en français.")

with st.sidebar:
    st.subheader("Connexion")
    st.code(API_URL, language=None)
    if st.button("Vérifier la connexion", use_container_width=True):
        try:
            health = httpx.get(f"{API_URL}/health", timeout=5.0)
            health.raise_for_status()
            info = health.json()
            if info.get("database"):
                st.success(f"API et base disponibles · modèle {info.get('model', 'inconnu')}")
            else:
                st.warning("API joignable, mais la base de données est indisponible.")
        except httpx.HTTPError:
            st.error("API inaccessible. Vérifiez que les services sont démarrés.")
    st.divider()
    st.markdown("**Exemples de questions**")
    st.markdown(
        "- Quel est le chiffre d’affaires par catégorie ?\n"
        "- Combien de commandes par mois en 2018 ?\n"
        "- Quels sont les délais moyens par état ?"
    )

with st.form("question_form", clear_on_submit=False):
    question = st.text_area(
        "Votre question",
        placeholder="Ex. : Quel est le chiffre d’affaires des articles par catégorie ?",
        height=100,
        max_chars=1000,
    )
    submitted = st.form_submit_button("Analyser", type="primary", use_container_width=True)

if submitted:
    if len(question.strip()) < 3:
        st.warning("Saisissez une question d’au moins 3 caractères.")
    else:
        try:
            with st.spinner("Le modèle local analyse votre question et prépare une requête sécurisée…"):
                response = httpx.post(
                    f"{API_URL}/api/ask",
                    json={"question": question.strip()},
                    timeout=100.0,
                )
            if response.is_error:
                try:
                    detail = response.json().get("detail", response.text)
                except ValueError:
                    detail = response.text
                st.error(f"La requête n’a pas abouti : {detail}")
            else:
                answer = response.json()
                if answer.get("status") == "ok":
                    st.success(
                        f"Résultat prêt · {answer.get('duration_ms', 0)} ms · "
                        f"modèle {answer.get('model', 'inconnu')}"
                    )
                    if answer.get("explanation"):
                        st.write(answer["explanation"])
                    if answer.get("assumptions"):
                        st.caption("Hypothèses : " + " · ".join(answer["assumptions"]))
                    rows = answer.get("rows", [])
                    if rows:
                        st.dataframe(rows, use_container_width=True, hide_index=True)
                    else:
                        st.info("La requête n’a retourné aucune ligne.")
                    if answer.get("truncated"):
                        st.warning("Résultats limités à la limite de lignes configurée.")
                    with st.expander("Afficher le SQL généré"):
                        st.code(answer.get("sql") or "", language="sql")
                elif answer.get("status") == "needs_clarification":
                    st.info(answer.get("explanation") or "Pouvez-vous préciser votre question ?")
                else:
                    st.warning(answer.get("explanation") or "Cette demande est hors périmètre.")
        except httpx.TimeoutException:
            st.error("Le délai d’attente est dépassé. Réessayez ou vérifiez Ollama.")
        except httpx.HTTPError as exc:
            st.error(f"Impossible de joindre l’API : {exc}")

st.divider()
st.caption("Prototype local · En mode local, les résultats utilisent le datamart SQLite construit à partir des fichiers de data/.")
