'use client';

import { Suspense } from 'react';
import { useAuth } from '@/hooks/useAuth';
import Sidebar from '@/components/chat/Sidebar';
import ChatWindow from '@/components/chat/ChatWindow';
import { useLook } from '@/hooks/useLook';
import { redirect } from 'next/navigation';

function ChatContent() {
  const { authenticated, loading } = useAuth();
  useLook();

  if (loading) {
    return <div className="flex h-dvh items-center justify-center bg-page text-muted">Loading…</div>;
  }
  if (!authenticated) {
    redirect('/login');
    return null;
  }

  return (
    <main className="flex h-dvh overflow-hidden bg-page">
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
