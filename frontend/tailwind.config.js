/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0d0d0f",
        paper: "#f3eadb",
        acid: "#ff3b9d",
        electric: "#57d9ff"
      },
      fontFamily: {
        display: ["Arial Black", "Impact", "sans-serif"],
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"]
      }
    }
  },
  plugins: []
};
