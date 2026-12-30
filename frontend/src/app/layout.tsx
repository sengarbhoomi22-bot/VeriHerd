import type { Metadata, Viewport } from "next";
import { Toaster } from "sonner";
import { AuthProvider } from "@/contexts/auth-context";
import { LanguageProvider } from "@/contexts/language-context";
import { AppShell } from "@/components/layout/app-shell";
import { BRAND } from "@/lib/brand";
import "./globals.css";

export const metadata: Metadata = {
  title: BRAND.title,
  description: BRAND.description,
  manifest: "/manifest.json",
  openGraph: {
    title: BRAND.title,
    description: BRAND.description,
    siteName: BRAND.name,
    type: "website",
  },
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
        <LanguageProvider>
          <AuthProvider>
            <AppShell>{children}</AppShell>
            <Toaster
              position="bottom-right"
              offset={{ bottom: 80, right: 20 }}
              mobileOffset={{ bottom: 80, right: 12, left: 12 }}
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
        </LanguageProvider>
      </body>
    </html>
  );
}
