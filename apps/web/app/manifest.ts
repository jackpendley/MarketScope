import type { MetadataRoute } from "next";
import { HOME } from "@/lib/navigation";

/** Lets a phone add the site to its Home Screen, which iPhones require before showing alerts (MS-117). */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "MarketScope",
    short_name: "MarketScope",
    description: "NFL sportsbook market intelligence",
    start_url: HOME,
    display: "standalone",
    background_color: "#0b0f14",
    theme_color: "#0b0f14",
    icons: [192, 512].map((n) => ({
      src: `/icon-${n}.png`,
      sizes: `${n}x${n}`,
      type: "image/png",
    })),
  };
}
