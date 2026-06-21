import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "聆知 · 情绪同频社交",
  description: "让此刻的情绪先被理解，再遇见同频的人。",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}

