import {
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent,
  type PointerEvent,
} from "react";

export function useRecommendationScroll(requestId: string | undefined) {
  const ref = useRef<HTMLDivElement>(null);
  const step = useRef(0);
  const drag = useRef<{ id: number; x: number; left: number } | null>(null);
  const dragged = useRef(false);
  const [first, setFirst] = useState(0);
  const [last, setLast] = useState(0);

  useLayoutEffect(() => {
    const row = ref.current;
    setFirst(0);
    setLast(0);
    drag.current = null;
    dragged.current = false;
    if (!row || row.children.length < 2) return;

    const measure = () => {
      // Đo cả khoảng cách giữa hai thẻ, kể cả khi trình duyệt đang phóng to.
      step.current =
        row.children[1].getBoundingClientRect().left -
        row.children[0].getBoundingClientRect().left;
      if (step.current <= 0) return;
      setLast(Math.round((row.scrollWidth - row.clientWidth) / step.current));
      setFirst(Math.round(row.scrollLeft / step.current));
    };
    measure();
    const observer =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(measure)
        : null;
    observer?.observe(row);
    observer?.observe(row.children[0]);
    window.addEventListener("resize", measure);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [requestId]);

  function goTo(index: number) {
    ref.current?.scrollTo({
      left: Math.max(0, Math.min(last, index)) * step.current,
    });
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (
      event.target !== event.currentTarget ||
      event.altKey ||
      event.ctrlKey ||
      event.metaKey
    )
      return;
    const targets: Record<string, number> = {
      ArrowLeft: first - 1,
      ArrowRight: first + 1,
      Home: 0,
      End: last,
    };
    if (typeof targets[event.key] !== "number") return;
    event.preventDefault();
    goTo(targets[event.key]);
  }

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    dragged.current = false;
    // Dùng cuộn gốc cho màn hình cảm ứng, chỉ xử lý kéo bằng chuột.
    if (!last || event.pointerType !== "mouse" || event.button !== 0) return;
    drag.current = {
      id: event.pointerId,
      x: event.clientX,
      left: event.currentTarget.scrollLeft,
    };
    // Giữ đích bấm ban đầu để liên kết và nút vẫn nhận click khi không kéo.
    (event.target as Element).setPointerCapture(event.pointerId);
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    const start = drag.current;
    if (!start || start.id !== event.pointerId) return;
    const dx = start.x - event.clientX;
    if (!dragged.current && Math.abs(dx) < 6) return;
    dragged.current = true;
    event.currentTarget.dataset.dragging = "true";
    event.currentTarget.scrollLeft = start.left + dx;
  }

  function finishDrag(event: PointerEvent<HTMLDivElement>) {
    const start = drag.current;
    if (!start || start.id !== event.pointerId) return;
    drag.current = null;
    if (!dragged.current) return;
    const row = event.currentTarget;
    const distance = row.scrollLeft - start.left;
    // Kéo qua 48px sẽ sang ít nhất một thẻ, kéo xa có thể đi qua nhiều thẻ.
    const shifts =
      Math.abs(distance) > 48
        ? Math.max(1, Math.round(Math.abs(distance) / step.current))
        : 0;
    delete row.dataset.dragging;
    goTo(Math.round(start.left / step.current) + Math.sign(distance) * shifts);
  }

  function onClickCapture(event: MouseEvent<HTMLDivElement>) {
    if (dragged.current && event.detail > 0) {
      event.preventDefault();
      event.stopPropagation();
    }
  }

  return {
    first,
    last,
    goTo,
    rowProps: {
      ref,
      onScroll: () => {
        if (ref.current && step.current > 0) {
          setFirst(
            Math.max(
              0,
              Math.min(last, Math.round(ref.current.scrollLeft / step.current)),
            ),
          );
        }
      },
      onKeyDown,
      onPointerDown,
      onPointerMove,
      onPointerUp: finishDrag,
      onPointerCancel: finishDrag,
      onLostPointerCapture: finishDrag,
      onClickCapture,
    },
  };
}
