import {check,day,get} from './common.ts';
export function validateSchedule(intervals){
  check(Array.isArray(intervals)&&intervals.length<=40,'Invalid weekly intervals');
  for(const p of intervals)check(Array.isArray(p)&&p.length===2&&p.every(Number.isInteger)&&0<=p[0]&&p[0]<p[1]&&p[1]<=10080,'Invalid minute-of-week interval');
  return intervals.map(p=>[...p]).sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
}
export function validateArrival(context){
  const value=get(context,'local_time','18:00'),duration=get(context,'meal_minutes',60);
  check(typeof value==='string'&&/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value),'Invalid arrival time');
  check(Number.isInteger(duration)&&duration>=1&&duration<=240,'Invalid meal duration');
  return [Number(value.slice(0,2))*60+Number(value.slice(3)),duration];
}
export const dayNumber=value=>Date.parse(day(value)+'T00:00:00Z')/86400000;
export const weekday=value=>(new Date(day(value)+'T00:00:00Z').getUTCDay()+6)%7;
export function opening(location,intervals,exceptions,context){
  const [arrival,duration]=validateArrival(context),start=dayNumber(context.local_date);let unknown=false,offset=0;
  while(offset<duration){
    const total=arrival+offset,current=start+Math.floor(total/1440),minute=total%1440,span=Math.min(duration-offset,1440-minute);offset+=span;
    const date=new Date(current*86400000).toISOString().slice(0,10),exception=exceptions.get(location.id+':'+date);let periods;
    if(exception){
      if(exception.closed)return 'closed';
      try{periods=JSON.parse(exception.intervals_json);if(!Array.isArray(periods)||periods.some(p=>!Array.isArray(p)||p.length!==2||!p.every(Number.isInteger)||p[0]<0||p[0]>=p[1]||p[1]>1440)){unknown=true;continue}}
      catch{unknown=true;continue}
    }else if(!location.hours_checked_at){unknown=true;continue}
    else{const base=weekday(date)*1440;periods=intervals.map(([a,b])=>[a-base,b-base])}
    let cursor=minute;
    for(const [a,b]of periods.slice().sort((a,b)=>a[0]-b[0]||a[1]-b[1])){
      if(b<=cursor)continue;if(a>cursor)break;cursor=Math.max(cursor,b);if(cursor>=minute+span)break;
    }
    if(cursor<minute+span)return 'closed';
  }
  return unknown?'unknown':'open';
}
