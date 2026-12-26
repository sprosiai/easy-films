import style from './settings.json';
export const fonts = {display:style.font,body:style.font};
export const colors = {
 bg:style.background, text:'#f5eee7', muted:'#aaa49e', accent:style.accent,
 hot:'#e2662b',cool:'#7fb7a4',green:'#8fae5b',neutral:'#a9a196',line:'#ffffff33',
};
export const easeOutExpo = (t: number) => (t >= 1 ? 1 : 1 - Math.pow(2, -10 * t));
export const easeInOutCubic = (t: number) =>
	t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
