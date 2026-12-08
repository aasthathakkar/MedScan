import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  css: {
    modules: {
      localsConvention: 'camelCase',
    },
  },
  build: {
    // three.js (the 3D hero) is ~750 kB and is loaded only on the Home page,
    // in its own file, so the usual 500 kB warning doesn't apply.
    chunkSizeWarningLimit: 900,
  },
});
