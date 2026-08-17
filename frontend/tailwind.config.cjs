/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      borderRadius: {
        card: '14px',
        ctrl: '8px',
        pill: '9999px',
      },
      boxShadow: {
        glow: '0 20px 60px rgba(30, 41, 59, 0.10)',
        card: '0 1px 3px rgba(15,23,42,0.06), 0 1px 2px rgba(15,23,42,0.04)',
        'card-lg': '0 2px 6px rgba(15,23,42,0.08), 0 1px 2px rgba(15,23,42,0.05)',
      },
      colors: {
        ink: {
          900: '#0f172a',
          800: '#1e293b',
          700: '#334155',
          600: '#475569',
          500: '#64748b',
          400: '#94a3b8',
          300: '#b0bcc8',
        },
        sand: {
          50:  '#f5f7fa',
          100: '#f3f4f6',
          150: '#edeef1',
          200: '#d9e2ec',
          300: '#c7d2de',
        },
        amber: {
          50:  '#fdf8f0',
          100: '#f5edd8',
          500: '#b47a32',
          600: '#8c6939',
          700: '#6e5029',
        },
        // kept for backward compat
        ember: {
          300: '#94a3b8',
          400: '#64748b',
          500: '#475569',
        },
        teal: {
          300: '#7fd4ca',
          400: '#4fb8ad',
        },
      },
      fontSize: {
        '2xs': ['0.6875rem', { lineHeight: '1rem' }],
      },
    },
  },
  plugins: [],
}
