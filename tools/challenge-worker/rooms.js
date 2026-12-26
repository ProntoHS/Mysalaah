// The rooms of the Challenge mode service, with nothing of Cloudflare in them, so that they
// can be tested on their own. See worker.js.

export const VERSION = 1;
export const CODE_LIFE = 5 * 60 * 1000;
export const GUESS_WINDOW = 10 * 60 * 1000;
export const GUESSES = 5;            // wrong codes from one address in that window
export const PER_ADDRESS = 6;        // connections at once from one address
export const MOST = 400;             // connections at once, all told
export const LARGEST = 200;          // bytes in a message
export const PER_SECOND = 60;        // messages from one mat

// What may pass from one mat to the other: the type, and the numbers that may come with it.
export const PASSED = {
  start: ["level"],
  p: ["y"],
  serve: ["x", "y", "vx", "vy", "speed"],
  hit: ["x", "y", "vx", "vy", "speed", "rally"],
  miss: [],
  ping: ["n"],
  pong: ["n"],
  // 3.39: what a mat can do, how long its lantern is, and a friendly tap. The tap is a number from
  // 0 to 3: each mat has its own picture and words for it, so no words travel.
  can: ["n"],
  reach: ["n"],
  wave: ["n"],
};
// Numbers that may come with a message and need not (3.39). A bad one is left out.
export const MAY = { start: ["mode", "picture"] };
const WHY_GONE = ["quit", "pray", "sleep"];

export class Rooms {
  constructor(now = () => Date.now(), random = () => {
    const a = new Uint32Array(1);
    crypto.getRandomValues(a);
    return a[0];
  }) {
    this.now = now;
    this.random = random;
    this.all = new Map();       // socket -> {address, code, peer, waiting, count, second}
    this.codes = new Map();     // code -> {socket, until}
    this.queue = null;          // the one mat waiting in "Find a player"
    this.wrong = new Map();     // address -> [times]
  }

  join(socket, address) {
    let same = 0;
    for (const s of this.all.values()) if (s.address === address) same += 1;
    if (this.all.size >= MOST || same >= PER_ADDRESS) {
      this.tell(socket, { t: "no", why: "busy" });
      socket.close(1013, "busy");
      return false;
    }
    this.all.set(socket, { address, code: null, peer: null, count: 0, second: 0 });
    return true;
  }

  tell(socket, message) {
    try {
      socket.send(JSON.stringify(message));
    } catch (e) {
      // it has gone; its close will tidy up
    }
  }

  guesses(address) {
    const since = this.now() - GUESS_WINDOW;
    const times = (this.wrong.get(address) || []).filter((t) => t > since);
    if (times.length) this.wrong.set(address, times);
    else this.wrong.delete(address);
    return times;
  }

  sweep() {
    for (const [code, held] of this.codes) {
      if (held.until <= this.now()) {
        this.codes.delete(code);
        const state = this.all.get(held.socket);
        if (state) state.code = null;
        this.tell(held.socket, { t: "no", why: "expired" });
      }
    }
  }

  // Stop waiting, whichever way this mat was waiting.
  withdraw(socket) {
    const state = this.all.get(socket);
    if (!state) return;
    if (state.code) this.codes.delete(state.code);
    state.code = null;
    if (this.queue === socket) this.queue = null;
  }

  pair(first, second, how) {
    this.withdraw(first);
    this.withdraw(second);
    this.all.get(first).peer = second;
    this.all.get(second).peer = first;
    // The first is the mat that waited: it chooses the level and serves.
    this.tell(first, { t: "matched", host: true, how });
    this.tell(second, { t: "matched", host: false, how });
  }

  message(socket, text) {
    const state = this.all.get(socket);
    if (!state) return;
    const second = Math.floor(this.now() / 1000);
    if (state.second !== second) {
      state.second = second;
      state.count = 0;
    }
    state.count += 1;
    if (state.count > PER_SECOND) return;
    if (typeof text !== "string" || text.length > LARGEST) return;
    let m;
    try {
      m = JSON.parse(text);
    } catch (e) {
      return;
    }
    if (!m || typeof m !== "object" || typeof m.t !== "string") return;
    this.sweep();

    if (Object.prototype.hasOwnProperty.call(PASSED, m.t)) {
      if (!state.peer) return;
      const out = { t: m.t };
      for (const field of PASSED[m.t]) {
        if (typeof m[field] !== "number" || !Number.isFinite(m[field])) return;
        out[field] = m[field];
      }
      for (const field of MAY[m.t] || []) {
        if (typeof m[field] === "number" && Number.isFinite(m[field])) out[field] = m[field];
      }
      this.tell(state.peer, out);
      return;
    }
    if (m.t === "bye") {
      this.part(socket, WHY_GONE.includes(m.why) ? m.why : "quit");
      return;
    }
    if (state.peer) return;              // already playing
    if (m.v !== VERSION) {
      this.tell(socket, { t: "no", why: "version" });
      return;
    }
    if (m.t === "host") {
      this.withdraw(socket);
      let code = null;
      for (let tries = 0; tries < 50 && !code; tries += 1) {
        const made = String(this.random() % 1000000).padStart(6, "0");
        if (!this.codes.has(made)) code = made;
      }
      if (!code) {
        this.tell(socket, { t: "no", why: "busy" });
        return;
      }
      state.code = code;
      this.codes.set(code, { socket, until: this.now() + CODE_LIFE });
      this.tell(socket, { t: "code", code });
    } else if (m.t === "join") {
      const times = this.guesses(state.address);
      if (times.length >= GUESSES) {
        this.tell(socket, { t: "no", why: "wait" });
        return;
      }
      const held = this.codes.get(String(m.code));
      if (!held || held.socket === socket) {
        times.push(this.now());
        this.wrong.set(state.address, times);
        this.tell(socket, { t: "no", why: "code" });
        return;
      }
      this.pair(held.socket, socket, "friend");
    } else if (m.t === "find") {
      this.withdraw(socket);
      if (this.queue && this.all.has(this.queue)) this.pair(this.queue, socket, "find");
      else this.queue = socket;
    }
  }

  // One side has finished: tell the other why, and close both.
  part(socket, why) {
    const state = this.all.get(socket);
    if (!state) return;
    this.withdraw(socket);
    this.all.delete(socket);
    const peer = state.peer;
    if (peer && this.all.has(peer)) {
      this.all.delete(peer);
      this.tell(peer, { t: "gone", why });
      this.close(peer);
    }
    this.close(socket);
  }

  close(socket) {
    try {
      socket.close(1000, "done");
    } catch (e) {
      // already closed
    }
  }
}
