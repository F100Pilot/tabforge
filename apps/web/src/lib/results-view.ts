/** Presentation helpers for the "Resultados" page and "Transcrever outra vez" (ADR-0018; pt-PT). */
import { isUnauthenticated, ProblemError } from "./api";

export function kindLabel(kind: string | null): string {
  if (kind === "guitar_stem") return "Só a guitarra";
  if (kind === "mix") return "Guitarra com banda";
  return "—";
}

/** ADR-0020: the transcription counted twice (or half) the beats of the correct tab. */
export function tempoNote(ratio: number): string {
  if (ratio > 1.5) return "andamento a dobrar";
  if (ratio < 0.75) return "andamento a metade";
  return "";
}

/** ADR-0019: the Demucs stems a band transcription came from. */
export function separationLabel(separation: string | null): string {
  if (separation === "guitar") return "Pista guitarra";
  if (separation === "guitar_other_piano") return "Guitarra + outros";
  return "";
}

/** Change from the previous transcription in percentage points ("+5", "−3", "="); "" if unknown. */
export function change(latest: number | null, previous: number | null): string {
  if (latest === null || previous === null) return "";
  const points = Math.round((latest - previous) * 100);
  if (points === 0) return "=";
  return points > 0 ? `+${points}` : `−${-points}`;
}

export function retranscribeProblemMessage(err: unknown): string {
  if (isUnauthenticated(err)) return "A sessão expirou. Entre outra vez.";
  if (err instanceof ProblemError) {
    switch (err.code) {
      case "already_transcribing":
        return "Esta tab já está a ser transcrita.";
      case "audio_unavailable":
        return "A gravação desta tab já não está guardada; carregue o ficheiro outra vez.";
      case "quota_exceeded":
        return "Chegou ao limite de transcrições de hoje.";
    }
    return err.message;
  }
  return "Não foi possível transcrever outra vez.";
}
