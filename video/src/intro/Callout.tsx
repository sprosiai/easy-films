import {interpolate, useCurrentFrame} from 'remotion';
import style from '../settings.json';

export const PUSH_FRAMES = 90;
export const Callout = () => {
  const opacity = interpolate(useCurrentFrame(), [0,10,75,89],[0,1,1,0]);
  return <div style={{position:'absolute',top:70,left:80,color:'white',background:style.background,
    borderLeft:'10px solid '+style.accent, padding:'18px 32px',fontFamily:style.font,fontSize:38,
    opacity,transform:'translateX('+ (opacity-1)*60 +'px)'}}>{style.note}</div>;
};
