import { redirect } from "next/navigation";

// Learner stories will be published only once real, consented stories exist; until then the
// old placeholder page sends visitors to the journey description instead.
export default function SuccessStoriesPage() {
  redirect("/how-it-works");
}
