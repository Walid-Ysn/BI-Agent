function formatConversationDate(value) {
  if (!value) return "";
  return new Intl.DateTimeFormat("fr-FR", { day: "2-digit", month: "short" }).format(
    new Date(value),
  );
}

export default function Sidebar({
  health,
  onCheckHealth,
  onNewAnalysis,
  onSelectConversation,
  conversations,
  activeConversationId,
  loading,
}) {
  const busy = health.state === "checking";

  return (
    <aside className="sidebar" aria-label="Navigation">
      <div className="brand">
        <span className="brand__mark" aria-hidden="true">
          T→SQL
        </span>
        <div>
          <p className="brand__name">Assistant BI</p>
          <p className="brand__tag">Text-to-SQL</p>
        </div>
      </div>

      <button
        type="button"
        className="btn btn--secondary sidebar__new"
        onClick={onNewAnalysis}
        disabled={loading}
      >
        <svg
          className="icon"
          viewBox="0 0 16 16"
          width="16"
          height="16"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          aria-hidden="true"
        >
          <path d="M8 3v10M3 8h10" />
        </svg>
        Nouvelle analyse
      </button>

      <nav className="sidebar__nav" aria-labelledby="history-heading">
        <h2 id="history-heading" className="section-title">
          Historique
        </h2>
        {conversations.length === 0 ? (
          <p className="sidebar__empty">Vos conversations persistantes apparaîtront ici.</p>
        ) : (
          <ul className="conversation-list">
            {conversations.map((conversation) => (
              <li key={conversation.id}>
                <button
                  type="button"
                  className={`conversation-item${
                    conversation.id === activeConversationId ? " conversation-item--active" : ""
                  }`}
                  onClick={() => onSelectConversation(conversation.id)}
                  disabled={loading}
                >
                  <span className="conversation-item__title">{conversation.title}</span>
                  <span className="conversation-item__meta">
                    {formatConversationDate(conversation.updated_at)}
                    {conversation.message_count > 0 ? ` · ${conversation.message_count}` : ""}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </nav>

      <div className="sidebar__footer">
        <p
          className={`health health--${health.message ? health.state : "idle"}`}
          role="status"
          aria-live="polite"
        >
          {health.message || "Connexion non vérifiée"}
        </p>
        <button
          type="button"
          className="btn btn--small sidebar__check"
          onClick={onCheckHealth}
          disabled={busy}
        >
          {busy ? "Vérification…" : "Vérifier la connexion"}
        </button>
      </div>
    </aside>
  );
}
