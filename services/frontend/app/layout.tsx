import type { Metadata, Viewport } from 'next';
// Fonts come from npm packages, so neither the build nor the reader's browser contacts Google.
import '@fontsource-variable/inter';
import '@fontsource-variable/fraunces';
import '@fontsource-variable/baloo-2';
import '@fontsource-variable/caveat';
import '@fontsource/great-vibes';
import './globals.css';

export const metadata: Metadata = {
  title: 'समोसाचाट — samosaChaat',
  description:
    'Crafted with care. A warm, hand-cooked chat experience powered by nanochat.',
  icons: { icon: '/logo.svg' },
};

export const viewport: Viewport = {
  themeColor: '#0f0f10',
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
};

// Set theme class before paint to avoid flash. Default = dark; user can flip via the toggle.
const themeInitScript = `
(function(){try{
  var t=localStorage.getItem('theme');
  if(t==='light'){document.documentElement.classList.remove('dark');}
  else{document.documentElement.classList.add('dark');}
}catch(e){document.documentElement.classList.add('dark');}})();
`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body className="min-h-dvh bg-white text-gray-900 dark:bg-ink dark:text-ink-text">
        {children}
      </body>
    </html>
  );
}
