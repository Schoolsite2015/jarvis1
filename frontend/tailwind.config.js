/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ["class", '[data-theme="night"]'],
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "var(--bg)",
        "surface-1": "var(--surface-1)",
        "surface-2": "var(--surface-2)",
        "surface-3": "var(--surface-3)",
        line: "var(--line)",
        "line-strong": "var(--line-strong)",
        text: "var(--text)",
        "text-2": "var(--text-2)",
        "text-3": "var(--text-3)",
        accent: "var(--accent)",
        "accent-ink": "var(--accent-ink)",
        "accent-soft": "var(--accent-soft)",
        warning: "var(--warning)",
        "warning-soft": "var(--warning-soft)",
        success: "var(--success)",
        "success-soft": "var(--success-soft)",
        danger: "var(--danger)",
        "danger-soft": "var(--danger-soft)",
      },
      fontFamily: {
        display: ["Bricolage Grotesque Variable", "Noto Sans Devanagari Variable", "Segoe UI", "system-ui", "sans-serif"],
        sans: ["Geist Variable", "Noto Sans Devanagari Variable", "Segoe UI", "system-ui", "sans-serif"],
        mono: ["Geist Mono Variable", "Noto Sans Devanagari Variable", "Consolas", "monospace"],
        dot: ["Doto Variable", "Bricolage Grotesque Variable", "Noto Sans Devanagari Variable", "Segoe UI", "sans-serif"],
      },
      borderRadius: {
        xs: "var(--r-xs)",
        sm: "var(--r-sm)",
        md: "var(--r-md)",
        lg: "var(--r-lg)",
        xl: "var(--r-xl)",
        pill: "var(--r-pill)",
      },
    },
  },
  plugins: [],
};
