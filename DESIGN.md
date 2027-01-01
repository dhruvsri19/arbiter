# Design

Liquid glass over two clubs' flags, on every page. The only colours are the clubs'; the glass
takes them on, and everything else is white, black or clear. There is no light version.

## What every page shares

`base.css` and `scene.js` hold it: the picture, the bar, the buttons, the slab, the type.

- **The picture** is one canvas behind the page: the home club's flag above, the away one below, moving
  slowly. A match, a finished match and a team open with a full screen of it, names and slab included
  (`renderStage`, `openScene`). The table flies the flags of the top two, the list of matches those of
  the match that opens it. Where no club is meant (About, a wrong address, loading) the cloth is grey.
- **The bar** is the same everywhere: Arbiter, Matches, Tables, Your team.
- **Type** is Mona Sans alone (self-hosted, open licence), in every size and for every number.
- **Sheets**: what is read stands on large sheets of frosted glass (`.part`), one for each subject.
  On a sheet nothing is boxed again; lighter glass is for what can be pressed, the pitch and the tiles.
- **"Dive into the match"** is the way into every match: the solid white button in the widest, heaviest
  letters, with a drop in the two clubs' colours at its end. Under the pointer or finger the drop
  floods the button (`.dive`).
- **The chosen one** in a row of buttons is a lighter drop of glass (`markDrop`).

## The starting page

`site/index.html` with `start.css` and `start.js`.

- **The flags** fill the screen, the home colour above and the away one below, each with its
  club's name in type as wide as the screen allows (Mona Sans, self-hosted; long names stand
  condensed, short ones expanded). Each club flies its own first colour unless the two would look
  the same, on every page (`flagsOf` in `site/opening.js`).
- **The glass** is one slab in three pieces, as wide as the chances of a home win, a draw and an
  away win. The seam between the flags climbs behind the draw's piece. On a phone the pieces lie on
  top of each other in equal steps, and the numbers alone say the chances. A shader
  (`site/glass.js`, WebGL 2) bends what is behind every element marked `data-glass`. Without
  WebGL the browser's own blur and plain letters stand in.
- **What it shows**: the favourites' next match, then the closest of the next ten matches of each
  competition, by scrolling (one scroll or swipe, however hard, is one match on: `site/onestep.js`) or with the glass buttons that carry the crests of the match they show.
  A league's glass button leads down to all its coming matches. Below: one league's matches, chosen
  from the menu in the heading (ten at first), the top four of each table, where every team opens its
  own page, and the clubs to choose from. The matches with their chances are on `matches.html`.
- **Crests** stand without the white disc here, with a thin white edge so that dark ones are seen.
- **Buttons**: one solid white button on each screen says where it leads. All others are glass.
- **Motion**: the glass runs together, takes the next match's shares and parts again, and it grows
  over the page on the way into a match (GSAP, Motion and Lenis, in `site/lib/`). With reduced
  motion everything simply changes. The picture is drawn with fewer dots where a device is slow.

## The other pages

- **A match** opens like the starting page: flags, names, the chances on the slab, the question and the
  fact behind it, then "Dive into the match" and Share. Each club's piece of glass leads to its season.
  A finished match has the goals on the slab instead, and neither side gets more room, because it is
  no forecast (`site/past.js`).
- **Club colours** are in `site/teams.js`: shirts for the players on the board
  (`TEAM_COLOURS`) and darker ones for the flags (`TEAM_FIELDS`), on which white
  text always has a contrast of 4.5:1 (tested). On the board and in the charts nothing says whose a dot
  is but its colour, so there the away side plays in its second colours when two clubs look alike,
  as in life (`matchColours`, tested for every pair). The names above the charts carry the same colours.
  On the score map a draw is an outline without filling, so it is never taken for a club in black or white.
- **A question first.** Cards and pages open with a question and the fact behind
  it. The predicted score has its own section inside the match page, and appears
  nowhere before it.
- **No small print** at the end of a page. The one required credit, accuracy and the update time are
  on `about.html`, behind one quiet link.
- **Favourite teams**: chosen among the crests on the starting page, or on `matches.html`,
  where a new visitor is asked once, in a dialog over the page
  (`site/picker.js`). On `matches.html` each league then opens with their next match, and their other
  matches follow before the rest. The names are kept in the browser only
  (`site/favourites.js`). "Your teams" beside the competitions changes them.
- **All matches** (`matches.html`, `site/home.js`): one competition at a time. The favourites' next match or the
  closest call opens it, then a sheet for each day. A row has both crests, the question, the
  three chances as a small slab, and the time.
- **League tables** (`site/table.js`): the favourite teams' rows are lighter and have a star. The lines that
  decide something (Champions League places, relegation, the knockouts) are thin, white and explained
  in words below the table, never coloured. A phone shows matches, goal difference and points.
- **A team's page** (`site/team.js`) flies the club's own two colours. The slab says where it stands in each
  table and leads there. Below: what is coming up, then what was played, latest first. Only rows
  that lead somewhere are links.
- **Crests** are linked from football-data.org, or from Highlightly for cup opponents outside our
  leagues. Without one a white disc shows the club's first letter.
- **The board**: both elevens on one pitch of glass, upright on a phone. A phone
  names the side in focus and shows the other as small dots. Names never overlap
  (`placeLabels`). The places are our suggestion, and the page says so.
- **Phone and desktop** use the same elements. Under 900 px the parts of a match
  are tabs, with the open one in the address; above that they follow one another
  (`site/tabs.js`).
- **Quiet text**: numbers that support a sentence are in smaller print or one
  tap away. Weak evidence and old injury lists say so where they are shown.
- **Motion**: the names rise and the glass drops in once, when a match or a team opens. After that only
  what changes moves: players glide between moments, buttons give way. Off when the visitor asks for reduced motion.
- All times are IST.
