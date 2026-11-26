import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({
  plugins: [react()],
  server: {
    allowedHosts: [
      'retro-nfl-trivia-platform-5ff39333cd37e258.v0.build',
      // Sandbox hostnames change when the workspace is recreated.
      '.vercel.run',
    ],
  },
});
