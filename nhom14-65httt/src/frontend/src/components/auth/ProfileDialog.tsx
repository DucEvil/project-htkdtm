import { useState } from "react";
import { updateProfile } from "../../api/auth";
import { useAuthErrors } from "../../hooks/useAuthErrors";
import { useNotify } from "../../hooks/useNotify";
import type { User } from "../../types/auth";
import { validateProfile } from "../../utils/authValidation";
import AccountDialog from "./AccountDialog";
import AuthField from "./AuthField";

export default function ProfileDialog({
  user,
  onClose,
}: {
  user: User;
  onClose: () => void;
}) {
  const [name, setName] = useState(user.full_name);
  const [email, setEmail] = useState(user.email);
  const [password, setPassword] = useState("");
  const changeName = name.trim() !== user.full_name;
  const changeEmail = email.trim().toLowerCase() !== user.email;
  const feedback = useAuthErrors(
    validateProfile(name, email, changeEmail ? password : undefined),
    "profile",
  );
  const notify = useNotify();

  async function save(form: HTMLFormElement) {
    if (!feedback.check(form)) return;
    try {
      await updateProfile({
        ...(changeName && { full_name: name.trim() }),
        ...(changeEmail && { email: email.trim(), current_password: password }),
      });
      onClose();
      notify("Đã cập nhật thông tin cá nhân.");
    } catch (error) {
      feedback.fail(error, form);
    }
  }

  return (
    <AccountDialog
      title="Chỉnh sửa thông tin"
      submitLabel="Lưu thay đổi"
      disabled={!changeName && !changeEmail}
      onClose={onClose}
      onSave={save}
    >
      <AuthField
        id="profile-name"
        name="full_name"
        icon="person"
        label="Họ và tên"
        autoComplete="name"
        required
        value={name}
        error={feedback.errors.full_name}
        onChange={(event) => {
          setName(event.target.value);
          feedback.clear("full_name");
        }}
        onBlur={() => feedback.touch("full_name")}
      />
      <AuthField
        id="profile-email"
        name="email"
        type="email"
        icon="mail"
        label="Email"
        autoComplete="username"
        required
        value={email}
        error={feedback.errors.email}
        onChange={(event) => {
          const next = event.target.value;
          setEmail(next);
          if (next.trim().toLowerCase() === user.email) setPassword("");
          feedback.clear("email");
          feedback.clear("password");
        }}
        onBlur={() => feedback.touch("email")}
      />
      {changeEmail && (
        <AuthField
          id="profile-password"
          name="password"
          icon="lock"
          passwordToggle
          label="Mật khẩu hiện tại"
          hint="Xác nhận mật khẩu để đổi email. Lần đăng nhập sau, bạn dùng email mới."
          autoComplete="current-password"
          required
          value={password}
          error={feedback.errors.password}
          onChange={(event) => {
            setPassword(event.target.value);
            feedback.clear("password");
          }}
          onBlur={() => feedback.touch("password")}
        />
      )}
    </AccountDialog>
  );
}
