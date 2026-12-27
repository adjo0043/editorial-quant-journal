import { enableCopy } from "./copy";

const address = document.querySelector<HTMLElement>("[data-feed-address]");
const button = document.querySelector<HTMLButtonElement>("[data-feed-copy]");

// The button stays hidden where the browser cannot copy.
if (address && button && navigator.clipboard) {
  enableCopy(button, () => address.textContent ?? "");
  button.hidden = false;
}
