import type { NextConfig } from "next";

// Proxy /api -> backend FastAPI. Mantém o cookie de sessão (httpOnly) no mesmo domínio.
// Atenção: as rewrites são resolvidas no build; em Docker, BACKEND_URL é passado como build arg.
const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // No Vercel o build é gerenciado pela plataforma; "standalone" só para Docker.
  output: process.env.VERCEL ? undefined : "standalone",
  experimental: {
    // A busca manual (/api/searches/run?wait=true) pode levar alguns minutos; o padrão do proxy é 30 s.
    proxyTimeout: 300_000,
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        ],
      },
    ];
  },
};

export default nextConfig;
