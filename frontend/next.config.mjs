/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone", // enables minimal Docker image
  reactStrictMode: true,
  env: {
    NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000",
  },
};

export default nextConfig;
