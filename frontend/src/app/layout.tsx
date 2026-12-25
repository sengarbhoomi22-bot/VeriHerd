import type { Metadata, Viewport } from "next";
import { Toaster } from "sonner";
import { AuthProvider } from "@/contexts/auth-context";
import { AppShell } from "@/components/layout/app-shell";
import "./globals.css";

export const metadata: Metadata = {
  title: "VeriHerd – ReproCare 360 | Ethical Dairy Welfare Platform",
  description:
    "Connected reproductive care, recovery tracking, explainable animal welfare assessments, calf care, Smart Shed monitoring, and milk batch traceability.",
  manifest: "/manifest.json",
};

export const viewport: Viewport = {
  themeColor: "#315E43",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="font-sans antialiased bg-canvas text-ink">
        <AuthProvider>
          <AppShell>{children}</AppShell>
          <Toaster
            position="bottom-right"
            richColors
            toastOptions={{
              style: {
                fontSize: "13px",
                borderRadius: "4px",
                border: "2px solid #2B1B16",
                background: "#FFFDF8",
                color: "#2B1B16",
              },
            }}
          />
        </AuthProvider>
      </body>
    </html>
  );
}
