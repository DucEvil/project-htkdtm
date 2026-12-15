import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  Camera,
  Check,
  ImagePlus,
  MessageSquareText,
  Sparkles,
  X,
} from "lucide-react";
import {
  analyzeIngredients,
  getAssistantStatus,
  type IngredientDraft,
} from "../../api/recipes";
import { ApiError, errorMessage } from "../../api/client";
import { useAuth } from "../../hooks/useAuth";
import { usePublicData } from "../../hooks/usePublicData";
import { Notice } from "../common/Feedback";
import ModalDialog from "../storefront/ModalDialog";
import "./ingredientAssistant.css";

type Mode = "image" | "text";
type ApplyDraft = (
  ingredients: string[],
  minutes: number | null,
) => string | undefined;

export default function IngredientAssistant({
  disabled,
  onApply,
}: {
  disabled: boolean;
  onApply: ApplyDraft;
}) {
  const [mode, setMode] = useState<Mode | null>(null);
  const { user, status } = useAuth();
  const close = () => setMode(null);
  return (
    <>
      <div className="cook-tools">
        <button
          type="button"
          disabled={disabled}
          onClick={() => setMode("image")}
          aria-haspopup="dialog"
        >
          <Camera size={18} aria-hidden />
          Nhận diện ảnh
        </button>
        <button
          type="button"
          disabled={disabled}
          onClick={() => setMode("text")}
          aria-haspopup="dialog"
        >
          <MessageSquareText size={18} aria-hidden />
          Nhập mô tả
        </button>
      </div>
      {mode && (
        <ModalDialog
          className="cook-dialog recipe-ai"
          labelledBy="recipe-ai-title"
          onClose={close}
        >
          <article>
            <header>
              <div>
                <span className="recipe-ai-kicker">
                  <Sparkles size={15} aria-hidden /> Trợ lý Gemini
                </span>
                <h2 id="recipe-ai-title">
                  {mode === "image"
                    ? "Nhận diện nguyên liệu"
                    : "Bạn đang có gì trong bếp?"}
                </h2>
              </div>
              <button type="button" aria-label="Đóng trợ lý" onClick={close}>
                <X aria-hidden />
              </button>
            </header>
            <div className="recipe-ai-body">
              {status === "loading" ? (
                <p role="status">Đang kiểm tra tài khoản…</p>
              ) : !user ? (
                <>
                  <p>
                    Đăng nhập để{" "}
                    {mode === "image"
                      ? "nhận diện nguyên liệu từ ảnh"
                      : "phân tích mô tả và thời gian nấu"}
                    . Bạn vẫn có thể tự nhập nguyên liệu khi chưa đăng nhập.
                  </p>
                  <Link
                    className="button"
                    to="/login"
                    state={{ returnTo: "/recipes" }}
                  >
                    Đăng nhập để dùng trợ lý
                  </Link>
                </>
              ) : (
                <AssistantForm
                  key={user.id}
                  mode={mode}
                  onApply={onApply}
                  onClose={close}
                />
              )}
              <button type="button" className="recipe-ai-link" onClick={close}>
                Quay lại nhập thủ công
              </button>
            </div>
          </article>
        </ModalDialog>
      )}
    </>
  );
}

function PhotoPicker({
  photo,
  onChange,
}: {
  photo: File | null;
  onChange: (file: File) => void;
}) {
  const [preview, setPreview] = useState("");
  useEffect(() => {
    if (!photo) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(photo);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [photo]);
  return (
    <label className="recipe-photo-picker">
      {preview ? (
        <img src={preview} alt="Ảnh nguyên liệu đã chọn" />
      ) : (
        <ImagePlus size={32} aria-hidden />
      )}
      <strong>{photo ? "Chọn ảnh khác" : "Chụp hoặc chọn ảnh"}</strong>
      <span>JPEG, PNG hoặc WebP · Tối đa 5 MB</span>
      <input
        type="file"
        aria-label="Chọn ảnh nguyên liệu"
        accept="image/jpeg,image/png,image/webp"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) onChange(file);
          event.target.value = "";
        }}
      />
    </label>
  );
}

function AssistantForm({
  mode,
  onApply,
  onClose,
}: {
  mode: Mode;
  onApply: ApplyDraft;
  onClose: () => void;
}) {
  const {
    data,
    loading,
    error: statusError,
    retry,
  } = usePublicData(getAssistantStatus);
  const [photo, setPhoto] = useState<File | null>(null);
  const [text, setText] = useState("");
  const [draft, setDraft] = useState<IngredientDraft | null>(null);
  const [names, setNames] = useState("");
  const [minutes, setMinutes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef<AbortController | null>(null);
  const photoMode = mode === "image";
  const review = useRef<HTMLTextAreaElement>(null);
  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => {
    if (draft) review.current?.focus();
  }, [draft]);

  function choose(file: File) {
    setPhoto(null);
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      setError("Hãy chọn ảnh JPEG, PNG hoặc WebP.");
      return;
    }
    if (!file.size || file.size > 5 * 1024 * 1024) {
      setError("Tệp ảnh phải có nội dung và không vượt quá 5 MB.");
      return;
    }
    setPhoto(file);
    setError("");
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pending.current) return;
    if (draft) {
      const items = names
        .split(/[,;\n]+/)
        .map((v) => v.trim())
        .filter(Boolean);
      if (!items.length) {
        setError("Hãy giữ lại ít nhất một nguyên liệu.");
        return;
      }
      const problem = onApply(items, minutes ? Number(minutes) : null);
      if (problem) setError(problem);
      else onClose();
      return;
    }
    const value = photoMode ? photo : text.trim();
    if (!value) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError("");
    try {
      const result = await analyzeIngredients(value, controller.signal);
      if (controller.signal.aborted) return;
      if (!result.ingredients.length) {
        setError(
          "Chưa nhận ra nguyên liệu nào. Hãy thử lại với ảnh rõ hơn hoặc mô tả cụ thể hơn.",
        );
        retry();
        return;
      }
      setNames(result.ingredients.join(", "));
      setMinutes(result.max_minutes?.toString() ?? "");
      setDraft(result);
    } catch (err) {
      if (controller.signal.aborted) return;
      if (err instanceof ApiError && err.code === "AI_DAILY_LIMIT") {
        // Một tab khác có thể đã dùng lượt cuối trong lúc chọn ảnh.
        retry();
      } else {
        setError(errorMessage(err));
      }
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  if (loading) return <p role="status">Đang kiểm tra lượt còn lại…</p>;
  if (statusError || !data)
    return (
      <>
        <Notice tone="error">{errorMessage(statusError)}</Notice>
        <button type="button" onClick={retry}>
          Thử lại
        </button>
      </>
    );
  if (!data.configured)
    return (
      <Notice tone="info">
        Trợ lý chưa được cấu hình. Bạn vẫn có thể nhập nguyên liệu thủ công.
      </Notice>
    );
  const remaining =
    draft?.remaining ??
    (photoMode ? data.images_remaining : data.texts_remaining);
  return (
    <form onSubmit={submit} aria-busy={busy}>
      <fieldset disabled={busy}>
        {draft ? (
          <>
            <label htmlFor="ai-review">Kiểm tra nguyên liệu</label>
            <p>
              Gemini có thể nhận nhầm. Sửa danh sách trước khi thêm vào các
              nguyên liệu đã chọn.
            </p>
            <textarea
              ref={review}
              id="ai-review"
              value={names}
              rows={3}
              maxLength={2490}
              onChange={(e) => {
                setNames(e.target.value);
                setError("");
              }}
            />
            <small>Ngăn cách từng loại bằng dấu phẩy.</small>
            {!photoMode && (
              <div className="recipe-time">
                <label htmlFor="ai-minutes">Thời gian nấu tối đa (phút)</label>
                <input
                  type="number"
                  min={1}
                  max={240}
                  id="ai-minutes"
                  placeholder="Giữ nguyên"
                  value={minutes}
                  onChange={(e) => setMinutes(e.target.value)}
                />
              </div>
            )}
          </>
        ) : remaining === 0 ? (
          <Notice tone="info">
            Hôm nay bạn đã hết lượt{" "}
            {photoMode ? "nhận diện ảnh" : "phân tích mô tả"}. Lượt mới được cấp
            lúc 0 giờ Việt Nam.
          </Notice>
        ) : (
          <>
            {photoMode ? (
              <>
                <p>
                  Chụp rõ các nguyên liệu, đủ sáng và tránh để chúng che nhau.
                </p>
                <PhotoPicker photo={photo} onChange={choose} />
              </>
            ) : (
              <>
                <label htmlFor="ai-description">
                  Mô tả nguyên liệu và thời gian nấu
                </label>
                <textarea
                  id="ai-description"
                  placeholder="Tôi còn 3 quả trứng và 2 quả cà chua, muốn nấu trong 25 phút."
                  rows={4}
                  maxLength={500}
                  value={text}
                  onChange={(e) => {
                    setText(e.target.value);
                    setError("");
                  }}
                />
                <small>
                  {text.length}/500 ký tự · Chỉ lọc theo nguyên liệu đang có và
                  thời gian.
                </small>
              </>
            )}
            <p className="recipe-ai-note">
              Khi bấm phân tích, {photoMode ? "ảnh" : "mô tả"} sẽ được gửi tới
              Google Gemini. Hãy tránh gửi thông tin cá nhân.
            </p>
          </>
        )}
        {error && (
          <Notice tone="error" reveal>
            {error}
          </Notice>
        )}
        <small className="recipe-ai-remaining">
          Còn {remaining} lượt {photoMode ? "nhận diện ảnh" : "phân tích mô tả"}{" "}
          hôm nay
        </small>
        {(draft || remaining > 0) && (
          <button
            className="button"
            type="submit"
            disabled={!draft && !(photoMode ? photo : text.trim())}
          >
            {draft ? (
              <Check size={18} aria-hidden />
            ) : (
              <Sparkles size={18} aria-hidden />
            )}
            {draft
              ? "Áp dụng nguyên liệu"
              : busy
                ? "Đang phân tích…"
                : photoMode
                  ? "Phân tích ảnh"
                  : "Phân tích mô tả"}
          </button>
        )}
        {draft && remaining > 0 && (
          <button
            type="button"
            className="recipe-ai-link"
            onClick={() => {
              setDraft(null);
              setError("");
              retry();
            }}
          >
            Sửa {photoMode ? "ảnh đầu vào" : "mô tả"}
          </button>
        )}
      </fieldset>
    </form>
  );
}
