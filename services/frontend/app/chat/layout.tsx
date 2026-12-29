import '@/themes/tokens.css';
import '@/themes/shell.css';
import { lookInitScript } from '@/lib/look-init';

export default function ChatLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <script dangerouslySetInnerHTML={{ __html: lookInitScript }} />
      {children}
    </>
  );
}
