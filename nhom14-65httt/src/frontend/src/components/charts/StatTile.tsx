import type { ReactNode } from "react";

/** Ô số liệu: tiêu đề, giá trị lớn, ghi chú ngắn về cách tính. */
export default function StatTile({
  title,
  value,
  children,
}: {
  title: string;
  value: string;
  children?: ReactNode;
}) {
  return (
    <article className="insights-tile">
      <h2>{title}</h2>
      <p className="insights-value">{value}</p>
      {children && <p>{children}</p>}
    </article>
  );
}
