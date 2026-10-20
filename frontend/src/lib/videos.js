// YouTube links for the lesson video carousel. Pure, so Node can test it.
const VIDEO_ID = /^[A-Za-z0-9_-]{11}$/;

export const isVideoId = (id) => typeof id === "string" && VIDEO_ID.test(id);
export const watchUrl = (id) => `https://www.youtube.com/watch?v=${encodeURIComponent(id)}`;
export const thumbnailUrl = (id) => `https://i.ytimg.com/vi/${encodeURIComponent(id)}/mqdefault.jpg`;

/** Videos safe to render: valid ids only, first occurrence of each, in the server's order. */
export function playableVideos(videos) {
  const seen = new Set();
  return (videos ?? []).filter((v) => isVideoId(v?.id) && !seen.has(v.id) && seen.add(v.id));
}
