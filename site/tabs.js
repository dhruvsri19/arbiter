// The parts of a match page: tabs on a phone, sections one after another on a
// wide screen. The parts are built once. Only what is hidden, and what a screen
// reader calls them, changes with the width.
import { el, glassy, markDrop } from "./dom.js";

const WIDE = matchMedia("(min-width: 900px)"); // the same width as in style.css

/** How many steps in the browser's history are tabs opened on this page. */
export const openedTabs = () => history.state?.opened ?? 0;

/** Opens a part from elsewhere on the page. On a wide screen all parts are open already. */
export const openTab = (id) => { if (!WIDE.matches) document.getElementById(`tab-${id}`).click(); };

/**
 * Puts the panels into the page in reading order. tabOrder lists their ids in
 * the order of the tabs. before: what stands above the tabs. The open tab is in the address, as in "#last-ten".
 */
export function arrange(page, panels, tabOrder, before = null) {
  const list = glassy(el("div", "tabs"), { frost: 0.5 });
  list.setAttribute("role", "tablist");
  list.setAttribute("aria-label", "Parts of this page");
  const panelOf = (id) => panels.find((panel) => panel.id === id);
  const tabs = tabOrder.map((id) => {
    const tab = el("button", "tab", panelOf(id).dataset.label);
    tab.type = "button";
    tab.id = `tab-${id}`;
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-controls", id);
    tab.addEventListener("click", () => open(id));
    return tab;
  });
  list.append(...tabs);

  const current = () => (tabOrder.includes(location.hash.slice(1)) ? location.hash.slice(1) : tabOrder[0]);

  function show() {
    const chosen = current();
    list.hidden = WIDE.matches;
    tabs.forEach((tab, i) => {
      const selected = tabOrder[i] === chosen;
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1; // Tab reaches the open tab, the arrow keys the others
    });
    markDrop(tabs, tabs[tabOrder.indexOf(chosen)]);
    for (const panel of panels) {
      panel.hidden = !WIDE.matches && panel.id !== chosen;
      if (WIDE.matches) {
        panel.removeAttribute("role");
        panel.removeAttribute("aria-labelledby");
      } else {
        panel.setAttribute("role", "tabpanel");
        panel.setAttribute("aria-labelledby", `tab-${panel.id}`);
      }
    }
  }

  function open(id) {
    if (id !== current()) {
      history.pushState({ ...history.state, opened: openedTabs() + 1 }, "", `#${id}`); // unlike setting location.hash, this does not scroll
      show();
    }
  }

  list.addEventListener("keydown", (event) => {
    const at = tabOrder.indexOf(current());
    const next = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: tabs.length - 1 }[event.key];
    if (next === undefined) {
      return;
    }
    event.preventDefault();
    const index = (next + tabs.length) % tabs.length;
    open(tabOrder[index]);
    tabs[index].focus();
  });

  addEventListener("popstate", show); // the back button, and a changed address
  WIDE.addEventListener("change", show);
  page.replaceChildren(...[before, list, ...panels].filter(Boolean));
  show();
  if (tabOrder.includes(location.hash.slice(1))) { // a link to one part starts there
    (WIDE.matches ? panelOf(current()) : list).scrollIntoView();
  }
}
