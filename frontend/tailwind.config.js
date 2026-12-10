/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        sketchup: {
          bg: '#e2e6ea',
          panel: '#ffffff',
          darkpanel: '#202124',
          border: '#d0d7de',
          red: '#e74c3c',
          green: '#2ecc71',
          blue: '#3498db',
          accent: '#0284c7',
          hover: '#f1f5f9',
          selected: '#e0f2fe'
        }
      },
      fontFamily: {
        sans: ['Inter', 'Segoe UI', '-apple-system', 'sans-serif'],
        mono: ['Consolas', 'Courier New', 'monospace']
      }
    },
  },
  plugins: [],
}
