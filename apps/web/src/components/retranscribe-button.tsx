"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { retranscribeTab } from "@/lib/api";
import { retranscribeProblemMessage } from "@/lib/results-view";

/**
 * ADR-0018: "Transcrever outra vez" with the current TabForge. Asks first (the new transcription
 * becomes the tab's current revision), then follows the job; when it is done the job page comes
 * back to this tab.
 */
export function RetranscribeButton({ tabId }: { tabId: string }) {
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const job = await retranscribeTab(tabId);
      setConfirming(false);
      router.push(`/jobs/${encodeURIComponent(job.id)}`);
    } catch (err) {
      setError(retranscribeProblemMessage(err));
      setConfirming(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="retranscribe">
      {confirming ? (
        <div className="song-confirm" role="group" aria-label="Confirmar transcrever outra vez">
          <span>Transcrever outra vez com a versão atual? A pauta atual fica no histórico.</span>
          <button type="button" className="btn btn-small btn-primary" disabled={busy} onClick={() => void start()}>
            {busy ? "A pedir…" : "Transcrever"}
          </button>
          <button type="button" className="btn btn-small" disabled={busy} onClick={() => setConfirming(false)}>
            Cancelar
          </button>
        </div>
      ) : (
        <button type="button" className="btn" onClick={() => setConfirming(true)}>
          Transcrever outra vez
        </button>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </div>
  );
}
