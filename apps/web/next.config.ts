import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Workspace packages ship TypeScript source (no build step), so Next compiles them.
  transpilePackages: ["@marketscope/shared", "@marketscope/db"],
  // The Line Shop became the odds page's Best price view (ADR-111). Its filters pass through.
  redirects: async () => [{ source: "/shop", destination: "/nfl?view=price", permanent: false }],
  // A boost screenshot is one request of up to 3.8 MB (MS-163); Vercel's own limit is 4.5 MB.
  experimental: { serverActions: { bodySizeLimit: "4mb" } },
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
