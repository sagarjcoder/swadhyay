import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Swadhyay · Self Tutor",
  description:
    "Practice explaining any topic in your own words, in English or Hindi.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
