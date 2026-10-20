// Lesson video links: only well-formed YouTube ids reach the page, in order, without duplicates.
import assert from "node:assert/strict";
import { test } from "node:test";
import { isVideoId, playableVideos, thumbnailUrl, watchUrl } from "./videos.js";

test("watch and thumbnail urls point at YouTube for the id", () => {
  assert.equal(watchUrl("Tn6-PIqc4UM"), "https://www.youtube.com/watch?v=Tn6-PIqc4UM");
  assert.equal(thumbnailUrl("Tn6-PIqc4UM"), "https://i.ytimg.com/vi/Tn6-PIqc4UM/mqdefault.jpg");
});

test("ids must be 11 url-safe characters", () => {
  assert.ok(isVideoId("00lxm_doFYw"));
  for (const bad of ["", "short", "Tn6-PIqc4UMx", "javascript:x", "a/b?c=d&e=f", null, 42]) assert.equal(isVideoId(bad), false, String(bad));
});

test("playable videos drop malformed and repeated entries but keep the server order", () => {
  const vids = [
    { id: "bbbbbbbbbbb", title: "B" },
    { id: "bad", title: "X" },
    { id: "aaaaaaaaaaa", title: "A" },
    { id: "bbbbbbbbbbb", title: "B again" },
    null,
  ];
  assert.deepEqual(
    playableVideos(vids).map((v) => v.title),
    ["B", "A"]
  );
  assert.deepEqual(playableVideos(undefined), []);
});
