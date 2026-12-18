import positions from "@/data/coalition-positions.json";

/**
 * The coalition's published position on a bill or memo, decided in the review tool
 * (BuildPhillyNow/bpn-review). The data file is written by `npm run export:positions`
 * in that repo and committed here, so each published position is a reviewed git change.
 * It holds decisions only: no reviewer names, votes, or notes.
 */
export type CoalitionOutcome = "endorse" | "amend" | "oppose" | "watch";

export interface CoalitionPosition {
  /** Matches Bill.id, e.g. "HB2186" or "house-memo-47776". */
  ref: string;
  outcome: CoalitionOutcome;
  /** ISO date the decision was recorded. */
  decidedAt: string;
  rationale?: string | null;
  amendments?: string | null;
}

export const OUTCOME_LABEL: Record<CoalitionOutcome, string> = {
  endorse: "Endorse",
  amend: "Endorse with amendments",
  oppose: "Oppose",
  watch: "Keep watching",
};

export const POSITIONS_BY_REF: Map<string, CoalitionPosition> = new Map(
  (positions as CoalitionPosition[]).map((p) => [p.ref, p]),
);
