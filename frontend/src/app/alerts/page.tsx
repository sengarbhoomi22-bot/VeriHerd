import { redirect } from "next/navigation";

export default function AlertsRedirectPage() {
  redirect("/recovery?tab=reminders");
}
