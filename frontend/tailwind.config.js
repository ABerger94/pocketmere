/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // Neutral, clinical-but-calm palette; no brand mimicry.
        ink: "#0f172a",
        pocket: "#0e7490",
      },
    },
  },
  plugins: [],
};
