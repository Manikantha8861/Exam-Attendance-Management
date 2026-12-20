import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  output: "standalone",
  async rewrites() {
    const origin = process.env.DJANGO_API_URL;
    if (!origin) return [];
    const parsed = new URL(origin);
    if (!["http:", "https:"].includes(parsed.protocol) || parsed.username ||
        parsed.password || parsed.pathname !== "/" || parsed.search || parsed.hash) {
      throw new Error("DJANGO_API_URL must be an HTTP(S) origin without credentials");
    }
    return [{ source: "/api/:path*", destination: parsed.origin + "/api/:path*" }];
  },
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        { key: "Permissions-Policy", value: "camera=(self), microphone=()" },
      ],
    }];
  },
};

export default nextConfig;
