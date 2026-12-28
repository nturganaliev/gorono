import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const proxy = process.env.API_PROXY;

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  rewrites: async () =>
    proxy ? [{ source: "/api/:path*", destination: `${proxy}/api/:path*` }] : [],
};

export default createNextIntlPlugin("./src/i18n/request.ts")(nextConfig);
