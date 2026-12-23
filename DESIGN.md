# Design

The match is the picture. Every match is a flag of three stripes, home win, draw
and away win, in the clubs' own colours. The height of a stripe is the chance of
that result, so nothing in the picture is decoration. Only the smallest chances,
under about 13%, are drawn a little taller so that they can be read.

- **Colour** belongs to the clubs. The page itself is black on white, or white on
  near-black. `kitColours` in `site/format.js` changes the away colour when two
  clubs look alike, and `inkOn` picks black or white text by contrast.
- **Type** is Archivo only (open licence, self-hosted). Heavy and narrow for
  names and scores, normal width for reading.
- **The board** is the centre of a match page: both elevens on one pitch, moving
  when a moment is chosen. The places are our suggestion and the page says so.
- **Charts** answer one question each: what decided the last ten, and which
  scores are likely. Colour is never the only signal.
- **Motion** only where something changes: the board's players and the flag
  settling to its forecast. Off when the visitor asks for reduced motion.
- Crests are the clubs' official ones, linked from football-data.org.
- All times are IST.
