import { Check, Info, TriangleAlert, X } from "lucide-react";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { useLocation } from "react-router-dom";
import { NotifyContext, type Tone } from "../../hooks/useNotify";
import "./feedback.css";

const icons = { success: Check, error: TriangleAlert, info: Info };

/** Thông tin cần giữ bên cạnh trường nhập hoặc kết quả của một món. */
export function Notice({
  tone,
  children,
  id,
  reveal,
}: {
  tone: Tone;
  children: ReactNode;
  id?: string;
  reveal?: boolean;
}) {
  const Icon = icons[tone];
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (reveal) ref.current?.scrollIntoView?.({ block: "nearest" });
  }, [reveal, children]);
  return (
    <div
      ref={ref}
      id={id}
      className="vv-notice"
      data-tone={tone}
      role={tone === "error" ? "alert" : "status"}
    >
      <Icon aria-hidden size={19} />
      <div>{children}</div>
    </div>
  );
}

type Toast = { id: number; message: string; tone: Tone; path: string };

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const sequence = useRef(0);
  const [toast, setToast] = useState<Toast | null>(null);
  const notify = useCallback(
    (message: string, tone: Tone = "success", destination = pathname) => {
      setToast({
        id: ++sequence.current,
        message,
        tone,
        path: destination.split(/[?#]/)[0],
      });
    },
    [pathname],
  );
  const dismiss = useCallback((id: number) => {
    setToast((current) => (current?.id === id ? null : current));
  }, []);
  useEffect(() => {
    setToast((current) => (current?.path === pathname ? current : null));
  }, [pathname]);
  return (
    <NotifyContext.Provider value={notify}>
      {children}
      {toast?.path === pathname && (
        <Snackbar key={toast.id} toast={toast} dismiss={dismiss} />
      )}
    </NotifyContext.Provider>
  );
}

function Snackbar({
  toast,
  dismiss,
}: {
  toast: Toast;
  dismiss: (id: number) => void;
}) {
  const { id, tone, message } = toast;
  const Icon = icons[tone];
  const duration = tone === "error" ? 7500 : 4000;
  const remaining = useRef(duration);
  const [host, setHost] = useState<HTMLElement | null>(null);
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [hidden, setHidden] = useState(document.hidden);
  const paused = hovered || focused || hidden;
  // Chọn nơi hiển thị sau khi React đã đóng các hộp thoại của thao tác vừa xong.
  // Giỏ nhanh còn mở nằm trên mọi z-index của trang.
  useLayoutEffect(() => {
    const dialog = document.querySelector<HTMLDialogElement>("dialog[open]");
    setHost(dialog ?? document.body);
    if (!dialog) return;
    const restore = () => {
      setHovered(false);
      setFocused(false);
      setHost(document.body);
    };
    dialog.addEventListener("close", restore);
    return () => dialog.removeEventListener("close", restore);
  }, []);
  useEffect(() => {
    const update = () => setHidden(document.hidden);
    document.addEventListener("visibilitychange", update);
    return () => document.removeEventListener("visibilitychange", update);
  }, []);
  useEffect(() => {
    if (paused) return;
    const start = Date.now();
    const timer = window.setTimeout(() => dismiss(id), remaining.current);
    return () => {
      window.clearTimeout(timer);
      remaining.current -= Date.now() - start;
    };
  }, [id, paused, dismiss]);

  if (!host) return null;
  return createPortal(
    <div
      className="vv-snackbar"
      data-tone={tone}
      onPointerEnter={(e) => {
        if (e.pointerType === "mouse") setHovered(true);
      }}
      onPointerLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
    >
      <span className="vv-snackbar-icon">
        <Icon size={19} strokeWidth={2.8} aria-hidden />
      </span>
      <span
        className="vv-snackbar-message"
        role={tone === "error" ? "alert" : "status"}
        aria-atomic="true"
      >
        {message}
      </span>
      <button
        type="button"
        aria-label="Đóng thông báo"
        className="vv-snackbar-close"
        onClick={() => dismiss(id)}
      >
        <X aria-hidden size={18} />
      </button>
      <span
        aria-hidden
        className="vv-snackbar-progress"
        style={{
          animationDuration: `${duration}ms`,
          animationPlayState: paused ? "paused" : "running",
        }}
      />
    </div>,
    host,
  );
}
