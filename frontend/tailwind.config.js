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
        void: '#11110f',
        panel: '#1a1a17',
        panelDark: '#161613',
        cyanGlow: '#d9b878',
        heroBlue: '#b89a63',
        crimsonCore: '#FF3048',
        hudText: '#edece6',
        steelMuted: '#a3a298',
        hudSuccess: '#76b39b',
        hudWarning: '#d9b878',
        purple: { 100: '#e9dfc9', 300: '#d9c9aa', 400: '#c5ac7d', 500: '#ad915b', 600: '#8c7349', 700: '#655539', 900: '#29251b' },
        blue: { 100: '#e9dfc9', 300: '#d9c9aa', 400: '#c5ac7d', 500: '#ad915b', 600: '#8c7349', 700: '#655539', 900: '#29251b' },
        sky: { 300: '#d9c9aa', 400: '#c5ac7d', 500: '#ad915b' },
        cyan: { 300: '#e4cca1', 400: '#d9b878', 500: '#ad915b' },
        slate: { 200: '#d9d8d0', 300: '#c6c4b9', 400: '#a3a298', 500: '#858378', 600: '#65645a', 700: '#424239', 800: '#2a2a24', 900: '#191916', 950: '#10100e' }
      },
      fontFamily: {
        sans: ['Space Grotesk', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'Consolas', 'Courier New', 'monospace']
      }
    }
  },
  plugins: [],
}
