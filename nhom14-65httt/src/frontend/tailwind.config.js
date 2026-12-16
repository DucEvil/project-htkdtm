/**
 * Tailwind dùng cho trang chủ, khung điều hướng và giỏ hàng nhanh dùng chung.
 * - Tắt preflight để không reset CSS của các trang hiện có.
 * - `important: "#vv-storefront"` tăng độ ưu tiên của utility, chỉ áp dụng
 *   bên trong phần tử gốc storefront và thắng các quy tắc toàn cục trong styles.css.
 *
 * @type {import("tailwindcss").Config}
 */
export default {
  content: [
    "./src/components/storefront/**/*.{ts,tsx}",
    "./src/components/recommendation/**/*.{ts,tsx}",
    "./src/components/cart/CartDrawer.tsx",
    "./src/pages/HomePage.tsx",
  ],
  important: "#vv-storefront",
  corePlugins: { preflight: false },
  theme: {
    extend: {
      colors: {
        brand: { DEFAULT: "#FFC400", soft: "#FFF6D6", dark: "#E5AE00" },
        navy: { DEFAULT: "#0F1D3A", 700: "#112240", 600: "#1C3159" },
        page: "#F5F6F8",
        ink: "#1F2937",
        muted: "#6B7280",
        danger: "#EF4444",
        success: "#10B981",
      },
      fontFamily: {
        sans: ['"Be Vietnam Pro"', "Inter", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
