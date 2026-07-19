import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Expert Knowledge Copilot | Maintenance Intelligence Platform",
  description:
    "AI-powered industrial knowledge assistant for maintenance intelligence, RCA, compliance, and trend analysis.",
  keywords: ["industrial AI", "maintenance", "RAG", "knowledge management", "RCA"],
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <head>
        <link
          href="https://fonts.googleapis.com/css2?family=Inter:wght@100..900&display=swap"
          rel="stylesheet"
        />
      </head>
      <body style={{ fontFamily: "'Inter', system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" }}>
        {children}
      </body>
    </html>
  );
}
