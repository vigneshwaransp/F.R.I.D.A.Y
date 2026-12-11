import * as React from "react"
import { cn } from "@/lib/utils"

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  tone?: "neutral" | "emerald" | "sky" | "amber" | "rose"
}

export const Badge: React.FC<BadgeProps> = ({ className, tone = "neutral", ...props }) => {
  const tones: Record<string, string> = {
    neutral: "bg-white/[0.06] border-white/10 text-zinc-300",
    emerald: "bg-emerald-500/10 border-emerald-500/25 text-emerald-300",
    sky: "bg-sky-500/10 border-sky-500/25 text-sky-300",
    amber: "bg-amber-500/10 border-amber-500/25 text-amber-300",
    rose: "bg-rose-500/10 border-rose-500/25 text-rose-300",
  }
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-[11px] font-medium whitespace-nowrap",
        tones[tone],
        className,
      )}
      {...props}
    />
  )
}
