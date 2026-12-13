import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import "./workspace-theme.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata = {
  title: "VYBE — The Breakout Lab",
  description: "Discover emerging artists and track the music trends that move them.",
  icons: { icon: { url: "/vybe-logo.jpg", type: "image/jpeg" } },
};

export default function RootLayout({ children }) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body>{children}</body>
    </html>
  );
}
