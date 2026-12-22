import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Emits .next/standalone, a self-contained server used by the
  // Docker image. `next dev` and `next start` are unaffected.
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
};

export default nextConfig;
