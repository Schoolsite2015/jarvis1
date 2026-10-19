/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        void: '#05080D',
        panel: '#0B111A',
        panelDark: '#070D14',
        cyanGlow: '#00E5FF',
        heroBlue: '#0878F9',
        crimsonCore: '#FF3048',
        hudText: '#EAF4FF',
        steelMuted: '#8295AA',
        hudSuccess: '#00E6A0',
        hudWarning: '#FFB547'
      },
      fontFamily: {
        sans: ['Space Grotesk', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'Consolas', 'Courier New', 'monospace']
      }
    }
  },
  plugins: [],
}
