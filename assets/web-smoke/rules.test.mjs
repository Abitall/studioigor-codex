import assert from "node:assert/strict";
import test from "node:test";
import { start, step } from "./rules.mjs";

test("invalid jumps, walls and row wrapping preserve state", () => {
  const initial = start();
  assert.equal(step(initial, 6), initial);
  assert.equal(step(initial, 2), initial);
  assert.equal(step(initial, -1), initial);
  const rowEnd = [1, 2, 3, 4].reduce(step, initial);
  assert.equal(step(rowEnd, 5), rowEnd);
});

test("a legal eight-move route reaches the beacon and ends the turn", () => {
  const won = [1, 2, 3, 4, 9, 14, 19, 24].reduce(step, start());
  assert.deepEqual(won, {position: 24, moves: 8, result: "won"});
  assert.equal(step(won, 23), won);
});

test("spending all moves away from the beacon loses", () => {
  const lost = [1, 0, 1, 0, 1, 0, 1, 0].reduce(step, start());
  assert.equal(lost.result, "lost");
  assert.deepEqual(start(), {position: 0, moves: 0, result: "playing"});
});
