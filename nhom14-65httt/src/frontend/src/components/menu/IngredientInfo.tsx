import type { MenuItemPublic } from "../../types/menu";

export default function IngredientInfo({ item }: { item: MenuItemPublic }) {
  return (
    <section className="catalog-ingredients" aria-label="Nguyên liệu">
      <h2>
        {item.ingredients_verified
          ? "Nguyên liệu của món"
          : "Nguyên liệu tham khảo"}
      </h2>
      <p>
        {item.ingredients.length
          ? item.ingredients.map((entry) => entry.name).join(", ")
          : "Quán chưa khai báo nguyên liệu thực tế."}
      </p>
      <p className="catalog-muted">
        {item.ingredients_verified
          ? "Danh sách nguyên liệu đã được xác nhận trên hệ thống."
          : "Danh sách nguyên liệu chưa được quán xác nhận."}
      </p>
      <p className="catalog-caution">
        Thông tin này không bảo đảm an toàn với dị ứng. Hãy hỏi trực tiếp quán
        về nguyên liệu và cách chế biến trước khi đặt.
      </p>
    </section>
  );
}
