import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ArrowRight,
  ChefHat,
  Check,
  Clock3,
  CookingPot,
  Plus,
  Search,
  ShoppingBasket,
  Users,
  X,
} from "lucide-react";
import { errorMessage } from "../../api/client";
import {
  suggestRecipes,
  type Recipe,
  type RecipeResults,
} from "../../api/recipes";
import { Notice } from "../../components/common/Feedback";
import NearbyDishes from "../../components/recipes/NearbyDishes";
import IngredientAssistant from "../../components/recipes/IngredientAssistant";
import { useNotify } from "../../hooks/useNotify";
import ModalDialog from "../../components/storefront/ModalDialog";
import "./recipes.css";

const common = [
  "Trứng",
  "Cà chua",
  "Thịt bò",
  "Cơm",
  "Đậu phụ",
  "Thịt gà",
  "Tôm",
  "Hành lá",
];
const ideas = [
  { image: "rice", items: ["Cơm", "Trứng", "Cà rốt", "Hành lá"] },
  { image: "bun", items: ["Bún", "Thịt bò", "Hành tây"] },
  { image: "hotpot", items: ["Đậu phụ", "Cà chua", "Nấm rơm"] },
];

function illustration(recipe: Recipe) {
  const dish = recipe.name.toLowerCase();
  if (/canh|lẩu|súp|cháo/.test(dish)) return "hotpot";
  if (/bún|phở|miến|mì |hủ tiếu/.test(dish)) return "bun";
  if (/nước ép|sinh tố|sữa |trà |nước uống/.test(dish)) return "drinks";
  if (/gỏi cuốn|bánh tráng/.test(dish)) return "ricepaper";
  if (/cá |mực/.test(dish)) return "fish";
  if (/gà rán|hàn quốc/.test(dish)) return "korean";
  // Các ô trong ảnh minh họa 3 × 3 được đánh số từ trái sang phải.
  if (/cơm (chiên|rang)|cơm trứng/.test(dish)) return 6;
  if (/đậu (hũ|phụ)|tàu hũ/.test(dish)) return 3;
  if (/trứng/.test(dish)) {
    if (dish.includes("cuộn")) return 2;
    if (dish.includes("cà chua")) return recipe.food_id % 2;
    return 1;
  }
  if (/bò|bê /.test(dish)) return 4;
  if (/gà|vịt/.test(dish)) return 5;
  if (/tôm/.test(dish)) return 7;
  if (/chay|rau |nấm |cải |xào|salad|củ quả/.test(dish)) return 8;
  if (/bánh|cuốn|chả giò/.test(dish)) return "snacks";
  return "rice";
}

function RecipePhoto({
  recipe,
  showMatch = false,
}: {
  recipe: Recipe;
  showMatch?: boolean;
}) {
  const photo = illustration(recipe);
  return (
    <span className="cook-photo">
      {typeof photo === "number" ? (
        <i
          aria-hidden
          style={{
            backgroundPosition: `${(photo % 3) * 50}% ${Math.floor(photo / 3) * 50}%`,
          }}
        />
      ) : (
        <img
          loading="lazy"
          alt=""
          src={`/images/dishes/${photo}-illustration.jpg`}
        />
      )}
      <span>Ảnh minh họa</span>
      {showMatch && <strong>Khớp {Math.round(recipe.coverage * 100)}%</strong>}
    </span>
  );
}

function RecipeMeta({ recipe }: { recipe: Recipe }) {
  return (
    <span className="cook-meta">
      <Clock3 size={16} aria-hidden />
      {recipe.minutes} phút
      <Users size={16} aria-hidden />
      {recipe.servings} người
    </span>
  );
}

function RecipeDetails({
  recipe,
  onClose,
}: {
  recipe: Recipe;
  onClose: () => void;
}) {
  return (
    <ModalDialog
      className="cook-dialog"
      labelledBy="cook-name"
      onClose={onClose}
    >
      <article>
        <header>
          <div>
            <h2 id="cook-name">{recipe.name}</h2>
            <RecipeMeta recipe={recipe} />
          </div>
          <button type="button" aria-label="Đóng công thức" onClick={onClose}>
            <X aria-hidden />
          </button>
        </header>
        <div className="cook-body">
          <RecipePhoto recipe={recipe} />
          <p className="cook-have">
            <Check size={18} aria-hidden /> Khớp với {recipe.matched.join(", ")}
          </p>
          {recipe.missing.length > 0 && (
            <p>
              <strong>Cần thêm</strong> · {recipe.missing.join(", ")}
            </p>
          )}
          <h3>Nguyên liệu và định lượng</h3>
          <ul>
            {recipe.ingredients.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
          <h3>Cách chế biến</h3>
          <ol>
            {recipe.steps.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ol>
          <p className="cook-source">
            Nguồn ViFoodRec · Mã {recipe.food_id}. Công thức có thể thiếu gia vị
            hoặc định lượng. Hãy kiểm tra lại nguyên liệu, đặc biệt nếu bạn có
            dị ứng.
          </p>
          <NearbyDishes name={recipe.name} />
        </div>
      </article>
    </ModalDialog>
  );
}

function ingredientKey(value: string) {
  return value.normalize("NFC").trim().toLowerCase().replace(/\s+/g, " ");
}

export default function RecipesPage() {
  const notify = useNotify();
  const [chosen, setChosen] = useState<string[]>([]);
  const [text, setText] = useState("");
  const [minutes, setMinutes] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<RecipeResults | null>(null);
  const [detail, setDetail] = useState<Recipe | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => {
    if (result) {
      heading.current?.focus({ preventScroll: true });
      heading.current?.scrollIntoView?.({ block: "start" });
    }
  }, [result]);

  function resetResult() {
    setResult(null);
    setError("");
  }

  function collect(extra: string[] = []) {
    const parts = text
      .split(/[,;\n]+/)
      .map((s) => s.trim())
      .filter(Boolean);
    const all = new Map<string, string>();
    for (const item of [...chosen, ...parts, ...extra]) {
      if (item.length > 80 || !/\p{L}/u.test(item)) {
        return "Mỗi nguyên liệu cần có tên và dài tối đa 80 ký tự.";
      }
      all.set(ingredientKey(item), item);
    }
    if (!all.size || all.size > 30) {
      return "Hãy chọn từ 1 đến 30 nguyên liệu.";
    }
    const items = [...all.values()];
    setText("");
    setChosen(items);
    resetResult();
    return items;
  }

  function applyDraft(items: string[], maxMinutes: number | null) {
    const collected = collect(items);
    if (typeof collected === "string") return collected;
    if (maxMinutes !== null) setMinutes(String(maxMinutes));
    notify("Đã cập nhật nguyên liệu. Chọn “Gợi ý món ăn” để tìm công thức.");
  }

  function collectManual() {
    const items = collect();
    if (typeof items !== "string") return items;
    setError(items);
    input.current?.focus();
  }

  function toggle(item: string) {
    const selected = chosen.some(
      (v) => ingredientKey(v) === ingredientKey(item),
    );
    if (!selected && chosen.length >= 30) {
      setError("Bạn có thể chọn tối đa 30 nguyên liệu.");
      return;
    }
    setChosen(
      selected
        ? chosen.filter((v) => ingredientKey(v) !== ingredientKey(item))
        : [...chosen, item],
    );
    resetResult();
  }

  async function find(items: string[]) {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setLoading(true);
    resetResult();
    try {
      const next = await suggestRecipes(
        items,
        minutes ? Number(minutes) : undefined,
        controller.signal,
      );
      if (!controller.signal.aborted) setResult(next);
    } catch (err) {
      if (!controller.signal.aborted) setError(errorMessage(err));
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const items = collectManual();
    if (items) void find(items);
  }

  return (
    <section className="cook-page" aria-labelledby="cook-title">
      <div className="cook-hero">
        <div>
          <span className="eyebrow">
            <ChefHat size={18} aria-hidden /> BẾP VỊ VIỆT
          </span>
          <h1 id="cook-title">Hôm nay nấu gì?</h1>
          <p>
            Chọn những gì bạn đang có trong bếp. Vị Việt sẽ gợi ý món và cho
            biết bạn cần thêm gì.
          </p>
        </div>
        <img src="/images/dishes/hotpot-illustration.jpg" alt="" />
      </div>
      <div className="cook-form">
        <div className="cook-methods">
          <div className="cook-label">
            <label htmlFor="cook-input">
              <ShoppingBasket size={21} aria-hidden /> Nguyên liệu của bạn
            </label>
            {!!(chosen.length || text) && (
              <button
                type="button"
                disabled={loading}
                onClick={() => {
                  setText("");
                  setChosen([]);
                  setMinutes("");
                  resetResult();
                  input.current?.focus();
                }}
              >
                Xóa hết
              </button>
            )}
          </div>
          <IngredientAssistant disabled={loading} onApply={applyDraft} />
        </div>
        <form onSubmit={submit}>
          <fieldset disabled={loading}>
            {chosen.length > 0 && (
              <div className="cook-chips chosen">
                {chosen.map((item) => (
                  <button
                    type="button"
                    key={item}
                    onClick={() => toggle(item)}
                    aria-label={`Bỏ ${item}`}
                  >
                    {item} <X size={16} aria-hidden />
                  </button>
                ))}
              </div>
            )}
            <div className="cook-controls">
              <div className="cook-input">
                <input
                  ref={input}
                  id="cook-input"
                  placeholder="VD. Trứng, cà chua, hành lá"
                  value={text}
                  maxLength={2430}
                  onChange={(e) => {
                    setText(e.target.value);
                    resetResult();
                  }}
                  aria-describedby="cook-tip"
                />
                <button
                  type="button"
                  aria-label="Thêm nguyên liệu"
                  disabled={!text.trim()}
                  onClick={() => {
                    collectManual();
                    input.current?.focus();
                  }}
                >
                  <Plus size={20} aria-hidden />
                </button>
              </div>
              <select
                value={minutes}
                aria-label="Thời gian nấu tối đa"
                onChange={(e) => {
                  setMinutes(e.target.value);
                  resetResult();
                }}
              >
                <option value="">Mọi thời gian</option>
                {Array.from(new Set([20, 30, 45, Number(minutes)]))
                  .filter(Boolean)
                  .sort((a, b) => a - b)
                  .map((n) => (
                    <option key={n} value={n}>
                      Tối đa {n} phút
                    </option>
                  ))}
              </select>
              <button className="button" type="submit">
                <Search size={19} aria-hidden />
                {loading ? "Đang tìm…" : "Gợi ý món ăn"}
              </button>
            </div>
            <p id="cook-tip">
              Nhập nhiều nguyên liệu cách nhau bằng dấu phẩy hoặc chọn nhanh bên
              dưới.
            </p>
            <div className="cook-chips">
              {common
                .filter(
                  (item) =>
                    !chosen.some(
                      (v) => ingredientKey(v) === ingredientKey(item),
                    ),
                )
                .map((item) => (
                  <button type="button" key={item} onClick={() => toggle(item)}>
                    <Plus size={15} aria-hidden />
                    {item}
                  </button>
                ))}
            </div>
            {error && <Notice tone="error">{error}</Notice>}
          </fieldset>
        </form>
      </div>

      {!result && !loading && (
        <section className="cook-section">
          <h2>Thử một nhóm nguyên liệu</h2>
          <div className="cook-grid">
            {ideas.map(({ items, image }) => (
              <button
                type="button"
                key={image}
                className="cook-idea"
                onClick={() => {
                  setChosen(items);
                  setText("");
                  void find(items);
                }}
              >
                <img alt="" src={`/images/dishes/${image}-illustration.jpg`} />
                <span>{items.join(", ")}</span>
                <ArrowRight aria-hidden size={19} />
              </button>
            ))}
          </div>
        </section>
      )}
      {result && (
        <section className="cook-section">
          <h2 tabIndex={-1} ref={heading}>
            {result.suggestions.length
              ? "Món bạn có thể thử"
              : "Chưa có món phù hợp"}
          </h2>
          {!result.catalog_size ? (
            <Notice tone="info">
              Thư viện công thức đang trống. Hãy thử lại sau khi quản trị viên
              cập nhật dữ liệu.
            </Notice>
          ) : !result.suggestions.length ? (
            <Notice tone="info">
              Hãy kiểm tra tên nguyên liệu, thêm nguyên liệu khác hoặc tăng thời
              gian nấu.
            </Notice>
          ) : (
            <>
              <p>
                Tỷ lệ khớp tính theo số loại nguyên liệu trong danh sách của
                công thức, chưa xét định lượng. Hãy kiểm tra các bước nấu và
                nguyên liệu cần tránh.
              </p>
              <div className="cook-grid">
                {result.suggestions.map((recipe) => (
                  <button
                    type="button"
                    className="cook-card"
                    key={recipe.food_id}
                    onClick={() => setDetail(recipe)}
                  >
                    <RecipePhoto recipe={recipe} showMatch />
                    <span className="cook-content">
                      <strong>{recipe.name}</strong>
                      <RecipeMeta recipe={recipe} />
                      <span className="cook-have">
                        Đã có {recipe.matched.length}/
                        {recipe.matched.length + recipe.missing.length} loại
                      </span>
                      <span className="cook-missing">
                        {recipe.missing.length
                          ? `Cần thêm · ${recipe.missing.slice(0, 3).join(", ")}${recipe.missing.length > 3 ? "…" : ""}`
                          : "Khớp đủ danh sách nguyên liệu"}
                      </span>
                      <span className="cook-link">
                        <CookingPot size={18} aria-hidden /> Xem công thức{" "}
                        <ArrowRight size={17} aria-hidden />
                      </span>
                    </span>
                  </button>
                ))}
              </div>
            </>
          )}
        </section>
      )}
      {detail && (
        <RecipeDetails recipe={detail} onClose={() => setDetail(null)} />
      )}
    </section>
  );
}
