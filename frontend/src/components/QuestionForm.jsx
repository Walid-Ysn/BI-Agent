const EXAMPLES = [
  "Quel est le chiffre d’affaires par catégorie ?",
  "Combien de commandes par mois en 2018 ?",
  "Quels sont les délais moyens par état ?",
];

export default function QuestionForm({
  question,
  onChange,
  onSelectExample,
  onSubmit,
  loading,
  warning,
}) {
  function handleExample(example) {
    onSelectExample(example);
    window.requestAnimationFrame(() => {
      document.getElementById("question")?.focus();
    });
  }

  return (
    <section className="composer" aria-labelledby="composer-heading">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <div className="composer__head">
          <label htmlFor="question" id="composer-heading" className="composer__label">
            Votre question
          </label>
          <span className="composer__counter" aria-hidden="true">
            {question.length} / 1000
          </span>
        </div>

        <textarea
          id="question"
          className="composer__input"
          value={question}
          onChange={(event) => onChange(event.target.value)}
          placeholder="Ex. : Quel est le chiffre d’affaires des articles par catégorie ?"
          rows={4}
          maxLength={1000}
          disabled={loading}
          aria-describedby={warning ? "question-warning" : undefined}
        />

        {warning && (
          <p id="question-warning" className="notice notice--warning" role="alert">
            {warning}
          </p>
        )}

        <div className="composer__footer">
          <div className="examples">
            <span id="examples-label" className="examples__label">
              Exemples
            </span>
            <ul className="examples__list" aria-labelledby="examples-label">
              {EXAMPLES.map((example) => (
                <li key={example}>
                  <button
                    type="button"
                    className="example"
                    onClick={() => handleExample(example)}
                    disabled={loading}
                  >
                    {example}
                  </button>
                </li>
              ))}
            </ul>
          </div>

          <div className="composer__actions">
            <button type="submit" className="btn btn--primary" disabled={loading}>
              {loading ? (
                <>
                  <span className="spinner" aria-hidden="true" />
                  Analyse en cours…
                </>
              ) : (
                "Analyser"
              )}
            </button>
          </div>
        </div>
      </form>
    </section>
  );
}
