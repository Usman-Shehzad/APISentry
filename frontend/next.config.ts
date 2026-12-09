import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  output: "standalone", // self-contained server.js for the Docker image (only the deps it needs)
  async rewrites() {
    // Evaluated at BUILD time (`next build`), not on each request: the destination ends up in
    // .next/routes-manifest.json. `next dev` re-reads it, but a built/Docker image does not, so set
    // BACKEND_URL when building (the Dockerfile exposes it as a build arg).
    const backend = process.env.BACKEND_URL ?? "http://localhost:7001";
    return [{ source: "/api/:path*", destination: `${backend}/:path*` }];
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
};

export default nextConfig;
