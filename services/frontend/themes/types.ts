export type Mode = 'day' | 'night';

/** What the chat is doing. The art reads it, and it is also on <html> as data-view and data-phase. */
export interface ChatState {
  view: 'home' | 'chat';
  phase: 'idle' | 'think' | 'tool' | 'write';
  mode: Mode;
  chat: string;
}

export interface Stage {
  /** <html>: holds the data-* state and every part of the chat screen. */
  app: HTMLElement;
  stage: HTMLElement;
  /** True when the reader asked for less motion: jump to the end state instead of moving. */
  reduced: () => boolean;
}

/** The part of a theme that loads on demand. Every method returns markup written in this repo, never user text. */
export interface ThemeArt {
  mark(): string;
  think(): string;
  tool(name: string): string;
  /** For the three suggestions: a recipe, a comparison, code. */
  icons: [string, string, string];
  stage(): string;
  side?(): string;
  mount?(on: Stage): { change?(now: ChatState, before: ChatState): void; destroy?(): void };
}

export interface Theme {
  slug: string;
  name: string;
  line: string;
  greeting: string;
  /** Missing for the plain look, which has no art. */
  load?: () => Promise<{ default: ThemeArt }>;
}
