import { useAssistant } from "./hooks/useAssistant.js";
import { useEffect, useRef } from "react";
import AnswerPanel from "./components/AnswerPanel.jsx";
import QuestionForm from "./components/QuestionForm.jsx";
import Sidebar from "./components/Sidebar.jsx";

function ConversationThread({ messages }) {
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length]);

  return (
    <div className="conversation-thread" aria-live="polite">
      {messages.map((message) => {
        if (message.role === "user") {
          return (
            <div className="message message--user" key={message.id}>
              <p className="message__label">Vous</p>
              <p className="message__content">{message.content}</p>
            </div>
          );
        }

        if (message.payload) {
          return (
            <div className="message message--assistant" key={message.id}>
              <p className="message__label">Assistant BI</p>
              <AnswerPanel answer={{ state: "success", data: message.payload, error: null }} />
            </div>
          );
        }

        return (
          <div className="message message--assistant" key={message.id}>
            <p className="message__label">Assistant BI</p>
            <p className="message__content">{message.content}</p>
          </div>
        );
      })}
      <div ref={endRef} aria-hidden="true" />
    </div>
  );
}

export default function App() {
  const {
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
  } = useAssistant();
  const loading = answer.state === "loading" || historyLoading;
  const activeConversation = conversations.find(
    (conversation) => conversation.id === activeConversationId,
  );
  const emptyAnswer = historyLoading ? { state: "loading" } : answer;

  return (
    <div className="app-shell">
      <Sidebar
        health={health}
        onCheckHealth={verifyConnection}
        onNewAnalysis={resetAssistant}
        onSelectConversation={loadConversation}
        conversations={conversations}
        activeConversationId={activeConversationId}
        loading={loading}
      />

      <main className="workspace">
        <header className="chat-header">
          <div className="chat-header__identity">
            <p className="chat-header__eyebrow">Assistant BI · Text-to-SQL</p>
            <h1 className="chat-header__title">
              {activeConversation?.title || "Nouvelle conversation"}
            </h1>
          </div>
          <p className="chat-header__hint">
            {activeConversation
              ? `${activeConversation.message_count} messages persistants`
              : "Posez une question sur les ventes, commandes ou livraisons"}
          </p>
        </header>

        <section className="chat-scroll" aria-label="Conversation">
          {messages.length > 0 ? (
            <>
              <ConversationThread messages={messages} />
              {(answer.state === "loading" || answer.state === "error") && (
                <AnswerPanel answer={answer} />
              )}
            </>
          ) : (
            <div className="chat-empty">
              <div className="chat-empty__mark">T→SQL</div>
              <h2 className="chat-empty__title">Que souhaitez-vous analyser ?</h2>
              <p className="chat-empty__text">
                Vos conversations restent disponibles dans la barre latérale. Les réponses BI,
                le SQL et les résultats seront conservés dans ce fil.
              </p>
              {emptyAnswer.state !== "idle" && <AnswerPanel answer={emptyAnswer} />}
            </div>
          )}
        </section>

        <div className="composer-dock">
          <QuestionForm
            question={question}
            onChange={setQuestion}
            onSelectExample={selectExample}
            onSubmit={submitQuestion}
            loading={loading}
            warning={validationWarning}
          />
          <footer className="footer">
            <p>Les requêtes sont validées en lecture seule avant exécution.</p>
          </footer>
        </div>
      </main>
    </div>
  );
}
