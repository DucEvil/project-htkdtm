export type PageToken = number | "ellipsis-left" | "ellipsis-right";

/** Tính dãy số trang cần hiển thị (có dấu "…" khi nhiều trang). */
export function buildPageTokens(
  current: number,
  totalPages: number,
): PageToken[] {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, index) => index + 1);
  }
  const tokens: PageToken[] = [1];
  const start = Math.max(2, Math.min(current - 1, totalPages - 3));
  const end = Math.min(totalPages - 1, Math.max(current + 1, 4));
  if (start > 2) tokens.push("ellipsis-left");
  for (let page = start; page <= end; page++) tokens.push(page);
  if (end < totalPages - 1) tokens.push("ellipsis-right");
  tokens.push(totalPages);
  return tokens;
}

