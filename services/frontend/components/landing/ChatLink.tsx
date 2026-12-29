'use client';

import Link from 'next/link';
import { useAuth } from '@/hooks/useAuth';

// Only the destination depends on the session. Keep the rest of the page static.
export default function ChatLink({ children, className }: { children?: React.ReactNode; className: string }) {
  const { authenticated } = useAuth();
  return (
    <Link href={authenticated ? '/chat' : '/login'} prefetch={false} className={className}>
      {children ?? (authenticated ? 'Open chat' : 'Try samosaChaat')}
    </Link>
  );
}
