import { redirect } from "next/navigation";
import { authHref } from "@/lib/auth-routes";

export default function ResetPage() {
  redirect(authHref({ mode: "reset" }));
}
