// Official crests, loaded from football-data.org, which supplies our fixtures.
// They belong to the clubs. The files are linked, not copied into this project.
export const CREST_BASE = "https://crests.football-data.org/";
export const TEAM_CRESTS = {
  AEK: "1899.png", Alaves: "263.png", Arsenal: "57.png", "Aston Villa": "58.png", "Ath Bilbao": "77.png",
  "Ath Madrid": "78.png", Barcelona: "81.png", "Bayern Munich": "5.png", Betis: "90.png",
  "Bodo/Glimt": "5721.png", Bournemouth: "bournemouth.png", Brentford: "402.png", Brighton: "397.png",
  Celta: "558.png", Chelsea: "61.png", "Club Brugge": "851.png", Como: "7397.png", Coventry: "1076.png",
  "Crystal Palace": "354.png", Dortmund: "4.png", Elche: "285.png", Espanol: "80.png", Everton: "62.png",
  "FK Shakhtar Donetsk": "1887.png", Fenerbahce: "613.png", Feyenoord: "675.png", Fulham: "63.png",
  Galatasaray: "610.png", Getafe: "82.png", Hull: "322.png", Inter: "108.png", Ipswich: "349.png",
  LASK: "2016.png", "La Coruna": "560.png", Leeds: "341.png", Lens: "546.png", Levante: "88.png",
  Lille: "521.png", Liverpool: "64.png", Malaga: "84.png", "Man City": "65.png", "Man United": "66.png",
  Napoli: "113.png", Newcastle: "67.png", "Nott'm Forest": "351.png", Osasuna: "79.png",
  "PSV Eindhoven": "674.png", "Paris SG": "524.png", Porto: "503.png", "RB Leipzig": "721.png",
  "Real Madrid": "86.png", Roma: "100.png", "SK Slavia Praha": "930.png", "Sabah FK": "10233.png",
  Santander: "5335.png", Sevilla: "559.png", Sociedad: "92.png", "Sp Lisbon": "498.png", Stuttgart: "10.png",
  Sunderland: "71.png", Tottenham: "73.png", Valencia: "95.png", Vallecano: "87.png", Viking: "5720.png",
  Villarreal: "94.png", "ŠK Slovan Bratislava": "7509.png",
};

// Club colours, [main, second], for the disc shown when a crest is missing or
// does not load. An unlisted team gets a plain grey disc.
export const TEAM_COLOURS = {
  Arsenal: ["#e0202b", "#ffffff"], "Aston Villa": ["#7a1f3d", "#9bd0f0"], Bournemouth: ["#c8141e", "#111111"],
  Brentford: ["#d8202c", "#ffffff"], Brighton: ["#0a5bc4", "#ffffff"], Burnley: ["#6c1d45", "#99d6ea"],
  Chelsea: ["#1a3fa8", "#ffffff"], Coventry: ["#62b8ea", "#10284f"], "Crystal Palace": ["#1b458f", "#c4122e"],
  Everton: ["#123f9c", "#ffffff"], Fulham: ["#ffffff", "#111111"], Hull: ["#f39a1d", "#111111"],
  Ipswich: ["#1c4fb3", "#ffffff"], Leeds: ["#ffffff", "#1d428a"], Leicester: ["#1552b0", "#ffffff"],
  Liverpool: ["#c0101f", "#f7d23e"], "Man City": ["#7fbdea", "#10284f"], "Man United": ["#d3141f", "#111111"],
  Newcastle: ["#111111", "#ffffff"], "Nott'm Forest": ["#d6131f", "#ffffff"], Sunderland: ["#e0202b", "#ffffff"],
  Tottenham: ["#ffffff", "#14204a"], "West Ham": ["#7a263a", "#7cc0e8"], Wolves: ["#f9b413", "#111111"],
  Alaves: ["#1b4fa8", "#ffffff"], "Ath Bilbao": ["#d8141f", "#ffffff"], "Ath Madrid": ["#cb2230", "#22408c"],
  Barcelona: ["#154e9c", "#a5133f"], Betis: ["#0b9a50", "#ffffff"], Celta: ["#8bbfe8", "#ffffff"],
  Elche: ["#ffffff", "#0d7a3c"], Espanol: ["#1f78c4", "#ffffff"], Getafe: ["#1450a5", "#ffffff"],
  Girona: ["#cd2534", "#ffffff"], "La Coruna": ["#1f6fc4", "#ffffff"], Levante: ["#b4123c", "#154e9c"],
  Malaga: ["#3f9fdc", "#ffffff"], Mallorca: ["#d8141f", "#111111"], Osasuna: ["#c4141f", "#132257"],
  Oviedo: ["#1a4aa0", "#ffffff"], "Real Madrid": ["#ffffff", "#d9b54a"], Santander: ["#ffffff", "#0f8a4a"],
  Sevilla: ["#ffffff", "#d6131f"], Sociedad: ["#1450a5", "#ffffff"], Valencia: ["#ffffff", "#f08a1d"],
  Vallecano: ["#ffffff", "#e0202b"], Villarreal: ["#fadc2e", "#1450a5"],
  AEK: ["#f7cf1d", "#111111"], "Bayern Munich": ["#dc0a2d", "#ffffff"], "Bodo/Glimt": ["#fadc2e", "#111111"],
  "Club Brugge": ["#1a5fb4", "#111111"], Como: ["#1a4fa0", "#ffffff"], Dortmund: ["#fde100", "#111111"],
  "FK Shakhtar Donetsk": ["#f27a1a", "#111111"], Fenerbahce: ["#14285a", "#f9d71c"], Feyenoord: ["#e0202b", "#ffffff"],
  Galatasaray: ["#a5192d", "#fbb51b"], Inter: ["#1350a8", "#111111"], LASK: ["#111111", "#ffffff"],
  Lens: ["#e0202b", "#f7d21d"], Lille: ["#d8202c", "#1d2a55"], Napoli: ["#189ada", "#ffffff"],
  "PSV Eindhoven": ["#e0202b", "#ffffff"], "Paris SG": ["#14285f", "#d8202c"], Porto: ["#1450a5", "#ffffff"],
  "RB Leipzig": ["#ffffff", "#d6133f"], Roma: ["#8e1f2f", "#f0bc42"], "SK Slavia Praha": ["#d6131f", "#ffffff"],
  "Sabah FK": ["#17529b", "#ffffff"], "Sp Lisbon": ["#0b8050", "#ffffff"], Stuttgart: ["#ffffff", "#d6131f"],
  Viking: ["#14285a", "#ffffff"], "ŠK Slovan Bratislava": ["#4fa8e0", "#ffffff"],
};
