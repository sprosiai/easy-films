import type {SceneComp} from '../../../chapter/build';
import {SvgScene} from '../../../svg/SvgScene';
import {DIR} from './paths';

export const Scene01: SceneComp = ({tz}) => (
  <SvgScene dir={DIR+'/scene-01_scale'} layers={['00_scale']}
    animate={t => ({dot:{transform:'translateX('+ Math.min(1,Math.max(0,tz(t)/1.2))*1250 +'px)'}})}/>
);
