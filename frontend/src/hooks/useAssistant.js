import { useCallback, useEffect, useState } from "react";

import {
  API_URL,
  ApiError,
  askConversation,
  checkHealth,
  createConversation,
  getConversation,
  listConversations,
} from "../api.js";

const INITIAL_HEALTH = { state: "idle", message: "" };
const INITIAL_ANSWER = { state: "idle", data: null, error: null };

function errorMessage(error) {
  let message = "La requête n’a pas abouti. Vérifiez l’état de l’API.";
  if (!(error instanceof ApiError)) return message;
  if (error.kind === "http") {
    if (error.status === 503) {
      const hint = /vérifiez/i.test(error.detail || "")
        ? ""
        : " Vérifiez qu’Ollama est démarré et que le modèle configuré est installé.";
      return `${error.detail}${hint}`;
    }
    if (error.status === 422) {
      return `${error.detail} Vérifiez que la base de données est accessible.`;
    }
    return `La requête n’a pas abouti : ${error.detail}`;
  }
  if (error.kind === "network") {
    return `Impossible de joindre l’API. Vérifiez qu’elle est démarrée sur ${API_URL}.`;
  }
  return error.message;
}

export function useAssistant() {
  const [question, setQuestion] = useState("");
  const [validationWarning, setValidationWarning] = useState("");
  const [health, setHealth] = useState(INITIAL_HEALTH);
  const [answer, setAnswer] = useState(INITIAL_ANSWER);
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);

  const refreshConversations = useCallback(async () => {
    const items = await listConversations();
    setConversations(items);
    return items;
  }, []);

  const loadConversation = useCallback(async (conversationId) => {
    setHistoryLoading(true);
    setAnswer(INITIAL_ANSWER);
    try {
      const conversation = await getConversation(conversationId);
      setActiveConversationId(conversation.id);
      setMessages(conversation.messages || []);
      setQuestion("");
      setValidationWarning("");
    } catch (error) {
      setAnswer({ state: "error", data: null, error: errorMessage(error) });
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    listConversations()
      .then((items) => {
        if (cancelled) return;
        setConversations(items);
        if (items.length > 0) loadConversation(items[0].id);
      })
      .catch(() => {
        if (!cancelled) setConversations([]);
      });
    return () => {
      cancelled = true;
    };
  }, [loadConversation]);

  const selectExample = useCallback((example) => {
    setQuestion(example);
    setValidationWarning("");
  }, []);

  const resetAssistant = useCallback(() => {
    setActiveConversationId(null);
    setMessages([]);
    setQuestion("");
    setValidationWarning("");
    setAnswer(INITIAL_ANSWER);
  }, []);

  const verifyConnection = useCallback(async () => {
    setHealth({ state: "checking", message: "" });
    try {
      const info = await checkHealth();
      if (info && info.database && info.model_available) {
        setHealth({
          state: "success",
          message: `API, base et modèle disponibles · ${info.model || "modèle inconnu"}`,
        });
      } else if (info && info.database) {
        setHealth({
          state: "warning",
          message: `Base disponible, mais le modèle ${info.model || "configuré"} est indisponible dans Ollama.`,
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
      let conversationId = activeConversationId;
      if (!conversationId) {
        const title = trimmed.length > 120 ? `${trimmed.slice(0, 117)}...` : trimmed;
        const created = await createConversation(title);
        conversationId = created.id;
        setActiveConversationId(conversationId);
      }

      const data = await askConversation(conversationId, trimmed);
      const conversation = await getConversation(conversationId);
      setMessages(conversation.messages || []);
      await refreshConversations();
      setQuestion("");
      setAnswer({ state: "success", data, error: null });
    } catch (error) {
      setAnswer({ state: "error", data: null, error: errorMessage(error) });
    }
  }, [activeConversationId, question, refreshConversations]);

  return {
    question,
    setQuestion,
    selectExample,
    resetAssistant,
    validationWarning,
    health,
    answer,
    conversations,
    activeConversationId,
    messages,
    historyLoading,
    verifyConnection,
    loadConversation,
    submitQuestion,
  };
}
