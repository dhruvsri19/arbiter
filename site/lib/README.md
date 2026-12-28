# Libraries of the starting page

Copies of the published files, so that the site asks no other server for anything.

| File | What it is | Licence |
|---|---|---|
| `gsap.min.js`, `ScrollTrigger.min.js` | GSAP 3.15.1, from the npm package `gsap` | GSAP's standard "no charge" licence, https://gsap.com/standard-license |
| `lenis.min.js` | Lenis 1.3.32, from the npm package `lenis` | MIT, `LICENSE-lenis.txt` |
| `motion.min.js` | Motion 15.0.3 (once Framer Motion), only its `animate` | MIT, `LICENSE-motion.txt` |

`motion.min.js` is made with esbuild from one line, `export { animate } from "motion";`:
`npx esbuild motion.js --bundle --minify --format=iife --global-name=Motion --outfile=motion.min.js`
