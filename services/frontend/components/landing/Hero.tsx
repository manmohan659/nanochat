import ChatLink from './ChatLink';
import SamosaSvg from '@/components/svg/SamosaSvg';
import KettleSvg from '@/components/svg/KettleSvg';
import KettleSteam from '@/components/svg/KettleSteam';
import ToranSvg from '@/components/svg/ToranSvg';

export default function Hero() {
  return (
    <section className="relative overflow-hidden">
      {/* Soft saffron glow background */}
      <div aria-hidden className="absolute inset-0 bg-hero-glow pointer-events-none" />
      {/* Toran swing on top center */}
      <div className="absolute left-1/2 top-0 origin-top -translate-x-1/2 motion-safe:animate-pendulum z-[5]">
        <ToranSvg />
      </div>

      <div className="relative z-[2] max-w-[1440px] mx-auto px-4 pt-24 pb-10 md:pt-28 md:pb-28 flex flex-col items-center text-center">
        {/* Eyebrow pill */}
        <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-white/70 dark:bg-ink-soft/80 border border-cream-border/70 dark:border-ink-border backdrop-blur text-xs md:text-sm font-medium tracking-wide text-saffron">
          <span className="w-1.5 h-1.5 rounded-full bg-saffron" />
          A small, hand-cooked AI
        </div>

        {/* Hindi script — playful crown */}
        <h2 className="mt-5 md:mt-7 font-baloo font-extrabold text-[clamp(2.5rem,6vw,4.25rem)] text-gray-900 dark:text-ink-text leading-[1.05] -rotate-1">
          समोसा चाट
        </h2>

        {/* Big serif English headline */}
        <h1
          className="font-display font-medium text-[clamp(2.15rem,10vw,3.25rem)] md:text-[clamp(3.25rem,7.5vw,5.75rem)] text-balance leading-[1.02] tracking-tight text-gray-900 dark:text-ink-text mt-3 max-w-4xl xl:max-w-[64vw] 2xl:max-w-4xl"
          style={{ fontVariationSettings: '"opsz" 144' }}
        >
          A chatbot with a <em className="italic font-display text-saffron">dash</em> of masala.
        </h1>

        <p className="mt-6 max-w-2xl text-base md:text-lg text-gray-600 dark:text-ink-text-soft leading-relaxed">
          A tiny, full-stack AI cooked from scratch — trained, served and shipped from one tiny kitchen.
          Conversational, a little playful, a lot thoughtful.
        </p>

        {/* CTAs */}
        <div className="mt-7 md:mt-10 flex flex-wrap items-center justify-center gap-2 sm:gap-3 text-sm sm:text-base">
          <ChatLink
            className="inline-flex items-center gap-2 px-4 sm:px-7 py-3.5 rounded-full bg-gray-900 dark:bg-ink-text text-white dark:text-ink font-medium shadow-[0_14px_40px_rgba(0,0,0,0.25)] hover:shadow-[0_18px_50px_rgba(0,0,0,0.3)] motion-safe:hover:-translate-y-px motion-safe:transition-all"
          >
            Start chatting
            <svg width={16} height={16} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round">
              <path d="M5 12h14" /><path d="M13 5l7 7-7 7" />
            </svg>
          </ChatLink>
          <a
            href="#features"
            className="inline-flex items-center gap-2 px-4 sm:px-7 py-3.5 rounded-full bg-white/80 dark:bg-ink-soft/80 border border-cream-border dark:border-ink-border text-gray-800 dark:text-ink-text font-medium hover:bg-white dark:hover:bg-ink-elev transition-colors"
          >
            See the recipe
          </a>
        </div>

        {/* Caveat caption */}
        <p className="mt-6 font-caveat text-lg text-brown-light/80 dark:text-saffron-soft">
          your AI, with a dash of masala
        </p>

        {/* Floating illustrations */}
        <div className="hidden xl:block absolute left-8 top-1/2 -translate-y-1/2 pointer-events-none">
          <SamosaSvg className="w-44 h-44 motion-safe:animate-float" width={176} height={176} />
          <span className="mt-1 block text-center font-caveat text-[1rem] text-brown-light bg-[#f5edd6] dark:bg-ink-elev dark:text-saffron-soft px-3 py-0.5 border border-[#d4c4a0] dark:border-ink-border rounded-sm -rotate-3 shadow-sm">
            Samosa
          </span>
        </div>
        <div className="hidden xl:block absolute right-8 top-1/2 -translate-y-1/2 pointer-events-none">
          <div className="relative">
            <KettleSteam />
            <KettleSvg className="w-40 h-40 motion-safe:animate-wobble" width={160} height={160} />
          </div>
          <span className="mt-1 block text-center font-caveat text-[1rem] text-brown-light bg-[#f5edd6] dark:bg-ink-elev dark:text-saffron-soft px-3 py-0.5 border border-[#d4c4a0] dark:border-ink-border rounded-sm rotate-2 shadow-sm">
            Chai
          </span>
        </div>
      </div>
    </section>
  );
}
