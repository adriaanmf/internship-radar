interface MatchBadgeProps {
  score: number;
}

export function MatchBadge({ score }: MatchBadgeProps) {
  const rounded = Math.round(score);
  let colorClass = "bg-rose-500/15 text-rose-300 ring-rose-500/30";
  if (rounded >= 80) {
    colorClass = "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30";
  } else if (rounded >= 55) {
    colorClass = "bg-amber-500/15 text-amber-300 ring-amber-500/30";
  }

  return (
    <span
      className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold ring-1 ${colorClass}`}
    >
      {rounded}% Match
    </span>
  );
}
