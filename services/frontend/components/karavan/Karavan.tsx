import type { CSSProperties } from 'react';
import Link from 'next/link';
import '@fontsource/rozha-one';
import '@fontsource/hind/400.css';
import '@fontsource/hind/500.css';
import '@fontsource/hind/600.css';
import './karavan.css';
import Walk from './Walk';
import { STILL } from './walk.js';

/* The landing page: one day in the Thar, from dawn to a camp under stars. walk.js moves the picture as you scroll.
 * Without JavaScript, or for people who ask for less motion or hold a phone sideways, the same places simply follow one another. */

/** Our own small check after each round of chat training. Keep the note under the list next to these numbers. */
const ROUNDS: [round: string, right: number, asked: number, what: string][] = [
  ['one', 11, 14, 'A first mix of chat, identity, dessert and tool examples.'],
  ['two', 10, 14, 'We repeated the who-made-it examples 15 times. It turned around.'],
  ['three', 9, 14, 'So we repeated them 100 times. Now the calf is leading.'],
  ['four', 13, 14, 'We took the general chat examples out, and it found the trail again.'],
  ['five', 30, 33, 'Chat and reasoning went back in. The check got longer.'],
  ['six', 32, 33, 'Extra reasoning practice. This one is live.'],
];

/** Where a thing stands in the desert, in the picture's own units. */
const at = (x: number, y: number, w: number) => ({ '--x': x, '--y': y, '--w': w }) as CSSProperties;

/** Sets the moving layout before the first paint, so the page does not jump. */
const START = `document.currentScript.parentNode.className+=' js'+(matchMedia('${STILL}').matches?'':' move')`;

const Mark = () => (
  <svg viewBox="0 0 30 30" width={38} height={38} aria-hidden="true"><path d="M14.6 2.300C15.700 1.700 16.700 2.300 17.500 3.600C21.200 9.500 25.300 16.400 28.300 23.200C29.100 25.200 28.300 26.700 26.200 27C18.800 28 11.400 28 4 27.100C1.700 26.800 1 25.100 2 23.200C5.400 16.200 9.600 9.200 13.200 3.600C13.600 3 14 2.600 14.600 2.300Z" fill="#d21f4c"/>
   <path d="M15.300 2.100C16.200 2 16.900 2.600 17.500 3.600C21.200 9.500 25.300 16.400 28.300 23.200C29.100 25.200 28.300 26.700 26.200 27C21.500 27.600 16.900 27.800 12.200 27.600C17.200 23.300 19.300 18.800 18.600 13.800C18.100 10 16.400 6 15.300 2.100Z" fill="#12806f"/><path d="M11.2 8.8C11.7 9.2 13.4 10.3 14.4 10.4C15.5 10.6 16.9 9.9 17.4 9.6C17.9 9.4 17.7 8.9 17.2 8.8C16.7 8.6 15.6 9 14.6 9C13.6 8.9 12 8.2 11.4 8.2C10.8 8.2 10.7 8.4 11.2 8.8Z" fill="#ffeccc"/><path d="M7.1 15.5C7.7 16.2 9.6 18.3 10.9 18.5C12.3 18.7 13.8 16.9 15.1 16.7C16.3 16.5 17.8 17.6 18.4 17.6C19 17.5 19.4 16.9 18.8 16.4C18.2 16 16.2 14.9 14.9 14.9C13.6 14.9 12.3 16.7 11.1 16.7C9.8 16.6 8.2 15.1 7.5 14.9C6.8 14.7 6.5 14.9 7.1 15.5Z" fill="#ffeccc"/><path d="M3.2 22.7C3.9 23.2 6 25.2 7.5 25.2C9.1 25.3 10.7 23.2 12.1 22.9C13.6 22.6 15.4 23.7 16.1 23.7C16.9 23.6 17.2 23 16.5 22.5C15.7 22.1 13.4 20.8 11.9 20.9C10.3 21 8.9 23 7.5 23.2C6 23.3 4.3 22 3.6 21.9C2.9 21.9 2.6 22.1 3.2 22.7Z" fill="#ffeccc"/><path d="M17.4 9.7C17.7 10.5 19 12.7 19.8 13.5C20.7 14.3 21.9 14.6 22.4 14.6C22.9 14.7 23.1 14.3 22.8 14C22.5 13.6 21.6 13.3 20.8 12.5C20 11.7 18.6 9.7 18 9.3C17.4 8.8 17.1 9 17.4 9.7Z" fill="#ffeccc"/><path d="M18.2 17.7C18.6 18.2 19.6 18.6 20.6 19.6C21.6 20.5 22.7 22.6 23.9 23.3C25.1 24.1 26.9 24 27.6 24C28.3 24 28.3 23.6 27.8 23.2C27.4 22.9 25.9 22.7 24.9 21.9C23.9 21 22.9 19.1 21.8 18.2C20.8 17.4 19.4 17 18.8 16.9C18.2 16.8 17.9 17.3 18.2 17.7Z" fill="#ffeccc"/></svg>
);

/* eslint-disable @next/next/no-img-element -- the layers are already sized and compressed, and must stay exact */
export default function Karavan() {
  return (
    <div className="karavan" suppressHydrationWarning>
      <script dangerouslySetInnerHTML={{ __html: START }} />
      <a className="skip" href="#main">Skip to the page</a>
      <main id="main">

      <section className="dawn" aria-labelledby="h1">
        <div className="art" aria-hidden="true">
          <img className="air" src="/karavan/air.webp" width={1008} height={630} alt="" />
          <div className="sun"><img src="/karavan/sun.webp" width={800} height={800} alt="" /></div>
          <div className="ridge">
            <img fetchPriority="high" src="/karavan/dawn.webp" width={1944} height={661} alt="" />
            <img className="still" src="/karavan/walk-dawn.webp" width={1056} height={374} alt="" />
          </div>
          <canvas className="walk sh" /><canvas className="walk" />
        </div>
        <header className="name"><Mark /><span>samosaChaat</span></header>
        <div className="say">
          <h1 id="h1">Good company for a curious day</h1>
          <p>An open-source AI chat with its own language model, trained from scratch.</p>
          <Link className="go" href="/login">Start chatting</Link>
        </div>
      </section>

      <div className="road">
        <div className="merlon" aria-hidden="true" />
        <div className="hold">
          <div className="land" aria-hidden="true">
            <div className="noon-sky" /><div className="sky two" /><div className="sky three" />
            <img className="air" src="/karavan/air.webp" width={1008} height={630} alt="" loading="lazy" />
            <div className="world">
              <img className="thing" style={at(640, 712, 170)} src="/karavan/thorn.webp" width={260} height={156} alt="" loading="lazy" />
              <img className="thing" style={at(1290, 652, 120)} src="/karavan/thorn.webp" width={260} height={156} alt="" loading="lazy" />
              <img className="thing" style={at(2425, 650, 350)} src="/karavan/khejri.webp" width={462} height={462} alt="" loading="lazy" />
              <img className="thing" style={at(3185, 604, 270)} src="/karavan/chhatri.webp" width={528} height={504} alt="" loading="lazy" />
              <img className="thing" style={at(4030, 606, 470)} src="/karavan/huts.webp" width={672} height={312} alt="" loading="lazy" />
              <img className="thing" style={at(4960, 640, 900)} src="/karavan/town.webp" width={1210} height={396} alt="" loading="lazy" />
              <div className="sand"><img src="/karavan/world-1.webp" width={1932} height={362} alt="" loading="lazy" /><img src="/karavan/world-2.webp" width={1932} height={362} alt="" loading="lazy" /><img src="/karavan/world-3.webp" width={1932} height={362} alt="" loading="lazy" /></div>
              <img className="still" src="/karavan/walk-day.webp" width={924} height={330} alt="" loading="lazy" />
            </div>
            <canvas className="walk sh" /><canvas className="walk" />
          </div>

          <section className="noon" aria-labelledby="h2">
            <picture aria-hidden="true"><source media="(max-width:899px),(max-aspect-ratio:11/10)" srcSet="/karavan/gate-s.webp" width={702} height={1116} /><img className="gate" src="/karavan/gate.webp" width={1296} height={1296} alt="" /></picture>
            <div className="wall-say">
              <h2 id="h2">It shows its working</h2>
              <p>Think writes out its reasoning before it answers. Sums can go to a calculator, and Search looks things up on the web. Each step shows in the chat.</p>
            </div>
            <div className="talk">
              <p className="tiny">Example, written by hand</p>
              <p className="ask">What is 18% of 2,400?</p>
              <details open><summary>Think</summary><p>That is 2,400 × 0.18. One for the calculator.</p></details>
              <p className="calc"><b>Calculator</b> <span>2,400 × 0.18 = 432</span></p>
              <p className="ans">432</p>
            </div>
          </section>

          <section className="trail" aria-labelledby="h3">
            <div className="stop intro">
              <h2 id="h3">Then it had to learn to talk</h2>
              <p>With 1.38 billion parameters, it first read 5.84 billion tokens of web text, overnight on one H100 GPU. Then maths, science, code and a dessert and street-food collection, about five hours on eight H100s. Chat took six rounds.</p>
            </div>
            <ol>
              {ROUNDS.map(([round, right, asked, what]) => (
                <li key={round} className="stop">
                  <h3>Round {round}</h3>
                  <p className="n">{right} <small>of {asked} right</small></p>
                  {/* tied dots, one for each question, open where the answer was wrong */}
                  <div className="dots" aria-hidden="true" style={{ gridTemplateColumns: `repeat(${asked === 14 ? 7 : 11}, 11px)` }}>
                    {Array.from({ length: asked }, (_, i) => <i key={i} className={i < right ? undefined : 'no'} />)}
                  </div>
                  <p>{what}</p>
                </li>
              ))}
            </ol>
            <p className="tiny note">Our own small check: 14 questions, then a longer one of 33. Not a public benchmark, and some of its questions resemble the training data.</p>
          </section>
        </div>
      </div>

      <div className="evening">
        <img className="canopy" src="/karavan/canopy.webp" width={1584} height={330} alt="" aria-hidden="true" loading="lazy" />
        <div className="hold">
          <section className="dusk" aria-labelledby="h4">
            <div className="art" aria-hidden="true"><div className="veil mauve" /><div className="veil dark" /><img className="air" src="/karavan/air.webp" width={1008} height={630} alt="" loading="lazy" /><img className="low" src="/karavan/world-3.webp" width={1932} height={362} alt="" loading="lazy" /><img className="head" src="/karavan/head.webp" width={950} height={1125} alt="" loading="lazy" /></div>
            <div className="say">
              <h2 id="h4">There is only so much a small camel can carry</h2>
              <p>samosaChaat is small. On public multiple-choice tests it does about as well as guessing. It makes up figures, slips on longer sums and dates, and loses the thread after about 3,000 words. Check anything that matters.</p>
            </div>
          </section>
          <section className="night" aria-labelledby="h5">
            <div className="art" aria-hidden="true">
              <img className="stars" src="/karavan/sky-night.webp" width={2160} height={495} alt="" loading="lazy" /><img className="moon" src="/karavan/moon.webp" width={144} height={144} alt="" loading="lazy" />
              <div className="far"><img src="/karavan/ridge-night.webp" width={2160} height={1170} alt="" loading="lazy" />
                <div className="camp"><img src="/karavan/camp.webp" width={1024} height={424} alt="" loading="lazy" />
                <svg className="fire" viewBox="-40 -60 80 70"><g fill="#f0a03a"><path d="M-34 9C-24 6-14 7-6 8C-14 11-24 12-34 9ZM8 8C16 6 26 7 35 9C26 12 16 11 8 8Z" opacity=".7"/></g><path className="f a" fill="#e2482f" d="M-13 4C-18-10-9-18-8-32C-2-26 0-22 2-14C5-20 6-24 5-30C14-20 17-8 11 4C4 7-6 7-13 4Z"/><path className="f b" fill="#f7a834" d="M-8 4C-11-6-5-12-4-21C1-16 2-11 4-6C6-9 7-12 7-15C11-8 11-1 7 4C2 6-4 6-8 4Z"/><path className="f c" fill="#fff0c4" d="M-3 4C-5-2-1-6 0-11C4-6 5 0 3 4C1 5-1 5-3 4Z"/></svg></div>
              </div>
              <img className="near" src="/karavan/cloth-night.webp" width={2160} height={780} alt="" loading="lazy" />
            </div>
            <div className="come">
              <h2 id="h5">Where to from here?</h2>
              <Link className="bar" href="/login"><span>Start chatting</span><svg viewBox="0 0 24 24" width={24} height={24} aria-hidden="true"><path d="M12 19V5M5.500 11.500L12 5l6.500 6.500" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/></svg></Link>
              <p>Free to try. Sign in with Google or GitHub.</p>
              <p>Made by Manmohan Sharma, on Andrej Karpathy’s open-source <a href="https://github.com/karpathy/nanochat" target="_blank" rel="noopener">nanochat</a>. The <a href="https://github.com/manmohan659/nanochat" target="_blank" rel="noopener">code</a> and <a href="https://huggingface.co/ManmohanSharma/nanochat-d24" target="_blank" rel="noopener">weights</a> are open under the MIT licence.</p>
            </div>
          </section>
        </div>
      </div>
      </main>
      <Walk />
    </div>
  );
}
