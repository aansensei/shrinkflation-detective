import test from "node:test";
import assert from "node:assert/strict";
import { VERIFIED_SHRINK_CASES, shrinkFinding } from "../apps/web/src/lib/verifiedShrinkCases.ts";
import { buildSpotRounds, createSpotState, spotCard, spotReducer } from "../apps/web/src/lib/spotTheShrink.ts";
import { SPOT_COPY } from "../apps/web/src/components/play/spotCopy.ts";

test("game uses every canonical sourced case, starts with clear losses and preserves both reported prices", () => {
  let n = 0;
  const rounds = buildSpotRounds(() => (n++ % 2 ? 0.9 : 0.1));
  assert.equal(rounds.length, VERIFIED_SHRINK_CASES.length);
  assert.deepEqual(new Set(rounds.map(r => r.entry.id)), new Set(VERIFIED_SHRINK_CASES.map(c => c.id)));
  let priorLoss = Infinity;
  for (const round of rounds) {
    const original = spotCard(round, round.shrunkSide === "left" ? "right" : "left");
    const reduced = spotCard(round, round.shrunkSide);
    assert.equal(original.quantity, round.entry.oldQuantity);
    assert.equal(reduced.quantity, round.entry.newQuantity);
    assert.equal(original.price, round.entry.prices.old);
    assert.equal(reduced.price, round.entry.prices.next);
    assert.equal(original.contentsShare, 1);
    assert.ok(reduced.contentsShare < original.contentsShare);
    const loss = -shrinkFinding(round.entry).quantityChangePct;
    assert.ok(loss <= priorLoss + 1e-9);
    priorLoss = loss;
    assert.match(round.entry.source.url, /^https:\/\//);
  }
  assert.deepEqual(new Set(rounds.map(r => r.shrunkSide)), new Set(["left", "right"]));
  assert.equal(rounds[0].entry.id, "sunpat-2024");
  assert.ok(rounds[0].entry.prices.next < rounds[0].entry.prices.old);
  assert.ok(shrinkFinding(rounds[0].entry).unitPriceChangePct > 0);
});

test("guided default, free hint, one score per round, progression and replay are consistent", () => {
  const rounds = buildSpotRounds(() => 0.1);
  let state = createSpotState(rounds);
  assert.equal(state.mode, "guided");
  assert.equal(spotReducer(state, { type: "next" }), state);
  state = spotReducer(state, { type: "mode", mode: "challenge" });
  state = spotReducer(state, { type: "hint" });
  assert.equal(state.hinted, true);
  assert.equal(state.score, 0);
  for (let i = 0; i < rounds.length; i++) {
    state = spotReducer(state, { type: "choose", side: "left" });
    assert.equal(state.score, i + 1);
    assert.equal(spotReducer(state, { type: "choose", side: "left" }), state);
    assert.equal(spotReducer(state, { type: "mode", mode: "guided" }), state);
    const next = spotReducer(state, { type: "next" });
    if (i < rounds.length - 1) {
      assert.equal(next.hinted, false);
      assert.equal(next.picked, null);
      assert.equal(next.index, i + 1);
    } else assert.equal(next, state);
    state = next;
  }
  state = spotReducer(state, { type: "restart", rounds: buildSpotRounds(() => 0.9) });
  assert.equal(state.score, 0);
  assert.equal(state.index, 0);
  assert.equal(state.picked, null);
  assert.equal(state.mode, "challenge");
  assert.equal(state.hinted, false);
  state = spotReducer(state, { type: "choose", side: "left" });
  assert.equal(state.score, 0);
});

test("game copy has complete EN/VI parity and explicitly separates real history from fictional receipt", () => {
  assert.deepEqual(Object.keys(SPOT_COPY.en).sort(), Object.keys(SPOT_COPY.vi).sort());
  assert.match(SPOT_COPY.en.badge, /Real/);
  assert.match(SPOT_COPY.en.historical, /Historical/);
  assert.match(SPOT_COPY.en.receipt, /fictional/);
  for (const copy of Object.values(SPOT_COPY)) for (const value of Object.values(copy)) {
    assert.ok(value.trim());
    assert.doesNotMatch(value, /[\u2014\u2013\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}]/u);
  }
});
