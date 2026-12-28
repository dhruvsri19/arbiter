// The About page: how good the forecasts have been.
import { el, loadData } from "./dom.js";
import { compareBrier, formatGeneratedAt } from "./format.js";
import { startScene } from "./scene.js";

/** How good the forecasts are, on past matches they had not seen. */
function renderAccuracy(league) {
  const test = league.backtest;
  const recorded = league.track_record;
  const section = el("section", "accuracy", el("h3", null, league.name));
  if (test) {
    const share = (metrics) => `${(metrics.accuracy * 100).toFixed(1)}%`;
    section.append(el("p", null,
      `Replayed over ${test.matches} past ${league.name} matches, using only what was known before each one, the likeliest result came true in ${share(test.model)} of them. ` +
      (test.bookmaker
        ? `The bookmakers managed ${share(test.bookmaker)}, and their chances were ${compareBrier(test.bookmaker.brier, test.model.brier)} ours overall.`
        : `Always picking from how often each result happens gets ${share(test.baseline)}.`)));
  }
  if (recorded?.scored) {
    section.append(el("p", null,
      `Of ${recorded.scored} forecasts written down before kickoff and since played, ${Math.round(recorded.model.accuracy * 100)}% had the right result.`));
  }
  return section;
}

async function start() {
  const place = document.getElementById("accuracy");
  try {
    const { leagues, generated_at: generatedAt } = await loadData("home");
    const waiting = leagues.every((league) => !league.track_record?.scored);
    place.replaceChildren(...leagues.map(renderAccuracy),
      ...(waiting ? [el("p", null, "The first of the written-down forecasts will be counted here once their matches are played.")] : []),
      el("p", "quiet", formatGeneratedAt(generatedAt)));
  } catch (error) {
    console.error(error);
    place.replaceChildren(el("p", null, "The numbers could not be loaded. Try again later."));
  }
}

startScene();
start();
