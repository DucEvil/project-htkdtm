import { useEffect, useState } from "react";
import { getMenuItemReviews } from "../api/reviews";
import type { PublicReviewPage } from "../types/review";

const pageSize = 5;

function validPage(page: PublicReviewPage, offset: number) {
  return (
    page &&
    page.offset === offset &&
    Number.isSafeInteger(page.limit) &&
    page.limit >= 1 &&
    page.limit <= 100 &&
    Number.isSafeInteger(page.total) &&
    page.total >= 0 &&
    (page.total === 0
      ? page.average_rating === null
      : typeof page.average_rating === "number" &&
        page.average_rating >= 1 &&
        page.average_rating <= 5) &&
    Array.isArray(page.items) &&
    page.items.length <= page.limit &&
    page.items.length <= page.total &&
    (page.total === 0 || page.items.length > 0) &&
    page.items.every(
      (entry) =>
        entry &&
        Number.isSafeInteger(entry.id) &&
        entry.id > 0 &&
        Number.isInteger(entry.rating) &&
        entry.rating >= 1 &&
        entry.rating <= 5 &&
        typeof entry.comment === "string" &&
        typeof entry.created_at === "string" &&
        Number.isFinite(Date.parse(entry.created_at)),
    )
  );
}

/** Giữ trang đang đọc khi tải trang khác. DishContent được tạo lại theo mã món. */
export function useDishReviews(itemId?: number) {
  const [request, setRequest] = useState({ offset: 0 });
  const [page, setPage] = useState<PublicReviewPage | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  useEffect(() => {
    if (!itemId) return;
    const controller = new AbortController();
    const { signal } = controller;
    const { offset } = request;
    async function read(id: number) {
      try {
        const result = await getMenuItemReviews(
          id,
          { offset, limit: pageSize },
          { signal },
        );
        if (signal.aborted) return;
        if (!validPage(result, offset)) {
          setStatus("error");
          return;
        }
        setPage(result);
        setStatus("ready");
      } catch {
        if (!signal.aborted) setStatus("error");
      }
    }
    void read(itemId);
    return () => controller.abort();
  }, [itemId, request]);

  function load(offset = request.offset) {
    setStatus("loading");
    setRequest({ offset });
  }
  return { page, status, load };
}
