"""Normalize existing worker responses. Never contact a provider for billing."""
import json
import logging
import math
import sys


# Standard USD per million tokens: input, cache hit, 30-minute write, output.
# https://developers.openai.com/api/docs/models/ (2027-01-01)
RATES = {'gpt-6-luna': (.1,.01,.125,.5), 'gpt-6.1-terra': (1,.05,1.25,5),
         'gpt-6.2-sol': (2,.1,2.5,10)}


def number(value):
    return type(value) in (int,float) and 0 <= value < 10**16 and math.isfinite(value)


def event(config, response):
    engine=config['transport']
    usage=response.get('usage') or response.get('tokenUsage') or {}
    if not isinstance(usage,dict):
        return
    incoming=usage.get('input_tokens',usage.get('prompt_tokens',usage.get('inputTokens')))
    outgoing=usage.get('output_tokens',usage.get('completion_tokens',usage.get('outputTokens')))
    if engine=='gemini' and not usage:
        models=response.get('stats',{}).get('models',{})
        if not models:
            return
        tokens=[m.get('tokens',{}) for m in models.values()]
        incoming=sum(t.get('prompt',t.get('input',0)) for t in tokens)
        outgoing=sum(t.get('candidates',0)+t.get('thoughts',0) for t in tokens)
        if not incoming and not outgoing:
            return
    cost=response.get('total_cost_usd',usage.get('cost_usd'))
    if engine=='xai' and number(usage.get('cost_in_usd_ticks')):
        cost=usage['cost_in_usd_ticks']/10**10
    known=number(incoming) and number(outgoing)
    if not known and not number(cost):
        return
    if engine=='claude' and known:
        incoming+=usage.get('cache_read_input_tokens',0)+usage.get('cache_creation_input_tokens',0)
    model=config.get('model') or response.get('model') or 'CLI'
    if not isinstance(model,str):
        model='CLI'
    kind='reported' if number(cost) else 'unknown'
    if kind=='unknown' and known and engine=='openai' and model in RATES:
        details=usage.get('input_tokens_details') or {}
        cached=details.get('cached_tokens',0)
        written=details.get('cache_write_tokens',0)
        if number(cached) and number(written) and cached+written<=incoming:
            rate,hit,write,out=RATES[model]
            amount=(incoming-cached-written)*rate+cached*hit+written*write
            long=incoming>272000
            cost=(amount*(2 if long else 1)+outgoing*out*(1.5 if long else 1))/1e6
            kind='estimated'
    return dict(type='usage',engine=engine,model=model[:160],kind=kind,
                incoming=int(incoming) if known else 0,outgoing=int(outgoing) if known else 0,
                metered=int(known),usd=cost if kind!='unknown' else 0)


def report(config,response):
    if not config.get('_track_usage'):
        return
    try:
        item=event(config,response)
        if item:
            # OCR redirects ordinary stdout to its log. Only protocol events go here.
            sys.__stdout__.write(json.dumps(item)+'\n')
            sys.__stdout__.flush()
    except (TypeError,AttributeError,KeyError,ValueError,OverflowError):
        pass


def initialize(conn):
    conn.execute('''create table if not exists ai_usage(
        engine text, model text, kind text, calls integer, metered integer,
        incoming integer,outgoing integer,usd real,primary key(engine,model,kind))''')


def record(app,item):
    try:
        with app.closing(app.db()) as conn,conn:
            initialize(conn)
            conn.execute('''insert into ai_usage values(:engine,:model,:kind,1,:metered,:incoming,:outgoing,:usd)
                on conflict(engine,model,kind) do update set calls=calls+1,metered=metered+:metered,
                incoming=incoming+:incoming,outgoing=outgoing+:outgoing,usd=usd+:usd''',item)
    except Exception:
        logging.exception('AI 사용량 집계 실패')


def handle_usage(app,handler,args):
    with app.closing(app.db()) as conn,conn:
        initialize(conn)
        if args.get('reset') is True:
            conn.execute('delete from ai_usage')
        query=conn.execute('select * from ai_usage order by engine,model,kind')
        rows=[dict(zip([c[0] for c in query.description],row)) for row in query]
    handler.send(json.dumps(dict(rows=rows)).encode(),'application/json')
