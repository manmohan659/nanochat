'use client';

import { Suspense, useEffect } from 'react';
import { useAuth } from '@/hooks/useAuth';
import Sidebar from '@/components/chat/Sidebar';
import ChatWindow from '@/components/chat/ChatWindow';
import { useLook } from '@/hooks/useLook';
import { redirect } from 'next/navigation';

function ChatContent() {
  const { authenticated, loading, error, retry } = useAuth();
  useLook();
  useEffect(() => {
    const viewport = window.visualViewport;
    if (!viewport) return;
    const update = () => {
      if (viewport.scale === 1) document.documentElement.style.setProperty('--chat-height', viewport.height + 'px');
    };
    update();
    viewport.addEventListener('resize', update);
    return () => {
      viewport.removeEventListener('resize', update);
      document.documentElement.style.removeProperty('--chat-height');
    };
  }, []);

  if (loading) {
    return <div className="flex h-dvh items-center justify-center bg-page text-muted">Loading…</div>;
  }
  if (error) {
    return (
      <main className="grid h-dvh place-items-center bg-page p-6 text-center text-fg">
        <div>
          <p role="alert">We couldn’t check your session. Check your connection and try again.</p>
          <button type="button" onClick={retry} className="mt-4 min-h-11 rounded-full bg-fg px-6 text-page">
            Try again
          </button>
        </div>
      </main>
    );
  }
  if (!authenticated) {
    redirect('/login');
    return null;
  }

  return (
    <main className="flex h-dvh overflow-hidden bg-page" style={{ height: 'var(--chat-height, 100dvh)' }}>
      <Sidebar />
      <ChatWindow />
    </main>
  );
}

export default function ChatPage() {
  return (
    <Suspense fallback={<div className="flex h-dvh items-center justify-center bg-page text-muted">Loading…</div>}>
      <ChatContent />
    </Suspense>
  );
}
