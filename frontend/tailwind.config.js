/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          50: '#f0f5fa',
          100: '#dce7f2',
          200: '#bfd3e6',
          300: '#94b5d4',
          400: '#628fb9',
          500: '#3f709e',
          600: '#2d5782',
          700: '#224468',
          800: '#183654',
          900: '#0f2942',
          950: '#0a1c2e',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
