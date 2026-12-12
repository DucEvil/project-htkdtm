import { useEffect, useRef } from "react";
import { useTracking } from "./useTracking";

/** Mỗi request/món ghi một impression khi >=50% thẻ nằm trong khung nhìn và tab đang hiện. */
export function useRecommendationImpression(
  requestId: string,
  menuItemId: number,
) {
  const ref = useRef<HTMLElement>(null);
  const tracking = useTracking();
  useEffect(() => {
    const element = ref.current;
    if (!element || !tracking) return;
    let observed = false;
    const mark = () => {
      if (document.visibilityState === "visible" && observed)
        tracking.impression(requestId, menuItemId);
    };
    const measure = () => {
      const rect = element.getBoundingClientRect();
      const width = Math.max(
        0,
        Math.min(rect.right, window.innerWidth) - Math.max(rect.left, 0),
      );
      const height = Math.max(
        0,
        Math.min(rect.bottom, window.innerHeight) - Math.max(rect.top, 0),
      );
      observed =
        rect.width > 0 &&
        rect.height > 0 &&
        (width * height) / (rect.width * rect.height) >= 0.5;
      mark();
    };
    const observer =
      typeof IntersectionObserver === "undefined"
        ? null
        : new IntersectionObserver(
            (entries) => {
              const entry = entries.find((value) => value.target === element);
              if (entry) {
                observed =
                  entry.isIntersecting && entry.intersectionRatio >= 0.5;
                mark();
              }
            },
            { threshold: 0.5, rootMargin: "0px" },
          );
    if (observer) observer.observe(element);
    else {
      measure();
      window.addEventListener("scroll", measure, true);
      window.addEventListener("resize", measure);
    }
    document.addEventListener("visibilitychange", mark);
    return () => {
      observer?.disconnect();
      window.removeEventListener("scroll", measure, true);
      window.removeEventListener("resize", measure);
      document.removeEventListener("visibilitychange", mark);
    };
  }, [tracking, requestId, menuItemId]);
  return ref;
}
