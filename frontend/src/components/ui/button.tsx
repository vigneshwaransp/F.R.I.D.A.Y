import * as React from "react"
import { cn } from "@/lib/utils"

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "default" | "outline" | "ghost" | "destructive"
  size?: "sm" | "md" | "icon"
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "default", size = "md", ...props }, ref) => {
    const variants: Record<string, string> = {
      default: "bg-white text-zinc-950 hover:bg-zinc-200 shadow-sm",
      outline: "border border-white/10 bg-white/5 text-zinc-200 hover:bg-white/10",
      ghost: "text-zinc-400 hover:text-white hover:bg-white/5",
      destructive: "border border-rose-500/40 bg-rose-500/15 text-rose-200 hover:bg-rose-500/25",
    }
    const sizes: Record<string, string> = {
      sm: "h-8 px-3 text-xs rounded-lg",
      md: "h-9 px-4 text-xs rounded-xl",
      icon: "h-9 w-9 rounded-xl flex items-center justify-center",
    }
    return (
      <button
        ref={ref}
        className={cn(
          "inline-flex items-center justify-center gap-1.5 font-medium transition-all disabled:opacity-40 disabled:pointer-events-none cursor-pointer",
          variants[variant],
          sizes[size],
          className,
        )}
        {...props}
      />
    )
  },
)
Button.displayName = "Button"
