import type { ReactNode } from "react";
import ModalDialog from "../storefront/ModalDialog";
import "./orderDialog.css";

export default function OrderConfirmDialog({
  title,
  children,
  keepLabel,
  confirmLabel,
  onCancel,
  onConfirm,
}: {
  title: string;
  children: ReactNode;
  keepLabel: string;
  confirmLabel: string;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  return (
    <ModalDialog
      className="vv-pop order-dialog"
      labelledBy="order-confirm-title"
      onClose={onCancel}
    >
      <div>
        <span className="eyebrow">XÁC NHẬN CỦA BẠN</span>
        <h2 id="order-confirm-title">{title}</h2>
        <p>{children}</p>
        <div className="order-dialog-actions">
          <button
            type="button"
            className="button secondary"
            autoFocus
            onClick={onCancel}
          >
            {keepLabel}
          </button>
          <button type="button" className="button" onClick={onConfirm}>
            {confirmLabel}
          </button>
        </div>
      </div>
    </ModalDialog>
  );
}
