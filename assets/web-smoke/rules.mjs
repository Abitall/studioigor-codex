export const size = 5;
export const goal = 24;
export const rocks = new Set([6, 7, 11, 16, 17, 18]);
export const budget = 8;

export function start() {
  return { position: 0, moves: 0, result: "playing" };
}

export function step(state, next) {
  if (state.result !== "playing" || !Number.isInteger(next) || next < 0 ||
      next >= size * size || rocks.has(next)) return state;
  const columnGap = Math.abs(state.position % size - next % size);
  const rowGap = Math.abs(Math.floor(state.position / size) - Math.floor(next / size));
  if (columnGap + rowGap !== 1) return state;
  const moves = state.moves + 1;
  const result = next === goal ? "won" : moves >= budget ? "lost" : "playing";
  return { position: next, moves, result };
}
