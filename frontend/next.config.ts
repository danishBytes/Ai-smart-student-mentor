import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV === "development";
// The API origin is fixed at build time (NEXT_PUBLIC_API_URL), so connect-src can name it exactly.
const apiOrigin = (() => {
  try { return process.env.NEXT_PUBLIC_API_URL ? new URL(process.env.NEXT_PUBLIC_API_URL).origin : ""; }
  catch { return ""; }
})();
const google = "https://accounts.google.com";

// No-nonce policy (pages are statically rendered with cacheComponents; nonces would force dynamic
// rendering). 'unsafe-inline' scripts remain allowed for Next.js bootstrap code, so this CSP mainly
// restricts where scripts, frames, connections and forms may come from or go to.
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""} ${google}/gsi/client`,
  `style-src 'self' 'unsafe-inline' ${google}/gsi/style`,
  "img-src 'self' data: blob: https://images.unsplash.com",
  "font-src 'self' data:",
  `connect-src 'self' ${apiOrigin} ${google}/gsi/${isDev ? " ws: http://localhost:*" : ""}`,
  `frame-src ${google}/gsi/`,
  "media-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ").replace(/\s+/g, " ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: csp },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  // Microphone is needed for the optional voice input; camera and location are never used.
  { key: "Permissions-Policy", value: "camera=(), geolocation=(), microphone=(self)" },
];

const nextConfig: NextConfig = {
  distDir: process.env.NEXT_DIST_DIR || '.next',
  // Separate verification builds must not add their generated paths to the project tsconfig.
  typescript: { tsconfigPath: process.env.NEXT_TSCONFIG_PATH || 'tsconfig.json' },
  /* config options here */
  images: {
    remotePatterns: [{ protocol: "https", hostname: "images.unsplash.com" }],
  },
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async headers() {
    return [
      { source: "/(.*)", headers: securityHeaders },
      // Shared roadmap links carry their token in the URL fragment; never send any referrer from there.
      { source: "/shared/:path*", headers: [{ key: "Referrer-Policy", value: "no-referrer" }] },
      { source: "/guardian-consent", headers: [{ key: "Referrer-Policy", value: "no-referrer" }] },
    ];
  },
};

export default nextConfig;
