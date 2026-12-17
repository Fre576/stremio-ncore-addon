import { defineConfig } from 'vitest/config';
import { fileURLToPath } from 'node:url';

export default defineConfig({
  resolve: { alias: { '@': fileURLToPath(new URL('./server/src', import.meta.url)) } },
  test: {
    include: [
      'server/src/services/catalog/catalog.service.test.ts',
      'server/src/utils/*.test.ts',
    ],
  },
});
