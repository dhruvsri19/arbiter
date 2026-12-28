# Design

A match at night. The page is near-black (`#0b0c0f`), and the only colours on it
are the two clubs', meeting behind their crests. There is no light version.

## The starting page

`site/index.html` has a look of its own: liquid glass over two clubs' flags. It uses
`start.css` and shares no styles with the other pages.

- **The flags** fill the screen, the home colour above and the away one below, each with its
  club's name in type as wide as the screen allows (Mona Sans, self-hosted; long names stand
  condensed, short ones expanded). Each club flies its own first colour, also where a match page
  would change the away one, because the name is written on it (`flagsOf` in `site/opening.js`).
- **The glass** is one slab in three pieces, as wide as the chances of a home win, a draw and an
  away win. The seam between the flags climbs behind the draw's piece. On a phone the pieces lie on
  top of each other in equal steps, and the numbers alone say the chances. A shader
  (`site/glass.js`, WebGL 2) bends what is behind every element marked `data-glass`. Without
  WebGL the browser's own blur and plain letters stand in.
- **What it shows**: the favourites' next match, then the closest of the next ten matches of each
  competition, by scrolling or with the glass buttons that carry the crests of the match they show.
  Below: the next ten matches, the top four of each table, and the clubs to choose from. All
  matches by league are on `matches.html`, the starting page of before.
- **Crests** stand without the white disc here, with a thin white edge so that dark ones are seen.
- **Buttons**: one solid white button on each screen says where it leads. All others are glass.
- **Motion**: the glass runs together, takes the next match's shares and parts again, and it grows
  over the page on the way into a match (GSAP, Motion and Lenis, in `site/lib/`). With reduced
  motion everything simply changes. The picture is drawn with fewer dots where a device is slow.

## The other pages

- **The field** is the background of a match: home colour from the left, away
  colour from the right, and a dark band where the chance of a draw sits. The
  likelier side holds more of the picture, so it is also the forecast. The chances
  are always written on it too. See `fieldGradient` in `site/format.js`.
- **Club colours** are in `site/teams.js`: shirts for the players on the board
  (`TEAM_COLOURS`) and darker ones for the field (`TEAM_FIELDS`), on which white
  text always has a contrast of 4.5:1 (tested). A club in white, yellow or black
  gets its dark second colour, a deeper shade or charcoal. When two clubs look
  alike the away side changes, on the board, the field, the bars and the score map
  together, so that a colour means the same club on the whole page
  (`matchColours`, tested for every pair). On the score map a draw is an outline
  without filling, so it is never taken for a club in black or white.
- **Type**: the device's own font on Apple, Inter elsewhere (self-hosted). Large
  numbers are Sofia Sans Extra Condensed 800, cut down to digits and `% – : .`.
  Both have an open licence, kept in `site/fonts/`.
- **Few boxes.** Space and size separate things. No borders around content, tags
  or decorative icons. Filled rounded shapes are for things to press, for the
  score tiles and for a player's status.
- **A question first.** Cards and pages open with a question and the fact behind
  it. The predicted score has its own section inside the match page, and appears
  nowhere before it.
- **No small print** at the end of a page. The one required credit, accuracy and the update time are
  on `about.html`, behind one quiet link.
- **Favourite teams**: chosen among the crests on the starting page, or on `matches.html`,
  where a new visitor is asked once, in a dialog over the page
  (`site/picker.js`). On `matches.html` each league then opens with their next match, and their other
  matches follow before the rest. The names are kept in the browser only
  (`site/favourites.js`). "Your teams" in the header changes them.
- **League tables** have a page of their own (`site/table.js`), one quiet button away from
  the matches. The favourite teams' rows are lighter and have a star. The lines that decide something
  (Champions League places, relegation, the knockouts) are thin, white and explained
  in words below the table, never coloured. A phone shows matches, goal difference and points.
- **A team's page** (`site/team.js`) lists its whole season: what is coming up, then what
  was played, latest first. The table leads there, and so do the crests and names in the
  opening of a match. Only rows that lead somewhere are links. A match that is over
  (`site/past.js`) keeps the field with the score where the chances were, and gives
  neither colour more room, because it is no forecast.
- **Crests** are the clubs' official ones on a white disc, linked from
  football-data.org, or from Highlightly for cup opponents outside our leagues. Without one the disc shows the club's first letter.
- **The board**: both elevens on one striped pitch, upright on a phone. A phone
  names the side in focus and shows the other as small dots. Names never overlap
  (`placeLabels`). The places are our suggestion, and the page says so.
- **Phone and desktop** use the same elements. Under 900 px the parts of a match
  are tabs, with the open one in the address; above that they follow one another
  (`site/tabs.js`).
- **Quiet text**: numbers that support a sentence are in small grey print or one
  tap away. Weak evidence and old injury lists say so where they are shown.
- **Motion** only where something changes: players glide between moments, a card
  lifts a little. Off when the visitor asks for reduced motion.
- All times are IST.
