import type { Config } from "tailwindcss";
const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { 900: "#070B14", 800: "#0C1424", 700: "#111C31" },
        electric: { 500: "#2563EB", 400: "#3B82F6" },
        cyan: { 400: "#22D3EE" },
      },
    },
  },
  plugins: [],
};
export default config;
