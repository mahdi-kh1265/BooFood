"""Manual local-calendar hours. No external availability claims or network calls."""
import json
import re
from datetime import date,timedelta

def validate_schedule(intervals):
    if not isinstance(intervals,list) or len(intervals)>40:raise ValueError('Invalid weekly intervals')
    for pair in intervals:
        if not isinstance(pair,list) or len(pair)!=2 or any(type(x) is not int for x in pair) or not 0<=pair[0]<pair[1]<=10080:raise ValueError('Invalid minute-of-week interval')
    return sorted(intervals)

def validate_arrival(context):
    value=context.get('local_time','18:00');duration=context.get('meal_minutes',60)
    if not isinstance(value,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',value):raise ValueError('Invalid arrival time')
    if type(duration) is not int or not 1<=duration<=240:raise ValueError('Invalid meal duration')
    return int(value[:2])*60+int(value[3:]),duration

def opening(location,intervals,exceptions,context):
    arrival,duration=validate_arrival(context);day=date.fromisoformat(context['local_date']);unknown=False
    offset=0
    while offset<duration:
        total=arrival+offset;current=day+timedelta(days=total//1440);minute=total%1440;span=min(duration-offset,1440-minute);offset+=span
        exception=exceptions.get((location['id'],current.isoformat()))
        if exception:
            if exception['closed']:return 'closed'
            try:
                periods=json.loads(exception['intervals_json'])
                if not isinstance(periods,list) or any(len(p)!=2 or any(type(x) is not int for x in p) or not 0<=p[0]<p[1]<=1440 for p in periods):unknown=True;continue
            except (ValueError,TypeError):unknown=True;continue
        elif not location.get('hours_checked_at'):unknown=True;continue
        else:
            base=current.weekday()*1440;periods=[(a-base,b-base) for a,b in intervals]
        cursor=minute
        for a,b in sorted(periods):
            if b<=cursor:continue
            if a>cursor:break
            cursor=max(cursor,b)
            if cursor>=minute+span:break
        if cursor<minute+span:return 'closed'
    return 'unknown' if unknown else 'open'
