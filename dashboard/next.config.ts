import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // the Docker image sets NEXT_STANDALONE=1 for a small self-contained server
  output: process.env.NEXT_STANDALONE ? "standalone" : undefined,
};

export default nextConfig;
