import { redirect } from "next/navigation";
import { authHref } from "@/lib/auth-routes";

export default function RegisterPage() {
  redirect(authHref({ mode: "register" }));
}
