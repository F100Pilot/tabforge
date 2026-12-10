import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getResults, parseResults, ProblemError, retranscribeTab } from "./api";
import { change, kindLabel, retranscribeProblemMessage, separationLabel, tempoNote } from "./results-view";

const counts = { reference_notes: 4, ai_notes: 5, matched: 3, positions_ok: 2, recall: 0.75, precision: 0.6, f1: 0.6667, position_accuracy: 0.6667, timing_ok: 2, timing_accuracy: 0.6667 };
const rev = (id: string, extra: object = {}) => ({ revision_id: id, created_at: "2026-12-10T10:00:00Z", separation: "guitar", tempo_ratio: 1, ...counts, ...extra });
const body = {
  items: [
    {
      tab_id: "t1", title: "Riff", track_index: 0, track_name: "Lead", reference_filename: "song.gp5",
      reference_track: "Lead", source_kind: "mix", latest: rev("r2", { recall: 0.8 }), previous: rev("r1"),
    },
    {
      tab_id: "t2", title: "Outra", track_index: 1, track_name: null, reference_filename: "x.gp",
      reference_track: "Rhythm", source_kind: null, latest: null, previous: null,
    },
  ],
  totals: [{ source_kind: "mix", songs: 1, off_tempo: 0, ...counts }],
};
const p = (status: number, code: string, detail = "d") => new ProblemError({ status, code, title: code, detail });

describe("results (ADR-0018)", () => {
  beforeEach(() => vi.stubEnv("NEXT_PUBLIC_API_URL", "http://localhost:8000"));
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("parses the results", () => {
    const r = parseResults(body);
    expect(r.items[0].latest?.recall).toBe(0.8);
    expect(r.items[0].latest?.separation).toBe("guitar");
    expect(r.items[1].latest).toBeNull();
    expect(r.totals[0].songs).toBe(1);
    expect(() => parseResults({ items: [{}], totals: [] })).toThrow();
  });

  it("gets /v1/results and posts a retranscription", async () => {
    const job = { id: "j2", status: "queued", stage: null, attempts: 0, error_code: null, tab_id: "t1", created_at: "x", updated_at: "x" };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }))
      .mockResolvedValueOnce(new Response(JSON.stringify(job), { status: 201, headers: { "Content-Type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    expect((await getResults()).items).toHaveLength(2);
    expect((await retranscribeTab("t1", "guitar_other_piano")).id).toBe("j2");
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/v1\/results$/);
    expect(String(fetchMock.mock.calls[1][0])).toMatch(/\/v1\/tabs\/t1\/retranscribe$/);
    expect((fetchMock.mock.calls[1][1] as RequestInit).method).toBe("POST");
    expect(JSON.parse(String((fetchMock.mock.calls[1][1] as RequestInit).body))).toEqual({ separation: "guitar_other_piano" });
  });

  it("names the kinds of recording", () => {
    expect(kindLabel("guitar_stem")).toBe("Só a guitarra");
    expect(kindLabel("mix")).toBe("Guitarra com banda");
    expect(kindLabel(null)).toBe("—");
  });

  it("says when the transcription is at another tempo (ADR-0020)", () => {
    expect(tempoNote(1)).toBe("");
    expect(tempoNote(2)).toBe("andamento a dobrar");
    expect(tempoNote(0.5)).toBe("andamento a metade");
  });

  it("names the separations (ADR-0019)", () => {
    expect(separationLabel("guitar")).toBe("Pista guitarra");
    expect(separationLabel("guitar_other_piano")).toBe("Guitarra + outros");
    expect(separationLabel(null)).toBe("");
  });

  it("shows the change in percentage points", () => {
    expect(change(0.8, 0.75)).toBe("+5");
    expect(change(0.7, 0.75)).toBe("−5");
    expect(change(0.75, 0.75)).toBe("=");
    expect(change(0.8, null)).toBe("");
    expect(change(null, 0.5)).toBe("");
  });

  it("explains why it cannot transcribe again", () => {
    expect(retranscribeProblemMessage(p(409, "already_transcribing"))).toMatch(/já está a ser transcrita/);
    expect(retranscribeProblemMessage(p(409, "audio_unavailable"))).toMatch(/gravação/);
    expect(retranscribeProblemMessage(p(429, "quota_exceeded"))).toMatch(/limite/);
    expect(retranscribeProblemMessage(p(401, "unauthenticated"))).toMatch(/sessão/);
    expect(retranscribeProblemMessage(new Error("x"))).toBe("Não foi possível transcrever outra vez.");
  });
});
