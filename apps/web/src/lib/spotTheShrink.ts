import { VERIFIED_SHRINK_CASES, type VerifiedShrinkCase } from "./verifiedShrinkCases.ts";

export type SpotSide = "left" | "right";
export type SpotMode = "guided" | "challenge";
export interface SpotRound { entry: VerifiedShrinkCase; shrunkSide: SpotSide }

export function buildSpotRounds(random: () => number = Math.random): SpotRound[] {
  // Start with the clearest quantity reductions, keeping every value tied to its source.
  return [...VERIFIED_SHRINK_CASES]
    .sort((a, b) => b.oldQuantity / b.newQuantity - a.oldQuantity / a.newQuantity)
    .map(entry => ({ entry, shrunkSide: random() < 0.5 ? "left" : "right" }));
}

export function spotCard(round: SpotRound, side: SpotSide) {
  const reduced = side === round.shrunkSide;
  return {
    reduced,
    quantity: reduced ? round.entry.newQuantity : round.entry.oldQuantity,
    price: reduced ? round.entry.prices.next : round.entry.prices.old,
    contentsShare: reduced ? round.entry.newQuantity / round.entry.oldQuantity : 1,
  };
}

export interface SpotState {
  rounds: SpotRound[];
  index: number;
  picked: SpotSide | null;
  score: number;
  mode: SpotMode;
  hinted: boolean;
}
export function createSpotState(rounds: SpotRound[], mode: SpotMode = "guided"): SpotState {
  if (!rounds.length) throw new Error("The game requires sourced quantity cases");
  return { rounds, index: 0, picked: null, score: 0, mode, hinted: false };
}

export type SpotAction =
  | { type: "choose"; side: SpotSide }
  | { type: "next" }
  | { type: "hint" }
  | { type: "mode"; mode: SpotMode }
  | { type: "restart"; rounds: SpotRound[] };

export function spotReducer(state: SpotState, action: SpotAction): SpotState {
  switch (action.type) {
    case "choose":
      if (state.picked !== null) return state;
      return { ...state, picked: action.side,
        score: state.score + Number(action.side === state.rounds[state.index].shrunkSide) };
    case "next":
      if (state.picked === null || state.index + 1 >= state.rounds.length) return state;
      return { ...state, index: state.index + 1, picked: null, hinted: false };
    case "hint":
      return state.picked === null ? { ...state, hinted: true } : state;
    case "mode":
      return state.picked === null ? { ...state, mode: action.mode, hinted: false } : state;
    case "restart":
      return createSpotState(action.rounds, state.mode);
  }
}
