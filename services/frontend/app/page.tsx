import type { Metadata, Viewport } from 'next';
import Karavan from '@/components/karavan/Karavan';

const description = 'samosaChaat is an open-source AI chat with its own language model, trained from scratch by Manmohan Sharma.';

export const metadata: Metadata = {
  metadataBase: new URL('https://samosachaat.art'),
  title: 'samosaChaat',
  description,
  openGraph: { title: 'samosaChaat', description, url: '/', images: [{ url: '/karavan/poster.jpg', width: 1200, height: 750, alt: 'A caravan of camels crossing dyed dunes at dawn' }] },
  twitter: { card: 'summary_large_image' },
};

export const viewport: Viewport = { themeColor: '#f6bcae', viewportFit: 'auto' };

export default function LandingPage() {
  return <Karavan />;
}
