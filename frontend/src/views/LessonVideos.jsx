// Recommended videos for a lesson as a carousel of YouTube cards; each opens on YouTube in a new tab.
// Videos come from GET /items/{id}/module: the curated list, or live YouTube results when the server has a key.
import { playableVideos, thumbnailUrl, watchUrl } from "../lib/videos.js";
import * as I from "../ui/icons.jsx";
import { Button, Card, Carousel, Chip, IconDisc } from "../ui/kit.jsx";

const SOURCE = { youtube: { tone: "accent", label: "Top on YouTube" }, curated: { tone: "locked", label: "Curated picks" } };

function VideoCard({ video }) {
  return (
    <li className="w-[min(260px,78vw)] shrink-0 snap-start">
      <Card
        as="a"
        href={watchUrl(video.id)}
        target="_blank"
        rel="noreferrer"
        radius="card"
        pad="none"
        aria-label={`${video.title} by ${video.channel} (opens YouTube)`}
        className="lift flex h-full flex-col gap-2.5 p-2.5 text-ink no-underline"
      >
        <span className="relative block aspect-video overflow-hidden rounded-tile bg-ink">
          <img src={thumbnailUrl(video.id)} alt="" loading="lazy" referrerPolicy="no-referrer" className="size-full object-cover" />
          <IconDisc icon={I.Play} size="md" className="absolute bottom-2 left-2 bg-white text-ink" />
        </span>
        <span className="flex flex-1 flex-col gap-0.5 px-1.5 pb-1.5">
          <span className="line-clamp-2 font-bold leading-snug">{video.title}</span>
          <span className="text-sm font-medium text-ink-faint">{video.channel}</span>
        </span>
      </Card>
    </li>
  );
}

export function LessonVideos({ videos, source, searchUrl, topic }) {
  const list = playableVideos(videos);
  const s = SOURCE[source] ?? SOURCE.curated;
  return (
    <Card radius="card" pad="none" className="flex flex-col gap-3 p-[clamp(18px,3vw,28px)]">
      {list.length > 0 && (
        <Carousel
          title="Recommended videos"
          label={`Recommended videos on ${topic}`}
          meta={
            <Chip size="sm" tone={s.tone}>
              {s.label}
            </Chip>
          }
        >
          {list.map((v) => (
            <VideoCard key={v.id} video={v} />
          ))}
        </Carousel>
      )}
      <Button as="a" href={searchUrl} target="_blank" rel="noreferrer" size="sm" variant="outline" iconRight={I.External} className="self-start">
        {list.length ? "More on YouTube" : `Search YouTube for ${topic}`}
      </Button>
    </Card>
  );
}
