/** Khóa phiên dùng chung cho gợi ý, sự kiện và đặt đơn (quy thuộc BI cùng phiên). */
export const SESSION_STORAGE_KEY = "viviet.session.v1";

export const uuidPattern =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

/** Mỗi tab giữ một session_id trong sessionStorage; lỗi storage thì sinh tạm. */
export function browserSessionId(): string {
  try {
    const existing = sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (existing && uuidPattern.test(existing)) return existing;
    const id = crypto.randomUUID();
    sessionStorage.setItem(SESSION_STORAGE_KEY, id);
    return id;
  } catch {
    return crypto.randomUUID();
  }
}
