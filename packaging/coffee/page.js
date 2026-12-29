"use strict";
// Copies the address. The page does nothing else: it connects to no wallet and no other site.
const button = document.getElementById("copy"), label = button.textContent, address = document.getElementById("address");
button.addEventListener("click", async () => {
  let done = true;
  try {
    await navigator.clipboard.writeText(address.textContent);
  } catch {
    getSelection().selectAllChildren(address);
    done = document.execCommand("copy");
  }
  button.textContent = done ? "Copied" : "Select it to copy";
  setTimeout(() => { button.textContent = label; }, 1800);
});
