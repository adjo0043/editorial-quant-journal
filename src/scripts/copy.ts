/** Makes a button copy some text and say so for a moment. */
export function enableCopy(button: HTMLButtonElement, getText: () => string) {
  let resetTimer = 0;
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(getText());
      button.textContent = "Copied";
    } catch {
      button.textContent = "Copy failed";
    }
    window.clearTimeout(resetTimer);
    resetTimer = window.setTimeout(() => (button.textContent = "Copy"), 1800);
  });
}
