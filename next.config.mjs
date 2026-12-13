import { PHASE_DEVELOPMENT_SERVER } from "next/constants.js";

/** @type {import('next').NextConfig} */
const nextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  outputFileTracingIncludes: { "/*": ["./data/music-charts-seed/**/*.json"] },
  reactCompiler: true,
  async redirects() {
    return [{ source: "/arena", destination: "/recruitment", permanent: false }];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default function config(phase) {
  if (phase === PHASE_DEVELOPMENT_SERVER) {
    // Next 16.5.1 can replace a pending router segment while React is retrying its first render.
    // Resolve dev navigations from the server instead of reusing or predicting route segments.
    return {
      ...nextConfig,
      experimental: { cachedNavigations: false, optimisticRouting: false },
    };
  }
  return nextConfig;
}
