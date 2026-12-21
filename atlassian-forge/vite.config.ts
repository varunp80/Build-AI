import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: 'dist',
    assetsDir: 'assets',
  },
  // Forge Custom UI serves resources from the resource path,
  // so we need to ensure assets resolve relative to the HTML file
  base: './',
});