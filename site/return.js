// Coming back from a match to the list. Two things make that quick: the list is
// drawn from the data we already have, and it opens at the place where it was left.
import { goTo as jumpTo } from "./scene.js";

const app = document.getElementById("app");

const KEPT = "arbiter.home";
const VERSION = import.meta.url; // in the published copy a file's address changes with every new version of the site

/** The data from earlier in this visit, so that the page can be drawn at once. */
export function keptData() {
  try {
    const kept = JSON.parse(sessionStorage.getItem(KEPT));
    return kept?.version === VERSION ? kept.data : null;
  } catch {
    return null;
  }
}

export function keepData(data) {
  try {
    sessionStorage.setItem(KEPT, JSON.stringify({ version: VERSION, data }));
  } catch {
    // Without storage the page waits for the network, as on the first visit.
  }
}

const folds = () => [...app.querySelectorAll("details")];

const matchLinks = () => [...app.querySelectorAll("a.card")].filter((link) => !link.closest("details:not([open])"));
const topOf = (node) => node.getBoundingClientRect().top;

/** Where the reader is: how far down, which folds are open, and the first match in view. */
export function placeNow() {
  const card = matchLinks().find((link) => topOf(link) >= 0);
  return { y: scrollY, open: folds().map((fold) => fold.open), match: card?.href, top: card && topOf(card) };
}

export function goTo(place) {
  folds().forEach((fold, i) => { fold.open = place.open[i] === true; });
  jumpTo(place.y, true);
  // Newer data can have fewer matches above. Then the match itself is the better mark.
  const card = place.y > 0 && matchLinks().find((link) => link.href === place.match);
  if (card) {
    jumpTo(scrollY + topOf(card) - place.top, true);
  }
}

/** On the way into a match, note the place on this page in its step of the history. */
export function rememberPlace(event) {
  if (event.target.closest("a[href]")) {
    history.replaceState(placeNow(), "");
  }
}

export function returnToPlace() {
  if (history.state?.open) {
    goTo(history.state);
    history.replaceState(null, ""); // used up: a reload later on is not a return
  }
}
