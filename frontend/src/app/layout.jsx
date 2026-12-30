import "../index.css";
import Providers from "./providers";

export const metadata = {
  title: "GenAI Stack · Document Chat",
  description: "Ask questions across your documents with source-grounded answers.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body><Providers>{children}</Providers></body>
    </html>
  );
}
