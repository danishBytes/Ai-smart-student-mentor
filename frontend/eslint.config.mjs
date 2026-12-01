import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    // Isolated build output directories (NEXT_DIST_DIR=.next-<name>).
    ".next-*/**",
    "test-results/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
  ]),
  { files: ['e2e/**/*.cjs', 'playwright.config.cjs', 'playwright.mentor-live.config.cjs', 'inspect-browser.cjs'], rules: { '@typescript-eslint/no-require-imports': 'off' } },
]);

export default eslintConfig;
