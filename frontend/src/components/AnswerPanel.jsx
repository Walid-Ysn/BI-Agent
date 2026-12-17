import { useEffect, useRef, useState } from "react";

import ResultTable from "./ResultTable.jsx";

function Notice({ tone, title, children, role }) {
  return (
    <div className={`notice notice--${tone}`} role={role}>
      {title && <p className="notice__title">{title}</p>}
      <p className="notice__body">{children}</p>
    </div>
  );
}

function extractFilters(sql) {
  if (!sql) {
    return "";
  }
  const match = sql.match(
    /\bwhere\b([\s\S]*?)(?:\bgroup\s+by\b|\bhaving\b|\border\s+by\b|\blimit\b|\boffset\b|;|$)/i,
  );
  if (!match) {
    return "";
  }
  return match[1].replace(/\s+/g, " ").trim();
}

function ChartHint({ hint }) {
  if (!hint) {
    return null;
  }

  const details =
    hint.type === "kpi"
      ? `Indicateur : ${hint.value}`
      : hint.x && hint.y?.length
        ? `Axe : ${hint.x} · Mesures : ${hint.y.join(", ")}`
        : "Les résultats contiennent des mesures numériques.";

  return (
    <div className="chart-hint" role="status">
      <p className="chart-hint__title">Suggestion de visualisation · {hint.type}</p>
      <p className="chart-hint__body">{details}</p>
      {hint.reason && <p className="chart-hint__reason">{hint.reason}</p>}
    </div>
  );
}

function SqlPanel({ sql }) {
  const [copyState, setCopyState] = useState("idle");
  const timerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) {
        window.clearTimeout(timerRef.current);
      }
    };
  }, []);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(sql);
      setCopyState("copied");
    } catch {
      setCopyState("error");
    }
    if (timerRef.current) {
      window.clearTimeout(timerRef.current);
    }
    timerRef.current = window.setTimeout(() => setCopyState("idle"), 2000);
  }

  const label =
    copyState === "copied"
      ? "SQL copié"
      : copyState === "error"
        ? "Copie impossible"
        : "Copier le SQL";

  return (
    <details className="sql-panel">
      <summary>SQL généré</summary>
      <div className="sql-panel__body">
        <div className="sql-panel__toolbar">
          <button
            type="button"
            className="btn btn--small"
            onClick={handleCopy}
            aria-label="Copier le SQL généré"
          >
            {label}
          </button>
        </div>
        <pre className="sql-code" tabIndex={0}>
          <code>{sql}</code>
        </pre>
      </div>
    </details>
  );
}

function AnswerMeta({ data, rowCount }) {
  const label = rowCount === 1 ? "1 ligne" : `${rowCount} lignes`;
  return (
    <p className="answer__meta">
      <span>{label}</span>
      <span aria-hidden="true">·</span>
      <span>{data.duration_ms ?? 0} ms</span>
      <span aria-hidden="true">·</span>
      <span>modèle {data.model || "inconnu"}</span>
    </p>
  );
}

export default function AnswerPanel({ answer }) {
  if (answer.state === "idle") {
    return (
      <section className="answer answer--idle" aria-live="polite">
        <h2 className="answer__heading">Aucune analyse</h2>
        <p className="answer__idle-text">
          Le résultat, les hypothèses, les filtres appliqués et le SQL généré s’afficheront ici.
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
              Le modèle local analyse votre question et prépare une requête sécurisée…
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

  if (data.status === "ok") {
    const rows = data.rows || [];
    const assumptions = data.assumptions || [];
    const filters = extractFilters(data.sql);

    return (
      <section className="answer" aria-live="polite">
        <header className="answer__head">
          <div>
            <div className="answer__title-row">
              <span className="answer__dot" aria-hidden="true" />
              <h2 className="answer__heading">Résultat</h2>
            </div>
            {data.explanation && <p className="answer__explanation">{data.explanation}</p>}
          </div>
          <AnswerMeta data={data} rowCount={rows.length} />
        </header>

        {rows.length > 0 ? (
          <ResultTable columns={data.columns} rows={rows} />
        ) : (
          <Notice tone="info" title="Aucune ligne retournée">
            La requête s’est exécutée sans erreur, mais aucun enregistrement ne correspond aux
            filtres.
          </Notice>
        )}

        {data.truncated && (
          <Notice tone="warning" title="Résultats tronqués">
            Résultats limités à la limite de lignes configurée.
          </Notice>
        )}

        <ChartHint hint={data.chart_hint} />

        <div className="answer__block">
          <h3 className="answer__label">Hypothèses</h3>
          {assumptions.length > 0 ? (
            <ul className="answer__list">
              {assumptions.map((item, index) => (
                <li key={`${index}-${item}`}>{item}</li>
              ))}
            </ul>
          ) : (
            <p className="answer__value answer__value--muted">Aucune hypothèse signalée</p>
          )}
        </div>

        <div className="answer__block">
          <h3 className="answer__label">Filtres appliqués</h3>
          {filters ? (
            <code className="answer__filters">{filters}</code>
          ) : (
            <p className="answer__value answer__value--muted">Aucun filtre dans la requête</p>
          )}
        </div>

        {data.sql && <SqlPanel sql={data.sql} />}
      </section>
    );
  }

  if (data.status === "needs_clarification") {
    const assumptions = data.assumptions || [];
    return (
      <section className="answer" aria-live="polite">
        <Notice tone="info" title="Précision demandée" role="status">
          {data.explanation || "Pouvez-vous préciser votre question ?"}
        </Notice>
        {assumptions.length > 0 && (
          <div className="answer__block">
            <h3 className="answer__label">Hypothèses</h3>
            <ul className="answer__list">
              {assumptions.map((item, index) => (
                <li key={`${index}-${item}`}>{item}</li>
              ))}
            </ul>
          </div>
        )}
        <p className="answer__value answer__value--muted">
          Reformulez la question pour indiquer l’indicateur, la période ou le regroupement
          attendu. Aucune requête n’a été exécutée.
        </p>
      </section>
    );
  }

  return (
    <section className="answer" aria-live="polite">
      <Notice tone="warning" title="Demande hors périmètre" role="status">
        {data.explanation || "Cette demande est hors périmètre."}
      </Notice>
      <p className="answer__value answer__value--muted">
        L’assistant répond aux questions sur les ventes, les commandes, les livraisons et les
        notes clients. Aucune requête n’a été exécutée.
      </p>
    </section>
  );
}
