'use client';

import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { LogOut, Moon, Palette, PanelLeft, Search, SquarePen, Sun, Trash2 } from 'lucide-react';
import SamosaLogo from '@/components/svg/SamosaLogo';
import { useChatStore, groupConversations } from '@/store/chatStore';
import { useAuth } from '@/hooks/useAuth';
import { useLookStore } from '@/store/lookStore';
import { Drawing } from './Art';
import ThemePicker from './ThemePicker';
import { stopReply } from '@/hooks/useReply';
import clsx from 'clsx';

const MOBILE_BREAKPOINT = 768;

const iconButton = 'flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-muted transition-colors hover:bg-raised hover:text-fg';
const rowButton = 'flex h-10 w-full items-center gap-3 rounded-lg px-3 text-sm transition-colors hover:bg-raised';

function isMobileViewport() {
  return typeof window !== 'undefined' && window.innerWidth < MOBILE_BREAKPOINT;
}

export default function Sidebar() {
  const { user, logout, loggingOut, logoutError } = useAuth();
  const art = useLookStore(s => s.art);
  const mode = useLookStore(s => s.mode);
  const setMode = useLookStore(s => s.setMode);
  const [picking, setPicking] = useState(false);
  const {
    conversations,
    currentConversationId,
    sidebarOpen,
    toggleSidebar,
    selectConversation,
    deleteConversation,
    fetchConversations,
  } = useChatStore();

  const mark = useMemo(() => sidebarOpen && art?.mark(), [sidebarOpen, art]);
  const side = useMemo(() => sidebarOpen ? art?.side?.() ?? '' : '', [sidebarOpen, art]);
  const [, refreshClock] = useState(0);
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const refresh = () => {
      clearTimeout(timer);
      const next = new Date();
      next.setHours(24, 0, 0, 0);
      timer = setTimeout(refresh, next.getTime() - Date.now() + 100);
      refreshClock(t => t + 1);
    };
    refresh();
    document.addEventListener('visibilitychange', refresh);
    return () => { clearTimeout(timer); document.removeEventListener('visibilitychange', refresh); };
  }, []);

  const [menuOpen, setMenuOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const [query, setQuery] = useState('');
  const [confirming, setConfirming] = useState<string | null>(null);
  const [deleteFailed, setDeleteFailed] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const userBtnRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    fetchConversations();
  }, [fetchConversations]);

  // On first mount on a mobile viewport, ensure the sidebar is closed so the
  // user lands directly on the chat area.
  useLayoutEffect(() => {
    if (isMobileViewport() && useChatStore.getState().sidebarOpen) toggleSidebar();
  }, [toggleSidebar]);

  // Close the user menu on outside click.
  useEffect(() => {
    if (!menuOpen) return;
    const handler = (e: MouseEvent) => {
      const t = e.target as Node;
      if (
        menuRef.current && !menuRef.current.contains(t) &&
        userBtnRef.current && !userBtnRef.current.contains(t)
      ) {
        setMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, [menuOpen]);

  const open = (id: string | null) => {
    selectConversation(id);
    if (isMobileViewport() && sidebarOpen) toggleSidebar();
  };

  const startSearch = () => {
    if (!sidebarOpen) toggleSidebar();
    setSearching(true);
  };
  const endSearch = () => {
    setSearching(false);
    setQuery('');
  };

  const remove = async (id: string) => {
    setConfirming(null);
    stopReply(id);
    setDeleteFailed(!(await deleteConversation(id)));
  };

  const wanted = query.trim().toLowerCase();
  const matches = wanted ? conversations.filter((c) => c.title.toLowerCase().includes(wanted)) : conversations;
  const grouped = groupConversations(matches);

  return (
    <>
      {sidebarOpen && (
        <button
          type="button"
          aria-label="Close sidebar"
          onClick={toggleSidebar}
          className="fixed inset-0 z-30 bg-black/60 md:hidden"
        />
      )}

      <aside
        className={clsx(
          'side fixed inset-y-0 left-0 z-40 flex w-[280px] flex-col overflow-hidden border-r border-line text-fg',
          'transition-[transform,visibility] duration-200 ease-out',
          sidebarOpen ? 'translate-x-0' : 'invisible -translate-x-full',
          // Desktop: in the layout, either full width or a strip of icons.
          'md:visible md:relative md:translate-x-0 md:transition-[width]',
          sidebarOpen ? 'md:w-[272px]' : 'md:w-14',
        )}
      >
        {!sidebarOpen ? (
          <div className="hidden flex-col items-center gap-1 pt-2 md:flex">
            <button type="button" aria-label="Open sidebar" title="Open sidebar" onClick={toggleSidebar} className={iconButton}><PanelLeft size={19} /></button>
            <button type="button" aria-label="New chat" title="New chat" onClick={() => open(null)} className={iconButton}><SquarePen size={18} /></button>
            <button type="button" aria-label="Search chats" title="Search chats" onClick={startSearch} className={iconButton}><Search size={18} /></button>
          </div>
        ) : (
          <>
            <div className="flex h-14 shrink-0 items-center justify-between pl-4 pr-2">
              <Link prefetch={false} href="/" className="brand flex h-10 min-w-0 items-center gap-2.5">
                {mark ? <Drawing svg={mark} className="mark h-7 w-7 shrink-0" /> : <SamosaLogo size={24} />}
                <span className="truncate">samosaChaat</span>
              </Link>
              <div className="flex">
                <button type="button" aria-label="Search chats" aria-pressed={searching} onClick={searching ? endSearch : startSearch} className={iconButton}><Search size={18} /></button>
                <button type="button" aria-label="Close sidebar" onClick={toggleSidebar} className={iconButton}><PanelLeft size={19} /></button>
              </div>
            </div>

            <div className="px-2 pt-2">
              <button type="button" onClick={() => open(null)} className={clsx(rowButton, !currentConversationId && 'bg-raised')}>
                <SquarePen size={17} />
                New chat
              </button>
              {searching && (
                <input
                  autoFocus
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={(e) => e.key === 'Escape' && endSearch()}
                  aria-label="Search chats"
                  placeholder="Search chats"
                  className="mt-2 h-11 w-full rounded-lg border border-line bg-panel px-3 text-base md:text-sm placeholder:text-muted focus:border-muted focus:outline-none"
                />
              )}
              {deleteFailed && <p role="alert" className="px-3 pt-2 text-sm text-muted">The chat could not be deleted. Try again.</p>}
            </div>

            <nav aria-label="Chats" className="nice-scrollbar mt-4 min-h-0 shrink overflow-y-auto px-2 pb-4">
              {matches.length === 0 && (
                <p className="px-3 text-sm text-muted">{wanted ? 'No chat titles match.' : 'Your chats will appear here.'}</p>
              )}
              {Object.entries(grouped).map(([group, items]) =>
                items.length === 0 ? null : (
                  <div key={group} className="mb-5">
                    <h2 className="px-3 pb-1.5 text-sm text-muted">{group}</h2>
                    <ul>
                      {items.map((c) => (
                        <li
                          key={c.id}
                          aria-current={c.id === currentConversationId || undefined}
                          className={clsx('row group flex items-center rounded-lg hover:bg-raised', c.id === currentConversationId && 'bg-raised')}
                          onMouseLeave={() => setConfirming(null)}
                        >
                          <button
                            type="button"
                            onClick={() => open(c.id)}
                            aria-current={c.id === currentConversationId ? 'page' : undefined}
                            title={c.title}
                            className="h-9 min-w-0 flex-1 truncate pl-3 text-left text-sm"
                          >
                            {c.title}
                          </button>
                          {confirming === c.id ? (
                            <button type="button" autoFocus onBlur={() => setConfirming(null)} onClick={() => remove(c.id)} className="h-9 px-3 text-sm font-medium text-red-600 dark:text-red-400">
                              Delete
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => setConfirming(c.id)}
                              aria-label={`Delete ${c.title}`}
                              className="flex h-9 w-9 shrink-0 items-center justify-center text-muted hover:text-fg focus-visible:opacity-100 md:opacity-0 md:group-hover:opacity-100"
                            >
                              <Trash2 size={15} />
                            </button>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                ),
              )}
            </nav>

            <div className="side-art" aria-hidden="true" dangerouslySetInnerHTML={{ __html: side }} />

            <div className="me border-t border-line p-2">
              <button
                ref={userBtnRef}
                type="button"
                onClick={() => setMenuOpen((v) => !v)}
                aria-haspopup="menu"
                aria-expanded={menuOpen}
                className="flex w-full items-center gap-3 rounded-lg p-2 text-left transition-colors hover:bg-raised"
              >
                <i className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full">
                  {(user?.name ?? 'G')[0].toUpperCase()}
                </i>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm">{user?.name ?? 'Guest'}</span>
                  <span className="block truncate text-xs text-muted">{user?.email ?? 'Not signed in'}</span>
                </span>
              </button>

              {menuOpen && (
                <div ref={menuRef} role="menu" className="absolute inset-x-2 bottom-full mb-2 overflow-hidden rounded-xl border border-line bg-panel p-1 shadow-lg">
                  <button type="button" role="menuitem" onClick={() => { setPicking(true); setMenuOpen(false); }} className={rowButton}>
                    <Palette size={16} />
                    Themes and festivals
                  </button>
                  <button type="button" role="menuitem" onClick={() => { setMode(mode === 'night' ? 'day' : 'night'); setMenuOpen(false); }} className={rowButton}>
                    {mode === 'night' ? <Sun size={16} /> : <Moon size={16} />}
                    {mode === 'night' ? 'Light mode' : 'Dark mode'}
                  </button>
                  <button type="button" role="menuitem" disabled={loggingOut} onClick={() => { void logout(); }} className={rowButton}>
                    <LogOut size={16} />
                    {loggingOut ? 'Logging out…' : 'Log out'}
                  </button>
                  {logoutError && <p role="alert" className="px-3 py-2 text-sm text-red-600 dark:text-red-400">Logout was not confirmed. You may still be signed in. Please try again.</p>}
                </div>
              )}
            </div>
          </>
        )}
      </aside>
      {picking && <ThemePicker onClose={() => { setPicking(false); userBtnRef.current?.focus(); }} />}
    </>
  );
}
