import { useAssistant } from "./hooks/useAssistant.js";
import AnswerPanel from "./components/AnswerPanel.jsx";
import QuestionForm from "./components/QuestionForm.jsx";
import Sidebar from "./components/Sidebar.jsx";

export default function App() {
  const {
    question,
    setQuestion,
    selectExample,
    resetAssistant,
    validationWarning,
    health,
    answer,
    verifyConnection,
    submitQuestion,
  } = useAssistant();
  const loading = answer.state === "loading";

  return (
    <div className="app-shell">
      <Sidebar
        health={health}
        onCheckHealth={verifyConnection}
        onNewAnalysis={resetAssistant}
        loading={loading}
      />

      <main className="workspace">
        <header className="page-head">
          <h1 className="page-head__title">Assistant BI</h1>
          <p className="page-head__subtitle">
            Posez une question sur les ventes, les commandes ou les livraisons en français.
          </p>
        </header>

        <QuestionForm
          question={question}
          onChange={setQuestion}
          onSelectExample={selectExample}
          onSubmit={submitQuestion}
          loading={loading}
          warning={validationWarning}
        />

        <AnswerPanel answer={answer} />

        <footer className="footer">
          <p>
            Prototype local · En mode local, les résultats utilisent le datamart SQLite
            construit à partir des fichiers de data/.
          </p>
        </footer>
      </main>
    </div>
  );
}
