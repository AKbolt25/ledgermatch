import type { NextConfig } from "next";

// The browser only talks to this site; /api is passed to FastAPI. That keeps the login cookie first-party.
const config: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${process.env.API_URL ?? "http://localhost:8000"}/api/:path*` }];
  },
};
export default config;
