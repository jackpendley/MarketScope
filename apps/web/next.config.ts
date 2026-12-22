import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Workspace packages ship TypeScript source (no build step), so Next compiles them.
  transpilePackages: ["@marketscope/shared", "@marketscope/db"],
  // The Line Shop became the odds page's Best price view (ADR-111). Its filters pass through.
  redirects: async () => [{ source: "/shop", destination: "/nfl?view=price", permanent: false }],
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
