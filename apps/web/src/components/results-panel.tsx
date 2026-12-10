"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { getResults, isUnauthenticated, type ResultCounts, type ResultItem, type Results } from "@/lib/api";
import { formatPercent } from "@/lib/comparison-view";
import { formatDate } from "@/lib/format";
import { change, kindLabel } from "@/lib/results-view";
import { SignInPrompt } from "./sign-in-prompt";

/** ADR-0018: how TabForge does on the user's own songs (tracks with a correct tab). */
export function ResultsPanel() {
  const [results, setResults] = useState<Results | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [needsLogin, setNeedsLogin] = useState(false);

  useEffect(() => {
    const ctrl = new AbortController();
    getResults(ctrl.signal)
      .then(setResults)
      .catch((err: unknown) => {
        if (ctrl.signal.aborted) return;
        if (isUnauthenticated(err)) setNeedsLogin(true);
        else setError(err instanceof Error ? err.message : "Não foi possível carregar os resultados.");
      });
    return () => ctrl.abort();
  }, []);

  if (needsLogin) return <SignInPrompt />;
  if (error) return <p role="alert" className="error">{error}</p>;
  if (!results) return <p className="muted" role="status">A medir as suas músicas…</p>;
  if (results.items.length === 0) {
    return (
      <div className="card empty">
        <p>
          Ainda não há músicas com a tab certa. Abra uma tab, importe a tab certa (.gp) em &quot;Comparar com a tab
          certa&quot; e ela aparece aqui.
        </p>
      </div>
    );
  }
  return (
    <>
      <section className="results-totals" aria-label="Totais">
        {results.totals.map((t) => (
          <div key={t.source_kind} className="card result-total">
            <h2>{kindLabel(t.source_kind)}</h2>
            <p className="muted">
              {t.songs} {t.songs === 1 ? "pista" : "pistas"} · {t.reference_notes} notas na tab certa
            </p>
            <Metrics counts={t} />
          </div>
        ))}
      </section>
      <div className="table-scroll">
        <table className="results-table">
          <caption className="sr-only">Resultados por música e pista</caption>
          <thead>
            <tr>
              <th scope="col">Música</th>
              <th scope="col">Gravação</th>
              <th scope="col">Notas encontradas</th>
              <th scope="col">Notas a mais</th>
              <th scope="col">Posições certas</th>
              <th scope="col">Transcrita</th>
            </tr>
          </thead>
          <tbody>
            {results.items.map((it) => (
              <Row key={`${it.tab_id}-${it.track_index}`} item={it} />
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted results-note">
        Mede só a transcrição da IA (as edições e correções não contam). A seta mostra a diferença, em pontos, para a
        transcrição anterior da mesma música.
      </p>
    </>
  );
}

function Metrics({ counts }: { counts: ResultCounts }) {
  return (
    <dl className="result-metrics">
      <div>
        <dt>Notas encontradas</dt>
        <dd>{formatPercent(counts.recall)}</dd>
      </div>
      <div>
        <dt>Notas a mais</dt>
        <dd>{formatPercent(counts.ai_notes ? 1 - counts.precision : null)}</dd>
      </div>
      <div>
        <dt>Posições certas</dt>
        <dd>{formatPercent(counts.position_accuracy)}</dd>
      </div>
    </dl>
  );
}

function Cell({ latest, previous, lowerIsBetter = false }: { latest: number | null; previous: number | null; lowerIsBetter?: boolean }) {
  const delta = change(latest, previous);
  const better = delta.startsWith("+") !== lowerIsBetter;
  return (
    <td>
      {formatPercent(latest)}
      {delta && delta !== "=" && (
        <span className={`delta ${better ? "delta-up" : "delta-down"}`}> {delta}</span>
      )}
    </td>
  );
}

function Row({ item }: { item: ResultItem }) {
  const { latest, previous } = item;
  const extra = (r: typeof latest) => (r && r.ai_notes ? 1 - r.precision : null);
  return (
    <tr>
      <th scope="row">
        <Link href={`/tabs/${encodeURIComponent(item.tab_id)}`}>{item.title}</Link>
        <span className="muted results-track"> {item.track_name ?? `pista ${item.track_index + 1}`}</span>
      </th>
      <td>{kindLabel(item.source_kind)}</td>
      {latest ? (
        <>
          <Cell latest={latest.recall} previous={previous?.recall ?? null} />
          <Cell latest={extra(latest)} previous={extra(previous)} lowerIsBetter />
          <Cell latest={latest.position_accuracy} previous={previous?.position_accuracy ?? null} />
          <td>{formatDate(latest.created_at)}</td>
        </>
      ) : (
        <td colSpan={4} className="muted">
          A transcrição atual não tem esta pista.
        </td>
      )}
    </tr>
  );
}
