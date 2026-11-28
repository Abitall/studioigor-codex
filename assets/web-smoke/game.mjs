import { budget, goal, rocks, size, start, step } from "./rules.mjs";

let state = start();
const field = document.querySelector("#field");
const status = document.querySelector("#status");
const restart = document.querySelector("#restart");
const arrowOffsets = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -size, ArrowDown: size };

const tiles = Array.from({ length: size * size }, (_, index) => {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "tile";
  button.disabled = rocks.has(index);
  button.addEventListener("click", () => move(index));
  field.append(button);
  return button;
});

function render() {
  const result = state.result;
  status.textContent = result === "won" ? "Beacon reached!" :
    result === "lost" ? "Out of moves. Try again." : `${budget - state.moves} moves left`;
  tiles.forEach((button, index) => {
    const kind = index === state.position ? "player" : index === goal ? "beacon" :
      rocks.has(index) ? "rock" : "tile";
    button.dataset.kind = kind;
    button.textContent = { player: "●", beacon: "✦", rock: "▪", tile: "" }[kind];
    button.setAttribute("aria-label", `${kind} ${index + 1}`);
  });
  window.__metrics = { completed: result === "won", moves: state.moves };
}

function move(next) {
  state = step(state, next);
  render();
}

document.addEventListener("keydown", event => {
  if (!Object.hasOwn(arrowOffsets, event.key)) return;
  event.preventDefault();
  move(state.position + arrowOffsets[event.key]);
});
restart.addEventListener("click", () => {
  state = start();
  render();
});
render();
