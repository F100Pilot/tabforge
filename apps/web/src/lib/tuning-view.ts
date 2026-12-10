/** Presentation helpers for the ADR-0011 "Aprendizagem" card (pure, pt-PT). */
import { ProblemError, type Tuning, type TuningStatus } from "./api";
import { formatPercent } from "./comparison-view";

export const POLL_INTERVAL_MS = 3000;
export const POLL_MAX_MS = 120_000;

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export function statusLine(t: Tuning): string {
  switch (t.status) {
    case "none":
      return `Ainda não aprendeu: compare pelo menos ${plural(t.min_tabs, "tab", "tabs")} com a tab certa (${t.min_notes} notas).`;
    case "stale":
      return "A aprender com as suas tabs…";
    case "ready":
      return `Aprendeu com ${plural(t.tabs, "tab", "tabs")} (${plural(t.notes, "nota", "notas")}).`;
    case "insufficient":
      return `Dados insuficientes: ${plural(t.tabs, "tab", "tabs")}, ${plural(t.notes, "nota", "notas")}; precisa de ${plural(t.min_tabs, "tab", "tabs")} e ${t.min_notes} notas.`;
  }
}

export function accuracyLine(t: Tuning): string | null {
  if (t.status !== "ready" || t.default_accuracy === null || t.tuned_accuracy === null) return null;
  return `Posições certas: ${formatPercent(t.default_accuracy)} → ${formatPercent(t.tuned_accuracy)} (medido em notas que não serviram para aprender)`;
}

export function inUseLine(t: Tuning): string | null {
  if (t.status !== "ready") return null;
  return t.in_use
    ? "Em uso nas próximas transcrições."
    : "Os pesos aprendidos não melhoraram; continua com os pesos de origem.";
}

const WEIGHT_LABELS = [
  ["span", "Abertura da mão"],
  ["height", "Altura no braço"],
  ["move", "Movimento"],
  ["open_move", "Movimento com corda solta"],
] as const;

export function weightRows(t: Tuning): Array<{ key: string; label: string; value: string }> {
  const w = t.weights;
  if (!w) return [];
  return WEIGHT_LABELS.map(([key, label]) => ({ key, label, value: (Math.round(w[key] * 100) / 100).toString().replace(".", ",") }));
}

export function shouldPoll(status: TuningStatus, elapsedMs: number): boolean {
  return status === "stale" && elapsedMs < POLL_MAX_MS;
}

export function tuningProblemMessage(err: unknown): string {
  if (err instanceof ProblemError) return err.message;
  return "Não foi possível contactar o servidor.";
}

const TEMPO_WORDS: Record<string, string> = {
  "0.5": "conta metade das batidas detetadas (andamento a metade)",
  "1": "usa as batidas detetadas",
  "2": "conta o dobro das batidas detetadas (andamento a dobrar)",
};
const TRIPLET_WORDS: Record<string, string> = {
  "0": "sem tercinas",
  "0.25": "tercinas só quando muito claras",
  "0.5": "tercinas como antes",
  "0.75": "tercinas mais facilmente",
  "1": "tercinas sempre que encaixam melhor",
};

/** ADR-0021: the learnt rhythm, in a few lines for the "Aprendizagem" card. */
export function rhythmLines(r: Tuning["rhythm"]): string[] {
  switch (r.status) {
    case "none":
      return [`Ritmo: ainda não aprendeu (precisa de ${r.min_songs} músicas com a tab certa, transcritas desde esta versão).`];
    case "stale":
      return ["Ritmo: a aprender…"];
    case "insufficient":
      return [
        `Ritmo: ainda não aprendeu (${plural(r.songs, "música", "músicas")} com os dados do ritmo; precisa de ${r.min_songs}).`,
      ];
    case "ready": {
      const lines = [`Ritmo: aprendeu com ${plural(r.songs, "música", "músicas")}.`];
      if (r.default_accuracy !== null && r.tuned_accuracy !== null) {
        lines.push(
          `Ritmo certo: ${formatPercent(r.default_accuracy)} → ${formatPercent(r.tuned_accuracy)} (medido em músicas que não serviram para aprender)`,
        );
      }
      if (r.in_use && r.tempo_factor !== null && r.triplet_ratio !== null) {
        const tempo = TEMPO_WORDS[String(r.tempo_factor)] ?? "";
        const triplets = TRIPLET_WORDS[String(r.triplet_ratio)] ?? "";
        lines.push(`Em uso: ${[tempo, triplets].filter(Boolean).join("; ")}.`);
      } else {
        lines.push("O ritmo aprendido não melhorou; continua o de origem.");
      }
      return lines;
    }
  }
}
