// MySalaah Challenge mode: the service two mats play Star Rally through (3.25).
//
// Separate from the map service (tools/worker.js) on purpose: that one promises to know nothing
// about what a mat does.
//
// WHAT IT HOLDS, all in memory and gone when the players leave: a 6-digit code, who is waiting,
// and which two connections are playing each other. NOTHING IS WRITTEN TO STORAGE. No names,
// no history. An internet address is looked at only to limit guessing, and is forgotten.
//
// WHAT IT PASSES ON: a short list of game messages, rebuilt field by field, so that nothing
// else (no words, no pictures) can travel from one mat to another through here.
//
// ONE OBJECT FOR EVERYONE (the "Lobby"). Plenty for this many mats, and it means a code, the
// queue and the games are all in one place.

// Cloudflare lets this file export only the handler and the Durable Object; the rest is
// in rooms.js.
import { Rooms } from "./rooms.js";

export class Lobby {
  constructor() {
    this.rooms = new Rooms();
  }

  async fetch(request) {
    const pair = new WebSocketPair();
    const [theirs, ours] = [pair[0], pair[1]];
    ours.accept();
    const address = request.headers.get("cf-connecting-ip") || "unknown";
    if (this.rooms.join(ours, address)) {
      ours.addEventListener("message", (e) => this.rooms.message(ours, e.data));
      ours.addEventListener("close", () => this.rooms.part(ours, "lost"));
      ours.addEventListener("error", () => this.rooms.part(ours, "lost"));
    }
    return new Response(null, { status: 101, webSocket: theirs });
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== "/play") return new Response("MySalaah play service\n");
    if ((request.headers.get("upgrade") || "").toLowerCase() !== "websocket") {
      return new Response("expected a websocket", { status: 426 });
    }
    return env.LOBBY.get(env.LOBBY.idFromName("lobby")).fetch(request);
  },
};
