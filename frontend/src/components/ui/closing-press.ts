/**
 * A window (Dialog, Sheet) is still there for about 0.3 s while it goes away. A press on the button that opens it then
 * opens it and, being a press „outside“, closes it again at once (@radix-ui/react-dismissable-layer 1.3).
 * Such a press does not close: give this to `onPointerDownOutside`.
 */
let whileClosing = false;

document.addEventListener("pointerdown", () => {
  whileClosing = document.querySelector('[role="dialog"][data-state="closed"]') !== null;
}, true);

export function keepAfterClosingPress(event: { preventDefault: () => void }) {
  if (whileClosing) event.preventDefault();
}
