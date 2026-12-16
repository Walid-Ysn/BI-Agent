import { useCallback, useState } from "react";

import { API_URL, ApiError, askQuestion, checkHealth } from "../api.js";

const INITIAL_HEALTH = { state: "idle", message: "" };
const INITIAL_ANSWER = { state: "idle", data: null, error: null };

export function useAssistant() {
  const [question, setQuestion] = useState("");
  const [validationWarning, setValidationWarning] = useState("");
  const [health, setHealth] = useState(INITIAL_HEALTH);
  const [answer, setAnswer] = useState(INITIAL_ANSWER);

  const selectExample = useCallback((example) => {
    setQuestion(example);
    setValidationWarning("");
  }, []);

  const resetAssistant = useCallback(() => {
    setQuestion("");
    setValidationWarning("");
    setAnswer(INITIAL_ANSWER);
  }, []);

  const verifyConnection = useCallback(async () => {
    setHealth({ state: "checking", message: "" });
    try {
      const info = await checkHealth();
      if (info && info.database) {
        setHealth({
          state: "success",
          message: `API et base disponibles · modèle ${info.model || "inconnu"}`,
        });
      } else {
        setHealth({
          state: "warning",
          message:
            "API joignable, base de données indisponible. Vérifiez que la base est démarrée et accessible.",
        });
      }
    } catch {
      setHealth({
        state: "error",
        message: `API inaccessible. Vérifiez que l’API est démarrée et que son URL (${API_URL}) est correcte.`,
      });
    }
  }, []);

  const submitQuestion = useCallback(async () => {
    const trimmed = question.trim();
    if (trimmed.length < 3) {
      setValidationWarning("Saisissez une question d’au moins 3 caractères.");
      setAnswer(INITIAL_ANSWER);
      return;
    }

    setValidationWarning("");
    setAnswer({ state: "loading", data: null, error: null });

    try {
      const data = await askQuestion(trimmed);
      setAnswer({ state: "success", data, error: null });
    } catch (error) {
      let message = "La requête n’a pas abouti. Vérifiez l’état de l’API.";
      if (error instanceof ApiError) {
        if (error.kind === "http") {
          if (error.status === 503) {
            const hint = /vérifiez/i.test(error.detail || "")
              ? ""
              : " Vérifiez qu’Ollama est démarré et que le modèle configuré est installé.";
            message = `${error.detail}${hint}`;
          } else if (error.status === 422) {
            message = `${error.detail} Vérifiez que la base de données est accessible.`;
          } else {
            message = `La requête n’a pas abouti : ${error.detail}`;
          }
        } else if (error.kind === "network") {
          message = `Impossible de joindre l’API. Vérifiez qu’elle est démarrée sur ${API_URL}.`;
        } else {
          message = error.message;
        }
      }
      setAnswer({ state: "error", data: null, error: message });
    }
  }, [question]);

  return {
    question,
    setQuestion,
    selectExample,
    resetAssistant,
    validationWarning,
    health,
    answer,
    verifyConnection,
    submitQuestion,
  };
}
