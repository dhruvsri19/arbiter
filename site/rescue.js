// A dropped connection can lose one of the page's files, and then nothing would
// ever be drawn. This small script, which needs no other file, tries once more
// and after that says what is wrong.
const TRIED = "arbiter.retry";

function helpOut() {
  const recently = () => Date.now() - Number(sessionStorage.getItem(TRIED)) < 30000;
  try {
    if (!recently()) {
      sessionStorage.setItem(TRIED, String(Date.now()));
      location.reload();
      return;
    }
  } catch {
    // Without storage we cannot tell a second try from the first, so leave it to the visitor.
  }
  const text = document.createElement("p");
  text.textContent = "Part of the page did not arrive. Check your connection and try again.";
  const again = document.createElement("button");
  again.type = "button";
  again.className = "button";
  again.textContent = "Try again";
  again.addEventListener("click", () => location.reload());
  const box = document.createElement("div");
  box.className = "status";
  box.setAttribute("role", "alert");
  box.append(text, again);
  document.getElementById("app").replaceChildren(box);
}

// The error of a file does not travel up the page, so it is caught on the way down.
addEventListener("error", ({ target }) => {
  if (target instanceof HTMLScriptElement) {
    helpOut();
  }
}, true);
