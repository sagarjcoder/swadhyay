import type { Metadata, Viewport } from "next";
import {
  Anek_Bangla,
  Anek_Devanagari,
  Anek_Gujarati,
  Anek_Gurmukhi,
  Anek_Kannada,
  Anek_Latin,
  Anek_Malayalam,
  Anek_Odia,
  Anek_Tamil,
  Anek_Telugu,
  Noto_Serif_Gujarati,
  Noto_Serif_Malayalam,
  Noto_Serif_Oriya,
  Tiro_Bangla,
  Tiro_Devanagari_Hindi,
  Tiro_Gurmukhi,
  Tiro_Kannada,
  Tiro_Tamil,
  Tiro_Telugu,
} from "next/font/google";
import "./globals.css";

/* Next.js needs each font call as its own constant with literal options.
   Only the Latin files preload. The others load when their script is on the page. */
const latin = Anek_Latin({ subsets: ["latin"], variable: "--anek-latin" });
const serif = Tiro_Devanagari_Hindi({
  weight: "400",
  subsets: ["latin"],
  variable: "--tiro-devanagari",
});
const devanagari = Anek_Devanagari({
  preload: false,
  adjustFontFallback: false,
  variable: "--anek-devanagari",
});
const bangla = Anek_Bangla({
  preload: false,
  adjustFontFallback: false,
  variable: "--anek-bangla",
});
const gujarati = Anek_Gujarati({
  preload: false,
  adjustFontFallback: false,
  variable: "--anek-gujarati",
});
const gurmukhi = Anek_Gurmukhi({
  preload: false,
  adjustFontFallback: false,
  variable: "--anek-gurmukhi",
});
const kannada = Anek_Kannada({
  preload: false,
  adjustFontFallback: false,
  variable: "--anek-kannada",
});
const malayalam = Anek_Malayalam({
  preload: false,
  adjustFontFallback: false,
  variable: "--anek-malayalam",
});
const odia = Anek_Odia({
  preload: false,
  adjustFontFallback: false,
  variable: "--anek-odia",
});
const tamil = Anek_Tamil({
  preload: false,
  adjustFontFallback: false,
  variable: "--anek-tamil",
});
const telugu = Anek_Telugu({
  preload: false,
  adjustFontFallback: false,
  variable: "--anek-telugu",
});
const serifBangla = Tiro_Bangla({
  weight: "400",
  preload: false,
  adjustFontFallback: false,
  variable: "--tiro-bangla",
});
const serifGurmukhi = Tiro_Gurmukhi({
  weight: "400",
  preload: false,
  adjustFontFallback: false,
  variable: "--tiro-gurmukhi",
});
const serifKannada = Tiro_Kannada({
  weight: "400",
  preload: false,
  adjustFontFallback: false,
  variable: "--tiro-kannada",
});
const serifTamil = Tiro_Tamil({
  weight: "400",
  preload: false,
  adjustFontFallback: false,
  variable: "--tiro-tamil",
});
const serifTelugu = Tiro_Telugu({
  weight: "400",
  preload: false,
  adjustFontFallback: false,
  variable: "--tiro-telugu",
});
const serifGujarati = Noto_Serif_Gujarati({
  preload: false,
  adjustFontFallback: false,
  variable: "--noto-gujarati",
});
const serifMalayalam = Noto_Serif_Malayalam({
  preload: false,
  adjustFontFallback: false,
  variable: "--noto-malayalam",
});
const serifOriya = Noto_Serif_Oriya({
  preload: false,
  adjustFontFallback: false,
  variable: "--noto-oriya",
});
const fonts = [
  latin,
  devanagari,
  bangla,
  gujarati,
  gurmukhi,
  kannada,
  malayalam,
  odia,
  tamil,
  telugu,
  serif,
  serifBangla,
  serifGurmukhi,
  serifKannada,
  serifTamil,
  serifTelugu,
  serifGujarati,
  serifMalayalam,
  serifOriya,
];

export const metadata: Metadata = {
  title: "Swadhyay · Self Tutor",
  description:
    "Practice explaining any topic in your own words, in English or Hindi.",
};
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  interactiveWidget: "resizes-content",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={fonts.map((font) => font.variable).join(" ")}>
      <body>{children}</body>
    </html>
  );
}
