// Horizontal carousel: a scroll-snapping track of <li> children with previous / next buttons that page through it.
// Works with touch, trackpad and keyboard scrolling too; the buttons disable themselves at either end.
import { useCallback, useEffect, useRef, useState } from "react";
import * as I from "./icons.jsx";
import { Button, Heading } from "./primitives.jsx";

export function Carousel({ title, meta, label = title, children }) {
  const track = useRef(null);
  const [edges, setEdges] = useState({ start: true, end: true });
  const measure = useCallback(() => {
    const el = track.current;
    if (el) setEdges({ start: el.scrollLeft <= 1, end: el.scrollLeft + el.clientWidth >= el.scrollWidth - 1 });
  }, []);
  useEffect(() => {
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(track.current);
    return () => ro.disconnect();
  }, [measure]);
  const page = (dir) => {
    const el = track.current;
    el.scrollBy({ left: dir * el.clientWidth * 0.85, behavior: window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  };
  return (
    <section aria-label={label} className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <Heading as="h2" size="xs">
            {title}
          </Heading>
          {meta}
        </div>
        <div className="flex gap-2">
          <Button size="sm" variant="outline" round icon={I.ArrowLeft} aria-label="Previous" disabled={edges.start} onClick={() => page(-1)} />
          <Button size="sm" variant="outline" round icon={I.ArrowRight} aria-label="Next" disabled={edges.end} onClick={() => page(1)} />
        </div>
      </div>
      <ul ref={track} onScroll={measure} className="m-0 flex list-none snap-x snap-mandatory gap-3 overflow-x-auto scroll-smooth p-0 pb-2">
        {children}
      </ul>
    </section>
  );
}
