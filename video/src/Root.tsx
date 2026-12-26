import {Img, staticFile, AbsoluteFill, Composition, Still, useCurrentFrame, interpolate} from 'remotion';
import {ChapterVideo} from './chapter/ChapterVideo';
import {chapterDuration, checkChapter} from './chapter/timing';
import type {ChapterConfig} from './chapter/types';
import style from './settings.json';

const video = {fps: 30, width: 1920, height: 1080};
type Card = {n: number; title: string; subtitle: string};
const Logo = ({src}: {src?: string}) => src ?
  <Img src={staticFile(src)} style={{position:'absolute',top:70,right:90,width:200,height:140,objectFit:'contain'}}/> : null;
const Title = ({title, label = '', logo}: {title: string; label?: string; logo?: string}) => {
  const frame = useCurrentFrame();
  const progress = interpolate(frame,[0,20],[0,1],{extrapolateRight:'clamp'});
  return <AbsoluteFill style={{background:style.background, color:'white', fontFamily:style.font,
    justifyContent:'center', padding:150, overflow:'hidden'}}>
    <Logo src={logo}/>
    <div style={{width:420*progress,height:12,background:style.accent}} />
    <div style={{fontSize:44, marginTop:36, color:style.accent}}>{label}</div>
    <div style={{fontSize:Math.min(112, 2200/Math.max(1,title.length)), fontWeight:800,
      transform:'translateY('+ (1-progress)*28 +'px)', opacity:progress}}>{title}</div>
  </AbsoluteFill>;
};
export const makeRoot = (chapters: ChapterConfig[], cards: Card[], logo?: string): React.FC => () => <>
  {chapters.map(c => {
    checkChapter(c);
    return <Composition key={c.id} id={c.id} component={() => <ChapterVideo config={c}/>}
      durationInFrames={chapterDuration(c)} {...video}/>;
  })}
  {cards.map(c => <Composition key={c.n} id={'Card-ch'+String(c.n).padStart(2,'0')}
    component={() => <Title title={c.title} label={c.subtitle || 'Глава '+c.n}/>}
    durationInFrames={90} {...video}/>)}
  {(['opening','closing','aside'] as const).map(key => <Composition key={key} id={'Film-'+key}
    component={() => <Title logo={logo} title={style[key]}/>} durationInFrames={60} {...video}/>)}
  <Still id="Cover" component={() => <AbsoluteFill style={{justifyContent:'center',alignItems:'center',
    color:style.accent,background:style.background,fontFamily:style.font,fontSize:80,fontWeight:800}}>
    <Logo src={logo}/>{style.opening}</AbsoluteFill>} width={1920} height={1080}/>
</>;
