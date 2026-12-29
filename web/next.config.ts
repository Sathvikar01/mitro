import path from "node:path";

import type { NextConfig } from "next";

// In production vercel.json sends /api/v1 to the Python service. Local runs need this rewrite.
const apiOrigin = process.env.API_ORIGIN;

const nextConfig: NextConfig = {
  reactStrictMode: true,
  devIndicators: false, // Keep the bottom navigation reachable in the local phone preview.
  // The services of vercel.json have no image service: /_next/image gives 404 there.
  images: { unoptimized: true },
  turbopack: {
    root: path.resolve(__dirname),
    rules: { "*.css": { loaders: ["@tailwindcss/turbopack"] } },
  },
  async rewrites() {
    return apiOrigin
      ? [{ source: "/api/v1/:path*", destination: `${apiOrigin}/api/v1/:path*` }]
      : [];
  },
};

export default nextConfig;
