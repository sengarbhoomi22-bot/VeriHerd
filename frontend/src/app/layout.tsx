import type { Metadata, Viewport } from "next";
import { Toaster } from "sonner";
import { VeriHerdProvider } from "@/hooks/use-veriherd-store";
import { AppShell } from "@/components/layout/app-shell";
import "./globals.css";

export const metadata: Metadata = {
  title: "VeriHerd – ReproCare 360 | Ethical Dairy Welfare Platform",
  description:
    "Connected reproductive care, recovery tracking, explainable animal welfare scoring, male calf adoption, and milk batch traceability for Indian dairy cooperatives.",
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
        <VeriHerdProvider>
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
        </VeriHerdProvider>
      </body>
    </html>
  );
}
