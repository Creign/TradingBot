import type { Config } from "tailwindcss";

// Dark, terminal-inspired palette for a trading dashboard.
const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        bg: { DEFAULT: "#0a0e14", card: "#11161f", hover: "#1a212e" },
        accent: { DEFAULT: "#3b82f6", muted: "#1e3a5f" },
        profit: "#16c784",
        loss: "#ea3943",
        muted: "#7d8590",
        border: "#1f2733",
      },
      fontFamily: {
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
    },
  },
  plugins: [],
};
export default config;
