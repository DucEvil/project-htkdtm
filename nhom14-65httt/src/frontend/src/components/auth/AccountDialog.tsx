import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { LoaderCircle, X } from "lucide-react";
import ModalDialog from "../storefront/ModalDialog";
import "./accountDialog.css";

export default function AccountDialog({
  title,
  children,
  submitLabel,
  disabled,
  onClose,
  onSave,
}: {
  title: string;
  children: ReactNode;
  submitLabel: string;
  disabled: boolean;
  onClose: () => void;
  onSave: (form: HTMLFormElement) => Promise<void>;
}) {
  const [saving, setSaving] = useState(false);
  const inFlight = useRef(false);
  const formRef = useRef<HTMLFormElement>(null);

  useEffect(() => {
    // Chờ hộp thoại mở rồi mới chuyển tiêu điểm vào trường đầu tiên.
    formRef.current?.querySelector<HTMLElement>("input, select")?.focus();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled || inFlight.current) return;
    inFlight.current = true;
    setSaving(true);
    try {
      await onSave(event.currentTarget);
    } finally {
      inFlight.current = false;
      setSaving(false);
    }
  }

  return (
    <ModalDialog
      className="account-dialog vv-pop"
      labelledBy="account-dialog-title"
      onClose={() => {
        if (!inFlight.current) onClose();
      }}
    >
      <form ref={formRef} noValidate onSubmit={submit} aria-busy={saving}>
        <fieldset disabled={saving}>
          <div className="account-dialog-heading">
            <h2 id="account-dialog-title">{title}</h2>
            <button
              type="button"
              className="auth-icon-button"
              onClick={onClose}
              aria-label="Đóng hộp thoại"
            >
              <X size={20} aria-hidden />
            </button>
          </div>
          {children}
          <div className="account-dialog-actions">
            <button
              type="button"
              className="button secondary"
              onClick={onClose}
            >
              Hủy
            </button>
            <button
              type="submit"
              className="button"
              disabled={disabled || saving}
            >
              {saving ? (
                <>
                  <LoaderCircle
                    size={18}
                    className="animate-spin"
                    aria-hidden
                  />{" "}
                  Đang lưu…
                </>
              ) : (
                submitLabel
              )}
            </button>
          </div>
        </fieldset>
      </form>
    </ModalDialog>
  );
}
