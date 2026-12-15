/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        brand: { 50: '#eef5fd', 100: '#d6e7fa', 500: '#257de0', 600: '#1d68bd', 700: '#16539a', 900: '#0d2c52' },
        ink: { DEFAULT: '#191919', muted: '#666666' },
      },
      fontFamily: { sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'] },
    },
  },
  plugins: [],
}
