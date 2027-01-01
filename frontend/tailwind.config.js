/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        border: "hsl(var(--shadcn-border))",
        input: "hsl(var(--shadcn-input))",
        ring: "hsl(var(--shadcn-ring))",
        background: "hsl(var(--shadcn-background))",
        foreground: "hsl(var(--shadcn-foreground))",
        primary: { DEFAULT: "hsl(var(--shadcn-primary))", foreground: "hsl(var(--shadcn-primary-foreground))" },
        secondary: { DEFAULT: "hsl(var(--shadcn-secondary))", foreground: "hsl(var(--shadcn-secondary-foreground))" },
        destructive: { DEFAULT: "hsl(var(--shadcn-destructive))", foreground: "hsl(var(--shadcn-destructive-foreground))" },
        muted: { DEFAULT: "hsl(var(--shadcn-muted))", foreground: "hsl(var(--shadcn-muted-foreground))" },
        accent: { DEFAULT: "hsl(var(--shadcn-accent))", foreground: "hsl(var(--shadcn-accent-foreground))" },
        popover: { DEFAULT: "hsl(var(--shadcn-popover))", foreground: "hsl(var(--shadcn-popover-foreground))" },
        card: { DEFAULT: "hsl(var(--shadcn-card))", foreground: "hsl(var(--shadcn-card-foreground))" },
        chart: {
          1: "hsl(var(--shadcn-chart-1))",
          2: "hsl(var(--shadcn-chart-2))",
          3: "hsl(var(--shadcn-chart-3))",
          4: "hsl(var(--shadcn-chart-4))",
          5: "hsl(var(--shadcn-chart-5))",
        },
        canvas: "var(--bg)",
        panel: "var(--surface)",
        panel2: "var(--surface-2)",
        panel3: "var(--surface-3)",
        hairline: { DEFAULT: "var(--border)", strong: "var(--border-strong)" },
        ink: { DEFAULT: "var(--text)", secondary: "var(--text-secondary)", muted: "var(--muted)" },
        brand: { DEFAULT: "var(--accent)", bright: "var(--accent-bright)", deep: "var(--accent-deep)" },
      },
      borderRadius: { xl: "calc(var(--radius) + 2px)", lg: "var(--radius)", md: "calc(var(--radius) - 2px)", sm: "calc(var(--radius) - 4px)" },
      fontFamily: {
        sans: ["Geist Variable", "ui-sans-serif", "system-ui", "sans-serif"],
        heading: ["DM Sans", "Geist Variable", "sans-serif"],
        mono: ["DM Mono", "ui-monospace", "monospace"],
        serif: ["Source Serif 4", "Georgia", "serif"],
      },
      keyframes: {
        "spin-fast": { to: { transform: "rotate(360deg)" } },
        "caret-blink": { "50%": { opacity: "0" } },
        "skeleton-pulse": { "0%, 100%": { opacity: "0.5" }, "50%": { opacity: "0.9" } },
      },
      animation: {
        "spin-fast": "spin-fast 0.75s linear infinite",
        "caret-blink": "caret-blink 1s step-end infinite",
        "skeleton-pulse": "skeleton-pulse 1.3s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
