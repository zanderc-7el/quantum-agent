// Keep the compact bar stable as its own height changes during scrolling.
const page = document.documentElement;
function syncNavigationSize() {
  if (scrollY > 96) page.classList.add("nav-condensed");
  else if (scrollY < 12) page.classList.remove("nav-condensed");
}
window.addEventListener("scroll", syncNavigationSize, {passive:true});
window.addEventListener("pageshow", syncNavigationSize);
syncNavigationSize();

const configForm = document.querySelector("#config-form");

function revealSettings(element) {
  for (let group = element?.closest("details"); group; group = group.parentElement?.closest("details")) {
    group.open = true;
  }
}

// Reveal native validation errors, including a closed fidelity conversion.
configForm.addEventListener("invalid", event => revealSettings(event.target), true);

// Probability sums can be invalid even when each numeric field is in range.
// Open the relevant panel before the existing submit handler focuses the field.
configForm.addEventListener("submit", () => {
  for (const error of configForm.querySelectorAll(".pe-error")) revealSettings(error);
}, true);
