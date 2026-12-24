export default function EmptyState({ title, body }: { title: string; body: string }) {
  return (
    <div className="card flex flex-col items-center gap-2 py-16 text-center">
      <span className="rounded-full bg-white/5 px-3 py-1 text-xs uppercase tracking-wide text-slate-400">
        Phase 1
      </span>
      <h2 className="text-lg font-medium text-slate-200">{title}</h2>
      <p className="max-w-md text-sm text-slate-400">{body}</p>
    </div>
  );
}
