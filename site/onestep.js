// One scroll, one match: tells where one scroll of a wheel or trackpad ends and the next begins.
// A trackpad goes on sending movement for a second or more after a hard flick. All of that is still the same scroll.
const PAUSE = 180; // ms without movement end a scroll
const REST = 600; // ms after a step in which a new scroll does nothing, so that every match is seen
const HOLD = 1500; // ms after which an even turning of a wheel, which no flick can be, goes on to the next match

export class OneStep {
  last = -1e9; stepped = -1e9; way = 0; sum = 0; peak = 0; now = 0; /* the speed */ used = false; free = false; // free: this scroll moves the page itself

  /** One movement, in pixels, at a time in ms. Returns 1 or -1 when it asks for the next or previous match, otherwise 0. */
  wheel(delta, time) {
    const size = Math.abs(delta), way = Math.sign(delta), since = time - this.last, paused = since > PAUSE;
    const speed = paused ? 0 : (size * 16) / Math.max(since, 8); // a browser that is busy joins several movements into one
    const again = this.now < this.peak * 0.35 && speed > this.now * 2.2 && size > 12; // it was running out, and got a new push
    const held = this.used && !this.free && time - this.stepped > HOLD && this.now > this.peak * 0.7;
    if (paused || way !== this.way && size > 4 || again || held) {
      this.used = time - this.stepped < REST; this.free = false;
      this.way = way; this.sum = 0; this.peak = this.now = speed;
    } else { this.peak = Math.max(this.peak, speed); this.now = Math.max(speed, this.now * 0.7 + speed * 0.3); }
    this.last = time;
    if (this.used) return 0;
    this.sum += delta;
    return Math.abs(this.sum) < 4 ? 0 : Math.sign(this.sum); // the caller says with took() that it made the step
  }

  /** The step is made: the rest of this scroll does nothing. */
  took(time) { this.used = true; this.stepped = time; }
}
