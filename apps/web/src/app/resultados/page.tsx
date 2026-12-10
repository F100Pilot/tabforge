import { ResultsPanel } from "@/components/results-panel";

export const metadata = { title: "Resultados · TabForge" };

export default function ResultsPage() {
  return (
    <div className="page">
      <h1>Resultados</h1>
      <p className="muted">
        Como a TabForge transcreve as suas músicas, comparadas com a tab certa. Depois de atualizar a aplicação, abra uma
        música e carregue em &quot;Transcrever outra vez&quot; para ver aqui se melhorou.
      </p>
      <ResultsPanel />
    </div>
  );
}
