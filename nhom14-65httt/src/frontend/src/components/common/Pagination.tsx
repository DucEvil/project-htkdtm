import { buildPageTokens } from "../../utils/pagination";
import "./pagination.css";

export interface PaginationProps {
  offset: number;
  limit: number;
  total?: number;
  hasNext?: boolean;
  disabled?: boolean;
  ariaLabel: string;
  className?: string;
  summary?: string;
  onChange: (nextOffset: number) => void;
}

export default function Pagination({
  offset,
  limit,
  total,
  hasNext,
  disabled = false,
  ariaLabel,
  className = "",
  summary,
  onChange,
}: PaginationProps) {
  const currentPage = Math.floor(offset / limit) + 1;
  const knownTotal = total !== undefined;
  const totalPages = knownTotal
    ? Math.max(currentPage, Math.max(1, Math.ceil(total / limit)))
    : hasNext
      ? currentPage + 1
      : currentPage;
  const canPrev = offset > 0 && !disabled;
  const canNext = knownTotal
    ? offset + limit < total && !disabled
    : Boolean(hasNext) && !disabled;
  const tokens = buildPageTokens(currentPage, totalPages);

  return (
    <nav className={`vv-pagination ${className}`.trim()} aria-label={ariaLabel}>
      <div className="vv-pagination-controls">
        <button
          type="button"
          className="vv-pagination-nav"
          disabled={!canPrev}
          onClick={() => onChange(Math.max(0, offset - limit))}
        >
          Trang trước
        </button>
        <div className="vv-pagination-pages" role="group" aria-label="Số trang">
          {tokens.map((token) =>
            typeof token === "number" ? (
              <button
                key={token}
                type="button"
                className={`vv-pagination-num${token === currentPage ? " is-active" : ""}`}
                aria-label={`Trang ${token}`}
                aria-current={token === currentPage ? "page" : undefined}
                disabled={disabled || token === currentPage}
                onClick={() => onChange((token - 1) * limit)}
              >
                {token}
              </button>
            ) : (
              <span
                key={token}
                className="vv-pagination-ellipsis"
                aria-hidden="true"
              >
                …
              </span>
            ),
          )}
        </div>
        <button
          type="button"
          className="vv-pagination-nav"
          disabled={!canNext}
          onClick={() => onChange(offset + limit)}
        >
          Trang sau
        </button>
      </div>
      {summary && <span className="vv-pagination-summary">{summary}</span>}
    </nav>
  );
}
