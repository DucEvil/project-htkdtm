import { Notice } from "../../components/common/Feedback";
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { getMenuImageConfig, uploadMenuImage } from "../../api/vendor";
import { errorMessage } from "../../api/client";
import { dishImageUrl } from "../../utils/dishImage";
import "./menuImageUpload.css";

const MAX_BYTES = 5 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png", "image/webp"];

export default function MenuImageUpload({
  disabled,
  onUpload,
  onPendingChange,
}: {
  disabled: boolean;
  onUpload: (url: string) => void;
  onPendingChange: (pending: boolean) => void;
}) {
  const [configured, setConfigured] = useState(false);
  const [checking, setChecking] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const objectUrl = useRef("");
  const active = useRef(false);
  const lock = useRef(false);
  const controller = useRef<AbortController | null>(null);

  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      controller.current?.abort();
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
      onPendingChange(false);
    };
  }, [onPendingChange]);
  useEffect(() => {
    let current = true;
    setChecking(true);
    void getMenuImageConfig()
      .then((value) => {
        if (!current) return;
        setConfigured(value?.configured === true);
        if (!value?.configured)
          setMessage(
            "Chức năng tải ảnh chưa được bật. Bạn có thể giữ ảnh hiện tại hoặc nhập liên kết HTTPS.",
          );
        else setMessage("");
      })
      .catch((error) => {
        if (current) {
          setConfigured(false);
          setMessage(errorMessage(error));
        }
      })
      .finally(() => {
        if (current) setChecking(false);
      });
    return () => {
      current = false;
    };
  }, [attempt]);

  function clearSelection() {
    if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
    objectUrl.current = "";
    setPreview("");
    setFile(null);
    if (input.current) input.current.value = "";
    onPendingChange(false);
  }
  function choose(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0];
    if (!selected || lock.current) return;
    clearSelection();
    setError("");
    setMessage("");
    if (
      !TYPES.includes(selected.type) ||
      !selected.size ||
      selected.size > MAX_BYTES
    ) {
      setError("Chọn ảnh JPEG, PNG hoặc WebP, dung lượng tối đa 5 MB.");
      return;
    }
    objectUrl.current = URL.createObjectURL(selected);
    setPreview(objectUrl.current);
    setFile(selected);
    onPendingChange(true);
  }
  async function upload() {
    if (!file || lock.current || !configured || disabled) return;
    lock.current = true;
    setUploading(true);
    setError("");
    setMessage("");
    controller.current = new AbortController();
    try {
      const result = await uploadMenuImage(file, controller.current.signal);
      if (!active.current) return;
      if (
        !result?.public_id ||
        !result.image_url?.startsWith("https://res.cloudinary.com/") ||
        !dishImageUrl(result.image_url)
      )
        throw new Error("Invalid upload response");
      onUpload(result.image_url);
      clearSelection();
      setMessage("Đã tải ảnh lên Cloudinary. Bấm lưu món để áp dụng ảnh này.");
    } catch (error) {
      if (active.current) setError(errorMessage(error));
    } finally {
      lock.current = false;
      if (active.current) setUploading(false);
    }
  }
  return (
    <section
      className="menu-image-upload"
      aria-labelledby="menu-image-upload-title"
      aria-busy={uploading}
    >
      <h3 id="menu-image-upload-title">Chọn ảnh món từ máy</h3>
      <p id="menu-image-file-hint">
        JPEG, PNG hoặc WebP, tối đa 5 MB. Ảnh sẽ được lưu trên Cloudinary sau
        khi bạn bấm tải lên.
      </p>
      <label htmlFor="menu-image-file">Ảnh món ăn</label>
      <div
        className="menu-file-control"
        aria-disabled={disabled || uploading || checking || !configured}
      >
        <span className="menu-file-button" aria-hidden="true">
          Chọn ảnh từ máy
        </span>
        <span className="menu-file-name" aria-hidden="true">
          {file?.name ?? "Chưa chọn ảnh"}
        </span>
        <input
          ref={input}
          id="menu-image-file"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          disabled={disabled || uploading || checking || !configured}
          onChange={choose}
          aria-describedby="menu-image-file-hint"
          aria-invalid={Boolean(error)}
        />
      </div>
      {preview && (
        <div className="menu-upload-preview">
          <img src={preview} alt="Ảnh đang chọn, chưa lưu vào món" />
          <p>{file?.name} · Chưa lưu vào món</p>
        </div>
      )}
      {file && (
        <div className="menu-upload-actions">
          <button
            type="button"
            className="button"
            disabled={disabled || uploading || !configured}
            onClick={() => void upload()}
          >
            {uploading ? "Đang tải ảnh…" : "Tải ảnh lên Cloudinary"}
          </button>
          <button
            type="button"
            className="button secondary"
            disabled={disabled || uploading}
            onClick={() => {
              clearSelection();
              setError("");
            }}
          >
            Bỏ ảnh đang chọn
          </button>
        </div>
      )}
      {file && (
        <p>Hãy tải ảnh đã chọn lên hoặc bỏ lựa chọn trước khi lưu món.</p>
      )}
      {checking && <p role="status">Đang kiểm tra chức năng tải ảnh…</p>}
      {message && (
        <Notice tone={configured ? "success" : "info"}>{message}</Notice>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      {!checking && !configured && (
        <button
          type="button"
          className="button secondary"
          disabled={disabled}
          onClick={() => setAttempt((value) => value + 1)}
        >
          Kiểm tra lại chức năng tải ảnh
        </button>
      )}
    </section>
  );
}
