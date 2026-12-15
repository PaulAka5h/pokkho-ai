import type { NextConfig } from "next";

const backendUrl = process.env.BACKEND_URL || "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  experimental: {
    serverActions: {
      // Document uploads are at most 100 MB (lib/documents.ts); leave room for multipart overhead.
      bodySizeLimit: "101mb",
    },
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
        // CSS Modules must keep Turbopack's built-in css-module handling,
        // otherwise the class map comes back empty and styles never reach the elements.
        condition: { not: { path: /\.module\.css$/ } },
      },
    },
  },
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${backendUrl}/api/v1/:path*`,
      },
      {
        source: "/docs",
        destination: `${backendUrl}/docs`,
      },
      {
        source: "/openapi.json",
        destination: `${backendUrl}/openapi.json`,
      },
    ];
  },
};

export default nextConfig;
