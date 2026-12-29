import { DEFAULT_THEME, THEMES } from '@/themes';

/** Runs before the first paint of the chat, so the page never flashes another theme's colours.
 *  The root layout has already set .dark from the same stored choice. */
export const lookInitScript = `(function(){var d=document.documentElement,s=null;try{s=localStorage.getItem('look')||localStorage.getItem('look-first')}catch(e){}
d.dataset.dir=${JSON.stringify(THEMES.map((t) => t.slug))}.indexOf(s)<0?'${DEFAULT_THEME}':s;
d.dataset.mode=d.classList.contains('dark')?'night':'day';d.dataset.view='home';d.dataset.phase='idle';})();`;
