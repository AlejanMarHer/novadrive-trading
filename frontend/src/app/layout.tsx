import type { Metadata, Viewport } from "next";
import { connection } from "next/server";
import { AuthProvider } from "@/lib/auth";
import "./globals.css";

export const metadata: Metadata = {
  title: "Investment Intelligence AI",
  description: "Asistente personal de decisiones de inversión. Uso privado.",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#0f766e" };

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  await connection(); // cada visita se arma al momento para llevar su propio código de seguridad (src/middleware.ts)
  return (
    <html lang="es-CO">
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
