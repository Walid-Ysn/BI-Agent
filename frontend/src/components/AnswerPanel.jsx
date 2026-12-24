import DashboardGrid from "./DashboardGrid.jsx";

function Notice({ tone, title, children, role }) {
  return (
    <div className={`notice notice--${tone}`} role={role}>
      {title && <p className="notice__title">{title}</p>}
      <p className="notice__body">{children}</p>
    </div>
  );
}

export default function AnswerPanel({ answer }) {
  if (answer.state === "idle") {
    return (
      <section className="answer answer--idle" aria-live="polite">
        <h2 className="answer__heading">Aucune analyse</h2>
        <p className="answer__idle-text">
          Les graphiques, indicateurs et tableaux générés s’afficheront ici.
        </p>
      </section>
    );
  }

  if (answer.state === "loading") {
    return (
      <section className="answer" aria-live="polite" aria-busy="true">
        <div className="loading" role="status">
          <div className="loading__row">
            <span className="spinner spinner--accent" aria-hidden="true" />
            <p className="loading__text">
              Le modèle local analyse votre question et prépare le dashboard…
            </p>
          </div>
          <div className="loading__track" aria-hidden="true">
            <span className="loading__bar" />
          </div>
        </div>
      </section>
    );
  }

  if (answer.state === "error") {
    return (
      <section className="answer" aria-live="polite">
        <Notice tone="error" title="Échec de l’analyse" role="alert">
          {answer.error}
        </Notice>
      </section>
    );
  }

  const data = answer.data || {};
  const widgets = Array.isArray(data.widgets) ? data.widgets : [];

  return (
    <section className="answer" aria-live="polite">
      <header className="answer__head">
        <div>
          <div className="answer__title-row">
            <span className="answer__dot" aria-hidden="true" />
            <h2 className="answer__heading">Dashboard</h2>
          </div>
          {data.summary && <p className="answer__explanation">{data.summary}</p>}
        </div>
      </header>

      {widgets.length > 0 ? (
        <DashboardGrid widgets={widgets} />
      ) : (
        <Notice tone="info" title="Aucun widget généré">
          {data.summary || "La question n’a pas produit de résultat à afficher."}
        </Notice>
      )}
    </section>
  );
}
