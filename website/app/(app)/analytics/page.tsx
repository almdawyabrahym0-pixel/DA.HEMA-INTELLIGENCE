import EmptyState from "@/components/EmptyState";
import { currentLang } from "@/lib/session";
import { getDictionary } from "@/lib/i18n";

export default async function Page() {
  const t = getDictionary(await currentLang());
  return (
    <section className="flex flex-col gap-6">
      <h1 className="text-xl font-semibold text-white">t.nav.analytics</h1>
      <EmptyState title={t.emptyTitle} body={t.emptyBody} />
    </section>
  );
}
