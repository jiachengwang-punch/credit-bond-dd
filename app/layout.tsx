import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "信用债投资中枢",
  description: "内部信用债投资监控、持仓额度与候选券看板",
  icons: {
    icon: "/favicon.svg",
    shortcut: "/favicon.svg",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
