/**
 * Arcade sound effects, synthesised with the Web Audio API (no audio files to ship).
 *
 * Everything is a no-op until `sfx.setEnabled(true)` is called from a user gesture, which also
 * satisfies browsers' autoplay rules. Sounds for a single play (snap, throw, catch or incompletion, crowd)
 * are scheduled on the audio clock in one call, so they stay in sync with the CSS animation
 * timeline in camera.css regardless of React render timing. They are deliberately subtle: the
 * sound of a game, not a cartoon.
 */

let ctx: AudioContext | null = null;
let master: GainNode | null = null;
let noise: AudioBuffer | null = null;
let enabled = false;
/** Bus for the current play's sounds, so leaving a play can fade them out quickly. */
let playBus: GainNode | null = null;

const FLOOR = 0.0001; // exponential ramps cannot reach 0

function audio(): AudioContext | null {
  if (!enabled) return null;
  try {
    if (!ctx) {
      const Ctor = window.AudioContext ?? (window as unknown as {webkitAudioContext: typeof AudioContext}).webkitAudioContext;
      ctx = new Ctor();
      const limiter = ctx.createDynamicsCompressor();
      limiter.threshold.value = -14;
      limiter.ratio.value = 6;
      master = ctx.createGain();
      master.gain.value = 0.55;
      master.connect(limiter);
      limiter.connect(ctx.destination);
      noise = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate);
      const data = noise.getChannelData(0);
      for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
    }
    if (ctx.state === 'suspended') void ctx.resume();
    return ctx;
  } catch {
    return null; // audio is optional on unsupported devices
  }
}

/** Gain envelope: silence -> peak over `attack` -> silence at `dur` (optionally sustaining at the peak first). */
function envelope(g: GainNode, t: number, attack: number, peak: number, dur: number, sustain = false) {
  g.gain.setValueAtTime(FLOOR, t);
  g.gain.exponentialRampToValueAtTime(peak, t + Math.max(attack, 0.002));
  if (sustain) g.gain.setValueAtTime(peak, t + Math.max(attack, dur * 0.55));
  g.gain.exponentialRampToValueAtTime(FLOOR, t + dur);
}

function tone(c: AudioContext, dest: AudioNode, o: {
  type?: OscillatorType; freq: number; to?: number; at: number; dur: number; gain: number; attack?: number;
}) {
  const osc = c.createOscillator();
  const g = c.createGain();
  osc.type = o.type ?? 'sine';
  osc.frequency.setValueAtTime(o.freq, o.at);
  if (o.to) osc.frequency.exponentialRampToValueAtTime(o.to, o.at + o.dur);
  envelope(g, o.at, o.attack ?? 0.004, o.gain, o.dur);
  osc.connect(g);
  g.connect(dest);
  osc.start(o.at);
  osc.stop(o.at + o.dur + 0.05);
}

function hiss(c: AudioContext, dest: AudioNode, o: {
  filter: BiquadFilterType; freq: number; to?: number; q?: number; at: number; dur: number; gain: number;
  attack?: number; tremolo?: number; sustain?: boolean;
}) {
  const src = c.createBufferSource();
  src.buffer = noise;
  src.loop = true;
  const f = c.createBiquadFilter();
  f.type = o.filter;
  f.Q.value = o.q ?? 1;
  f.frequency.setValueAtTime(o.freq, o.at);
  if (o.to) f.frequency.linearRampToValueAtTime(o.to, o.at + o.dur);
  const g = c.createGain();
  envelope(g, o.at, o.attack ?? 0.004, o.gain, o.dur, o.sustain);
  src.connect(f);
  let tail: AudioNode = f;
  if (o.tremolo) {
    // Amplitude flutter, e.g. a spinning football or a crowd.
    const flutter = c.createGain();
    flutter.gain.value = 0.55;
    const lfo = c.createOscillator();
    const depth = c.createGain();
    lfo.frequency.value = o.tremolo;
    depth.gain.value = 0.45;
    lfo.connect(depth);
    depth.connect(flutter.gain);
    lfo.start(o.at);
    lfo.stop(o.at + o.dur + 0.05);
    f.connect(flutter);
    tail = flutter;
  }
  tail.connect(g);
  g.connect(dest);
  src.start(o.at, Math.random() * 1.5);
  src.stop(o.at + o.dur + 0.05);
}

/** Stadium crowd: a low rumble plus a flickering mid-range "voices" layer. `level` is 0..1. */
function crowd(c: AudioContext, dest: AudioNode, at: number, dur: number, level: number, attack = 0.25) {
  hiss(c, dest, {filter: 'lowpass', freq: 700, at, dur, gain: 0.04 + level * 0.18, attack, q: 0.4, sustain: true});
  hiss(c, dest, {filter: 'bandpass', freq: 1700, q: 0.7, at, dur, gain: 0.02 + level * 0.12, attack, tremolo: 9, sustain: true});
}

function newPlayBus(c: AudioContext): GainNode {
  const bus = c.createGain();
  bus.connect(master!);
  playBus = bus;
  return bus;
}

/** Fade out whatever the current play is still making (pressing NEXT, leaving the page, starting a new play). */
function hush(immediate = false) {
  if (!ctx || !playBus) return;
  const bus = playBus;
  playBus = null;
  const t = ctx.currentTime;
  bus.gain.cancelScheduledValues(t);
  bus.gain.setValueAtTime(bus.gain.value, t);
  bus.gain.linearRampToValueAtTime(0, t + (immediate ? 0.02 : 0.18));
  window.setTimeout(() => bus.disconnect(), 400);
}

/** Ball hits hands: a leather slap with a soft thump underneath. */
function catchSound(c: AudioContext, dest: AudioNode, at: number) {
  hiss(c, dest, {filter: 'highpass', freq: 1800, at, dur: 0.05, gain: 0.22});
  tone(c, dest, {freq: 180, to: 80, at, dur: 0.1, gain: 0.22});
}

/** A few quick rising chirps: the arcade "nice one" that gets longer for rarer answers. */
function sparkle(c: AudioContext, dest: AudioNode, at: number, count: number) {
  const scale = [784, 988, 1175, 1568];
  for (let i = 0; i < count; i++) tone(c, dest, {type: 'triangle', freq: scale[i], at: at + i * 0.075, dur: 0.1, gain: 0.07});
}

/** The release: a swish of air as the arm whips through, an arcade zip, and the leather leaving the fingertips. */
function throwSound(c: AudioContext, dest: AudioNode, at: number, power: number) {
  hiss(c, dest, {filter: 'bandpass', freq: 400, to: 3800, q: 1.3, at: at - 0.03, dur: 0.42, gain: 0.55 * power, attack: 0.1});
  hiss(c, dest, {filter: 'highpass', freq: 2800, at, dur: 0.3, gain: 0.14 * power, attack: 0.05});
  tone(c, dest, {freq: 300, to: 1500, at, dur: 0.22, gain: 0.05, attack: 0.03});
  tone(c, dest, {freq: 220, to: 90, at, dur: 0.06, gain: 0.14});
}

/** Incomplete: a short throw thuds into the turf and skips, then an arcade "miss" and a groan from the crowd. */
function incompleteSound(c: AudioContext, dest: AudioNode, t0: number, flight: number) {
  const release = t0 + flight * 0.16;
  const drop = t0 + flight * 0.7;
  throwSound(c, dest, release, 0.5);
  hiss(c, dest, {filter: 'bandpass', freq: 900, to: 1500, q: 2.2, at: release + 0.08, dur: drop - release - 0.08, gain: 0.14, attack: 0.12, tremolo: 24});
  tone(c, dest, {freq: 130, to: 60, at: drop, dur: 0.12, gain: 0.24});
  hiss(c, dest, {filter: 'lowpass', freq: 900, at: drop, dur: 0.07, gain: 0.14});
  tone(c, dest, {freq: 150, to: 75, at: t0 + flight * 0.9, dur: 0.07, gain: 0.08});
  tone(c, dest, {type: 'square', freq: 392, at: drop + 0.03, dur: 0.09, gain: 0.035});
  tone(c, dest, {type: 'square', freq: 262, at: drop + 0.14, dur: 0.16, gain: 0.035});
  hiss(c, dest, {filter: 'bandpass', freq: 1000, to: 560, q: 0.8, at: drop + 0.06, dur: 0.9, gain: 0.06, attack: 0.12, tremolo: 7});
}

export const sfx = {
  setEnabled(on: boolean) {
    enabled = on;
    if (!on) hush();
  },

  /** UI button press. */
  click() {
    const c = audio();
    if (!c || !master) return;
    tone(c, master, {type: 'triangle', freq: 720, at: c.currentTime, dur: 0.05, gain: 0.06});
  },

  /** Play-clock countdown tick (last five seconds): the same steady tick every second. */
  tick() {
    const c = audio();
    if (!c || !master) return;
    tone(c, master, {type: 'triangle', freq: 900, at: c.currentTime, dur: 0.08, gain: 0.3});
  },

  /** Play clock expired: two short beeps. */
  buzzer() {
    const c = audio();
    if (!c || !master) return;
    const t = c.currentTime;
    tone(c, master, {freq: 620, at: t, dur: 0.14, gain: 0.1, attack: 0.01});
    tone(c, master, {freq: 620, at: t + 0.2, dur: 0.14, gain: 0.1, attack: 0.01});
  },

  /**
   * Everything for one play: snap, throw, ball in flight, then the catch or the incompletion, plus crowd.
   * Offsets mirror the keyframes in camera.css (release at 16% of the flight; an incomplete pass lands at 70%).
   */
  flight(yards: number, flightMs: number) {
    const c = audio();
    if (!c || !master) return;
    hush(true);
    const bus = newPlayBus(c);
    const t0 = c.currentTime + 0.02;
    const flight = flightMs / 1000;
    const land = t0 + flight;

    // The snap.
    hiss(c, bus, {filter: 'bandpass', freq: 1800, q: 1.2, at: t0, dur: 0.05, gain: 0.35});
    tone(c, bus, {freq: 110, to: 60, at: t0, dur: 0.1, gain: 0.2});

    if (yards <= 0) return incompleteSound(c, bus, t0, flight);

    // Release: longer throws get a bigger, longer whoosh.
    const power = 0.6 + (yards / 100) * 0.5;
    const release = t0 + flight * 0.16;
    throwSound(c, bus, release, power);

    // Ball in flight: a spinning whoosh that rises with the climb and falls away on the way down.
    const apex = t0 + flight * 0.58;
    const climb = apex - (release + 0.1);
    hiss(c, bus, {filter: 'bandpass', freq: 800, to: 2200, q: 2.2, at: release + 0.1, dur: climb + 0.1, gain: 0.34 * power, attack: climb * 0.85, tremolo: 24});
    hiss(c, bus, {filter: 'bandpass', freq: 2200, to: 750, q: 2.2, at: apex, dur: land - apex, gain: 0.34 * power, attack: 0.04, tremolo: 24});

    // Catch: leather slap and thump, then the crowd (and some arcade sparkle) in proportion to the gain.
    catchSound(c, bus, land);
    const level = yards >= 100 ? 0.8 : yards >= 85 ? 0.6 : yards >= 60 ? 0.4 : yards >= 30 ? 0.22 : 0.1;
    crowd(c, bus, land + 0.05, 0.9 + level * 2.4, level, 0.15);
    const sparkles = yards >= 100 ? 4 : yards >= 85 ? 3 : yards >= 60 ? 2 : 0;
    sparkle(c, bus, land + 0.08, sparkles);
  },

  hush,

  /** End of the drive: the crowd applauds a good one. */
  drive(total: number, count: number) {
    const c = audio();
    if (!c || !master || total < count * 60) return;
    crowd(c, newPlayBus(c), c.currentTime + 0.05, 2, 0.35, 0.2);
  },
};
