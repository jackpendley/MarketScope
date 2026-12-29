import { redirect } from "next/navigation";
import { HOME } from "@/lib/navigation";

export default function Home() {
  redirect(HOME);
}
