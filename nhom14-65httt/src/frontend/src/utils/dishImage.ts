const illustrationUrls = new Set(
  [
    "rice",
    "bun",
    "snacks",
    "fish",
    "hotpot",
    "korean",
    "drinks",
    "ricepaper",
  ].map((key) => `/images/dishes/${key}-illustration.jpg`),
);
export const isDishIllustration = (value: string) =>
  illustrationUrls.has(value);
/** Nhận ảnh HTTPS hoặc tài nguyên minh họa được đóng gói cùng ứng dụng. */
export function dishImageUrl(value?: string | null): string | null {
  if (
    !value ||
    value.length > 2048 ||
    /\s/.test(value) ||
    [...value].some((character) => character.charCodeAt(0) < 32)
  )
    return null;
  if (isDishIllustration(value)) return value;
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
