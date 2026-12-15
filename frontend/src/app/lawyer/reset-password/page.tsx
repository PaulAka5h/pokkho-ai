import Link from "next/link";
import { AuthLayout } from "@/components/AuthLayout";
import { ResetPasswordForm } from "@/components/ResetPasswordForm";
import { dictionaries } from "@/lib/i18n";
import { getLanguage } from "@/lib/language";

export default async function ResetPasswordPage() {
  const language = await getLanguage();
  const copy = dictionaries[language].resetPassword;
  const lawyer = dictionaries[language].lawyer;

  return (
    <AuthLayout type="lawyer" language={language} switcher={<Link href="/lawyer/login">{dictionaries[language].forgotPassword.back}</Link>}>
      <span className="eyebrow">{copy.eyebrow}</span>
      <h2>{copy.title}</h2>
      <p className="form-intro">{copy.intro}</p>
      <ResetPasswordForm
        copy={copy}
        showPassword={lawyer.showPassword}
        hidePassword={lawyer.hidePassword}
      />
    </AuthLayout>
  );
}
