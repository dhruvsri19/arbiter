// "Choose your favourite teams": a dialog with a drop-down that can be searched.
import { crest, el, spoken } from "./dom.js";
import { matchesSearch } from "./favourites.js";

function button(className, ...content) {
  const node = el("button", className, ...content);
  node.type = "button";
  return node;
}

/**
 * Ask for the favourite teams. groups comes from teamsByLeague, chosen holds the
 * present names, or null for a new visitor. Resolves to the new names, or to null
 * if someone who had already chosen closed the dialog: then nothing changes.
 */
export function askForTeams(groups, chosen) {
  const names = new Set(chosen ?? []);
  const boxes = new Map(); // team name -> its checkbox

  const title = el("h2", null, "Choose your favourite teams");
  title.id = "picker-title";
  title.tabIndex = -1;
  const close = button("picker-close", spoken("Close"));
  const picked = el("ul", "picked");
  const done = button("main");

  const search = el("input", "picker-search");
  Object.assign(search, { id: "picker-search", type: "text", autocomplete: "off", spellcheck: false, placeholder: "Search teams" });
  search.setAttribute("aria-controls", "picker-list");
  const label = el("label", "visually-hidden", "Search teams");
  label.htmlFor = search.id;
  const arrow = button("picker-arrow", spoken("Show all teams"));
  arrow.setAttribute("aria-controls", "picker-list");
  const found = el("p", "visually-hidden");
  found.setAttribute("role", "status");
  const nothing = el("p", "picker-nothing", "No team by that name here. We cover the clubs with a coming Premier League, La Liga or Champions League match.");

  const lists = groups.map((group) => {
    const rows = group.teams.map((name) => {
      const box = el("input");
      box.type = "checkbox";
      box.addEventListener("change", () => choose(name, box.checked));
      boxes.set(name, box);
      return el("li", null, el("label", "option", crest(name), el("span", "option-name", name), box));
    });
    const list = el("ul", null, ...rows);
    list.setAttribute("aria-label", group.title);
    return { node: el("div", "option-group", el("h3", null, group.title), list), rows, teams: group.teams };
  });
  const options = el("div", "options", ...lists.map(({ node }) => node), nothing);
  options.id = "picker-list";

  const dialog = el("dialog", "picker",
    el("div", "picker-head", title, close),
    el("p", "picker-note", "Each league will then open with their matches. We remember your choice on this device."),
    picked,
    el("div", "picker-field", label, search, arrow),
    options, found, done);
  dialog.setAttribute("aria-labelledby", title.id);
  dialog.dataset.lenisPrevent = ""; // the page behind must not take the wheel (see lib/lenis)

  function open(on) {
    options.hidden = !on;
    dialog.classList.toggle("picker--open", on);
    search.setAttribute("aria-expanded", String(on));
    arrow.setAttribute("aria-expanded", String(on));
  }

  function choose(name, on) {
    if (on) {
      names.add(name);
    } else {
      names.delete(name);
    }
    showPicked();
  }

  function showPicked() {
    boxes.forEach((box, name) => { box.checked = names.has(name); });
    picked.replaceChildren(...[...names].map((name) => {
      const remove = button("picked-team", crest(name), spoken("Remove "), name);
      remove.addEventListener("click", () => {
        choose(name, false);
        (picked.querySelector("button") ?? search).focus(); // the button that had the focus is gone
      });
      return el("li", null, remove);
    }));
    picked.hidden = !names.size;
    done.textContent = names.size ? "Show my teams" : "Continue without teams";
  }

  function filter() {
    let count = 0;
    lists.forEach(({ node, rows, teams }) => {
      const fits = teams.map((name) => matchesSearch(name, search.value));
      rows.forEach((row, i) => { row.hidden = !fits[i]; });
      node.hidden = !fits.includes(true);
      count += fits.filter(Boolean).length;
    });
    nothing.hidden = count > 0;
    options.scrollTop = 0;
    found.textContent = search.value ? `${count} ${count === 1 ? "team" : "teams"} found` : "";
  }

  search.addEventListener("focus", () => open(true));
  search.addEventListener("click", () => open(true));
  search.addEventListener("input", () => {
    open(true);
    filter();
  });
  search.addEventListener("keydown", (event) => {
    const first = options.querySelector(".option-group:not([hidden]) li:not([hidden]) input");
    if (event.key === "Enter" && search.value.trim() && first) { // choose the first team found
      event.preventDefault();
      first.click();
      search.value = "";
      filter();
    }
    if (event.key === "ArrowDown" && first) {
      event.preventDefault();
      open(true);
      first.focus();
    }
  });
  arrow.addEventListener("click", () => open(options.hidden));

  open(false);
  filter();
  showPicked();
  document.body.append(dialog);
  dialog.showModal();
  title.focus(); // not the field: on a phone that would open the keyboard at once

  return new Promise((resolve) => {
    const finish = (answer) => {
      dialog.remove();
      resolve(answer);
    };
    const leave = () => finish(chosen ? null : [...names]);
    done.addEventListener("click", () => finish([...names]));
    close.addEventListener("click", leave);
    dialog.addEventListener("cancel", (event) => { // the Escape key, or going back on some phones
      event.preventDefault();
      leave();
    });
  });
}
