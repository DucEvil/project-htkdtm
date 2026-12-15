import { useNotify } from "./useNotify";
import { useEffect, useState } from "react";
import { ApiError, errorMessage } from "../api/client";
import {
  authServerErrors,
  focusFirstError,
  type AuthErrors,
  type AuthFieldName,
} from "../utils/authValidation";

export function useAuthErrors(validation: AuthErrors, mode?: "profile") {
  const [touched, setTouched] = useState<
    Partial<Record<AuthFieldName, boolean>>
  >({});
  const [submitted, setSubmitted] = useState(false);
  const [server, setServer] = useState<AuthErrors>({});
  const notify = useNotify();
  const [focusTarget, setFocusTarget] = useState<{
    form: HTMLFormElement;
    fields: AuthErrors;
  } | null>(null);
  useEffect(() => {
    if (focusTarget) focusFirstError(focusTarget.form, focusTarget.fields);
  }, [focusTarget]);
  const errors = { ...server };
  for (const field of Object.keys(validation) as AuthFieldName[]) {
    if (submitted || touched[field]) errors[field] = validation[field];
  }
  function clear(field: AuthFieldName) {
    setServer((previous) => ({ ...previous, [field]: undefined }));
  }
  function check(form: HTMLFormElement) {
    setSubmitted(true);
    setServer({});
    if (!Object.keys(validation).length) return true;
    focusFirstError(form, validation);
    return false;
  }
  function fail(error: unknown, form: HTMLFormElement) {
    const fields = authServerErrors(error, mode === "profile");
    // Sai thông tin đăng nhập có thể do email hoặc mật khẩu.
    if (error instanceof ApiError && error.code === "INVALID_CREDENTIALS") {
      const message = "Email hoặc mật khẩu không đúng.";
      notify(message, "error");
      setFocusTarget({ form, fields: { password: message } });
      return;
    }
    setServer(fields);
    if (!Object.keys(fields).length) {
      notify(
        error instanceof ApiError && error.code === "AUTH_NOT_CONFIGURED"
          ? "Dịch vụ đăng nhập chưa sẵn sàng. Vui lòng thử lại sau."
          : errorMessage(error),
        "error",
      );
    }
    setFocusTarget({ form, fields });
  }
  return {
    errors,
    clear,
    check,
    fail,
    touch: (field: AuthFieldName) =>
      setTouched((previous) => ({ ...previous, [field]: true })),
  };
}
