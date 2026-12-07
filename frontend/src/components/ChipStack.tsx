import { splitIntoChips } from "../chips";

interface ChipStackProps {
  amount: number;
  compact?: boolean;
}

export function ChipStack({ amount, compact = false }: ChipStackProps) {
  const chips = splitIntoChips(amount);
  if (chips.length === 0) return <span className="chip-empty">No chips</span>;
  return (
    <div className={`chip-stack ${compact ? "chip-stack-compact" : ""}`} aria-label={`${amount} in chips`}>
      <div className="chips">
        {chips.slice(0, compact ? 4 : 8).map((chip, index) => (
          <span className={`chip chip-${chip}`} key={`${chip}-${index}`}>
            {chip}
          </span>
        ))}
        {chips.length > (compact ? 4 : 8) && (
          <span className="chip-overflow">+{chips.length - (compact ? 4 : 8)}</span>
        )}
      </div>
      <strong>{amount}</strong>
    </div>
  );
}
