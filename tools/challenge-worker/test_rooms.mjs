import test from "node:test";
import assert from "node:assert/strict";
import * as w from "./rooms.js";

const sock = () => ({ got: [], closed: false, send(t) { this.got.push(JSON.parse(t)); }, close() { this.closed = true; } });
let clock = 0, next = 123456;
const rooms = () => { clock = 1000000; next = 123456; return new w.Rooms(() => clock, () => next++); };
const say = (r, s, m) => r.message(s, JSON.stringify(m));
const last = (s) => s.got[s.got.length - 1];
function two(r) { const a = sock(), b = sock(); r.join(a, "1"); r.join(b, "2"); return [a, b]; }
function playing(r) { const [a, b] = two(r); say(r, a, { t: "host", v: 1 }); say(r, b, { t: "join", v: 1, code: last(a).code }); return [a, b]; }

test("a code joins exactly the two", () => {
  const r = rooms(), [a, b] = two(r);
  say(r, a, { t: "host", v: 1 });
  assert.match(last(a).code, /^\d{6}$/);
  say(r, b, { t: "join", v: 1, code: last(a).code });
  assert.deepEqual(last(a), { t: "matched", host: true, how: "friend" });
  assert.deepEqual(last(b), { t: "matched", host: false, how: "friend" });
  const c = sock(); r.join(c, "3"); say(r, c, { t: "join", v: 1, code: "123456" });
  assert.equal(last(c).why, "code");                 // a code works once
});
test("a code dies after five minutes", () => {
  const r = rooms(), [a, b] = two(r);
  say(r, a, { t: "host", v: 1 }); const code = last(a).code;
  clock += w.CODE_LIFE + 1; say(r, b, { t: "join", v: 1, code });
  assert.equal(last(b).why, "code"); assert.equal(last(a).why, "expired");
});
test("guessing is stopped, then allowed again later", () => {
  const r = rooms(), [a, b] = two(r);
  say(r, a, { t: "host", v: 1 }); const code = last(a).code;
  for (let i = 0; i < w.GUESSES; i++) { say(r, b, { t: "join", v: 1, code: "000000" }); clock += 1000; }
  say(r, b, { t: "join", v: 1, code });
  assert.equal(last(b).why, "wait");
  const c = sock(); r.join(c, "2"); say(r, c, { t: "join", v: 1, code });
  assert.equal(last(c).why, "wait");                 // a new connection does not reset it
  clock += w.GUESS_WINDOW; say(r, a, { t: "host", v: 1 }); say(r, b, { t: "join", v: 1, code: last(a).code });
  assert.equal(last(b).t, "matched");
});
test("find a player pairs the two who are waiting, and never a mat with itself", () => {
  const r = rooms(), [a, b] = two(r);
  say(r, a, { t: "find", v: 1 }); say(r, a, { t: "find", v: 1 });
  assert.equal(a.got.length, 0);
  say(r, b, { t: "find", v: 1 });
  assert.equal(last(a).host, true); assert.equal(last(b).how, "find");
});
test("a mat that stopped waiting is not matched", () => {
  const r = rooms(), [a, b] = two(r);
  say(r, a, { t: "find", v: 1 }); say(r, a, { t: "bye", why: "pray" });
  assert.equal(a.closed, true);
  say(r, b, { t: "find", v: 1 });
  assert.equal(b.got.length, 0);
});
test("another version is told so", () => {
  const r = rooms(), [a] = two(r);
  say(r, a, { t: "find", v: 2 }); assert.equal(last(a).why, "version");
});
test("only game numbers pass", () => {
  const r = rooms(), [a, b] = playing(r); const n = b.got.length;
  say(r, a, { t: "p", y: 300, name: "x" });
  assert.deepEqual(last(b), { t: "p", y: 300 });
  for (const bad of [{ t: "p", y: "hello" }, { t: "chat", text: "hi" }, { t: "p" }, { t: "__proto__" }, null, 7, [1]]) say(r, a, bad);
  r.message(a, "not json"); r.message(a, new ArrayBuffer(4));
  r.message(a, JSON.stringify({ t: "p", y: 1, pad: "x".repeat(300) }));
  assert.equal(b.got.length, n + 1);
});
test("too fast a sender is ignored for the rest of that second", () => {
  const r = rooms(), [a, b] = playing(r); clock += 1000; const n = b.got.length;
  for (let i = 0; i < 200; i++) say(r, a, { t: "p", y: i });
  assert.equal(b.got.length - n, w.PER_SECOND);
});
test("leaving tells the friend why and closes both", () => {
  const r = rooms(), [a, b] = playing(r);
  say(r, a, { t: "bye", why: "pray" });
  assert.deepEqual(last(b), { t: "gone", why: "pray" });
  assert.ok(a.closed && b.closed); assert.equal(r.all.size, 0);
});
test("a reason made up by a stranger becomes plain quit", () => {
  const r = rooms(), [a, b] = playing(r);
  say(r, a, { t: "bye", why: "rude words" }); assert.equal(last(b).why, "quit");
});
test("one address cannot hold the service", () => {
  const r = rooms(); const many = [...Array(w.PER_ADDRESS + 1)].map(sock);
  const let_in = many.map((s) => r.join(s, "9"));
  assert.equal(let_in.filter(Boolean).length, w.PER_ADDRESS);
  assert.equal(last(many.at(-1)).why, "busy");
});
test("a start may say Together and which picture, and still passes without", () => {
  const r = rooms(), [a, b] = playing(r);
  say(r, a, { t: "start", level: 1 }); assert.deepEqual(last(b), { t: "start", level: 1 });
  say(r, a, { t: "start", level: 1, mode: 1, picture: 4, name: "x" });
  assert.deepEqual(last(b), { t: "start", level: 1, mode: 1, picture: 4 });
  say(r, a, { t: "start", level: 1, mode: "rude words", picture: null });
  assert.deepEqual(last(b), { t: "start", level: 1 });
});
test("a friendly tap is a number and nothing else", () => {
  const r = rooms(), [a, b] = playing(r); const n = b.got.length;
  say(r, a, { t: "wave", n: 2, text: "hello" }); assert.deepEqual(last(b), { t: "wave", n: 2 });
  for (const bad of [{ t: "wave" }, { t: "wave", n: "hello" }, { t: "reach", n: [1] }, { t: "can" }]) say(r, a, bad);
  assert.equal(b.got.length, n + 1);
  say(r, a, { t: "can", n: 2 }); say(r, a, { t: "reach", n: 1 }); assert.equal(b.got.length, n + 3);
});
