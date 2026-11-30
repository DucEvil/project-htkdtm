/** Chỉ nạp ảnh HTTPS, không nhận URL có thông tin đăng nhập. */
export function dishImageUrl(value?: string | null): string | null {
  if (
    !value ||
    value.length > 2048 ||
    /\s/.test(value) ||
    [...value].some((character) => character.charCodeAt(0) < 32)
  )
    return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" &&
      !url.username &&
      !url.password &&
      !url.port
      ? value
      : null;
  } catch {
    return null;
  }
}
