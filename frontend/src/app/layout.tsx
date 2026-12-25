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
  themeColor: "#174B3B",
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
      <body className="font-sans antialiased">
        <AuthProvider>
          <AppShell>{children}</AppShell>
          <Toaster
            position="bottom-right"
            richColors
            toastOptions={{
              style: {
                fontSize: "13px",
              },
            }}
          />
        </AuthProvider>
      </body>
    </html>
  );
}
