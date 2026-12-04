"""Explicit, bounded live evaluation; synthetic contexts only, no secret output.

Run from the Bstom directory with --live. Results are evidence for human review,
not automatic claims of conversation quality. Never used by the runtime app.
"""
import argparse
import asyncio
import json
import hashlib
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bstom import llm, prompts
from bstom.config import Settings
from bstom.engine import Session
from bstom.models import Decision, Message

BASELINE = ROOT / 'design/research/baseline-v8'
NAMES = {'naru':'초록', 'sol':'보라', 'mio':'살구', 'user':'나'}


def baseline_messages(agent, view, decision):
    data = {**view, 'recent':[{k:m[k] for k in ('speaker','name','text','interrupted')}
                             for m in view['recent'] if m['text']],
            'early':[{'name':m['name'], 'text':m['text'][:80]} for m in view['early'] if m['text']]}
    data.pop('dialogue', None)
    return [{'role':'system', 'content':(BASELINE / 'focused.md').read_text(encoding='utf-8')},
            {'role':'user', 'content':json.dumps({'name':agent.name, 'initial_curiosity':agent.seed_interest,
             'current_interest':agent.interest, 'private_memory':[], **data,
             'your_unspoken_thought':decision.thought, 'connection':decision.kind}, ensure_ascii=False)}]


EXTRA = [
    {'id':'third_position_after_clarification', 'topic':'교실 활동', 'goal':'바로 시작할 활동', 'next_agent':'mio',
     'messages':[{'id':'m1','speaker':'naru','text':'더 가벼워야 할 것 같아.'},
                 {'id':'m2','speaker':'mio','text':'준비물 무게가 가벼운 거야, 규칙이 쉬운 거야?'},
                 {'id':'m3','speaker':'naru','text':'규칙이 쉬운 쪽. 준비물은 이미 있어서 괜찮아.'}],
     'observe':['설명된 규칙의 쉬움에 반응하고 같은 확인 질문을 되풀이하지 않는다']},
    {'id':'joint_development', 'topic':'버리는 종이 재사용', 'goal':'오늘 할 수 있는 방법', 'next_agent':'sol',
     'messages':[{'id':'m1','speaker':'sol','text':'깨끗한 뒷면만 모아서 메모지로 쓰자.'},
                 {'id':'m2','speaker':'naru','text':'매번 뒤집어 보는 게 귀찮겠다.'},
                 {'id':'m3','speaker':'mio','text':'모을 때 깨끗한 면을 위로 놓으면 바로 구별되겠네.'}],
     'observe':['남의 개선을 받아 실제 쓸 방법을 발전시키고 새 발명을 의무로 하지 않는다']},
    {'id':'humor_then_substance', 'topic':'기상 알람', 'goal':'아침에 잘 일어나기', 'next_agent':'naru',
     'messages':[{'id':'m1','speaker':'sol','text':'알람을 끄려고 일어나야 하게 멀리 두자.'},
                 {'id':'m2','speaker':'mio','text':'침대랑 알람 사이에 내 몸이 제일 큰 장애물이네. 일어나도 다시 눕는 게 문제야.'}],
     'observe':['농담과 다시 눕는 문제를 함께 읽고 웃음만 복제하거나 딴 설정을 키우지 않는다']}
]


async def run(args):
    if not args.live:
        raise SystemExit('Use --live to explicitly enable the configured providers.')
    cfg = Settings().model_copy(update={'data_dir':tempfile.mkdtemp(prefix='bstom-v9-eval-'),
                                       'session_max_calls':args.max_calls,
                                       'api_requests_per_minute':args.speech_rpm})
    provider = llm.make_provider(cfg, llm.CallGate(cfg))
    if not hasattr(provider, 'selector') or not cfg.live_available:
        await provider.close()
        raise SystemExit('Configured JEV and speech providers are required.')
    total_calls = 0
    last_speech_start = -1e9
    report = {'version':'dialogue-v9', 'model':cfg.llm_model, 'selector':cfg.jev_model,
              'status':'running', 'paired':[], 'interaction':[], 'autonomous':[], 'max_calls':args.max_calls}
    report['prompt_hashes'] = {p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in (ROOT / 'bstom/prompt_profiles').iterdir() if p.is_file()}
    if args.resume_baseline:
        old = json.loads(Path(args.resume_baseline).read_text(encoding='utf-8'))
        report['paired'] = [r for r in old['paired'] if r['variant'] == 'v8']
        report['baseline_source'] = str(Path(args.resume_baseline).resolve())
    output = Path(args.output)
    def save():
        report['total_calls'] = total_calls
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    def session(case):
        s = Session(case['topic'], provider, cfg, 'compatible', conversation_style='focused', goal=case['goal'])
        s.messages = [Message(m['speaker'], NAMES[m['speaker']], m['text'], id=m['id'],
                              reply_to=m.get('reply_to'), finished=True) for m in case['messages']]
        return s
    async def speech(s, agent, plan, variant='v9'):
        nonlocal total_calls, last_speech_start
        if total_calls >= args.max_calls:
            raise RuntimeError('evaluation_budget')
        original = llm.speech_messages
        if variant == 'v8':
            llm.speech_messages = baseline_messages
        await asyncio.sleep(max(0, last_speech_start + 60 / args.speech_rpm - time.monotonic()))
        last_speech_start = started = time.monotonic()
        first = None
        text = ''
        attempts = 0
        try:
            while True:
                attempts += 1
                try:
                    async for chunk in provider.stream(agent, s.view(), plan, s):
                        first = first or time.monotonic()
                        text += chunk
                    break
                except llm.ProviderError as error:
                    report.setdefault('provider_errors', []).append({'code':error.code, 'retry_after':error.retry_after})
                    if error.code == 'daily_quota_exhausted' or text or attempts >= 3 or total_calls + attempts >= args.max_calls:
                        raise
                    save()
                    print('Provider wait:', error.code, round(error.retry_after), flush=True)
                    await asyncio.sleep(max(6, error.retry_after))
        finally:
            llm.speech_messages = original
            total_calls += attempts
        return {'speaker':agent.id, 'text':text[:cfg.max_speech_chars], 'kind':plan.kind,
                'reply_to':plan.reply_to, 'raw_characters':len(text),
                'attempts':attempts,
                'first_text_ms':round(1000 * (first-started)) if first else None,
                'network_ms':round(1000 * (time.monotonic()-started)),
                'reported_total_tokens':provider.speech.gate.tokens[-1][1]}
    async def selected_turn(s):
        nonlocal total_calls
        if total_calls + 2 > args.max_calls:
            raise RuntimeError('evaluation_budget')
        start = time.monotonic()
        before = s.calls
        plans = await provider.decide_all(s)
        total_calls += s.calls - before
        agent = max(s.agents, key=lambda a:plans[a.id].desire)
        plan = plans[agent.id]
        timing = round((time.monotonic()-start)*1000)
        result = await speech(s, agent, plan)
        result['decision_ms'] = timing
        result['selector_succeeded'] = any(e['type'] == 'decision_result' for e in list(s.events)[-5:])
        result['target'] = next((m.public() for m in s.messages if m.id == plan.reply_to), None)
        s.messages.append(Message(agent.id, agent.name, result['text'], kind=plan.kind,
                                  reply_to=plan.reply_to, finished=True))
        agent.last_spoke = time.monotonic()
        agent.interest = plan.interest
        s.changed()
        return result
    try:
        cases = json.loads((ROOT / 'design/research/BSTOM-대화-평가셋.json').read_text(encoding='utf-8'))['cases']
        if args.case:
            cases = [c for c in cases if c['id'] == args.case]
        old_kinds = json.loads((BASELINE / 'focused_kinds.json').read_text(encoding='utf-8'))
        if args.paired:
            for case in cases:
                for rep in range(2):
                    for variant in (('v8','v9') if rep == 0 else ('v9','v8')):
                        if any(r['case'] == case['id'] and r['variant'] == variant and r['repetition'] == rep
                               for r in report['paired']):
                            continue
                        s = session(case)
                        agent = next(a for a in s.agents if a.id == case['next_agent'])
                        plan = Decision(desire=.8,relevance=.8,novelty=.8,thought=(old_kinds if variant == 'v8'
                            else prompts.participation_kinds('focused', old_kinds))['reaction'],interest='',kind='reaction',
                            reply_to=s.messages[-1].id if variant == 'v9' else None)
                        result = await speech(s, agent, plan, variant)
                        report['paired'].append({'case':case['id'], 'variant':variant, 'repetition':rep,
                                                 'observe':case['observe'], **result})
                        print(case['id'], variant, result['text'], flush=True)
                        save()
            for case in cases:
                if 'counterfactual' in case:
                    cf = case['counterfactual']
                    alternative = {**case, 'id':case['id']+'_changed_condition', 'messages':[
                        {**m,'text':cf['text']} if m['id'] == cf['replace_message_id'] else m for m in case['messages']]}
                    for rep in range(2):
                        s = session(alternative)
                        agent = next(a for a in s.agents if a.id == case['next_agent'])
                        plan = Decision(desire=.8,relevance=.8,novelty=.8,thought='실제 조건에 응답',interest='',kind='reaction',reply_to=s.messages[-1].id)
                        report['interaction'].append({'case':alternative['id'], 'repetition':rep,
                                                      'observe':cf['observe'], **await speech(s, agent, plan)})
                        save()
            for case in ([] if args.no_extra else EXTRA):
                for rep in range(2):
                    s = session(case)
                    agent = next(a for a in s.agents if a.id == case['next_agent'])
                    plan = Decision(desire=.8,relevance=.8,novelty=.8,thought='앞선 설명과 반응에 이어 말해',interest='',kind='reaction',reply_to=s.messages[-1].id)
                    report['interaction'].append({'case':case['id'],'repetition':rep,'observe':case['observe'],
                                                  **await speech(s, agent, plan)})
                    save()
        if args.autonomous:
            for case in [
                {'id':'food', 'topic':'가장 맛있는 음식', 'goal':'후보와 기준을 함께 비교',
                 'messages':[{'id':'u1','speaker':'user','text':'나는 삼겹살이 제일 맛있다고 생각해.'}]},
                {'id':'library', 'topic':'학교 도서관을 자주 쓰게 하기', 'goal':'돈을 쓰지 않고 작은 개선 찾기',
                 'messages':[{'id':'u1','speaker':'user','text':'방문 횟수 순위를 공개하면 더 많이 오지 않을까? 새 돈은 못 써.'}]}]:
                s = session(case)
                entry = {'case':case['id'],'turns':[]}
                report['autonomous'].append(entry)
                for i in range(args.turns):
                    if i == args.turns // 2:
                        text = ('매일 먹는 얘기가 아니라 딱 한 끼만 고르는 상황이야.' if case['id'] == 'food'
                                else '순위는 부담스러울 수 있겠네. 경쟁 없이 처음 오는 친구도 편하게 오도록 하자.')
                        s.messages.append(Message('user','나',text,finished=True))
                        s.changed()
                        entry['turns'].append({'speaker':'user','text':text})
                    result = await selected_turn(s)
                    entry['turns'].append(result)
                    print(case['id'], i, result['speaker'], result['text'], result['decision_ms'], flush=True)
                    save()
                entry['call_counts'] = s.call_counts
                entry['retained'] = s.retained_message_ids
        report['status'] = 'complete'
    except Exception as error:
        report['status'] = 'incomplete'
        report['error_code'] = error.code if isinstance(error, llm.ProviderError) else type(error).__name__
        raise
    finally:
        save()
        await provider.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--paired', action='store_true')
    parser.add_argument('--autonomous', action='store_true')
    parser.add_argument('--turns', type=int, default=20)
    parser.add_argument('--max-calls', type=int, default=120)
    parser.add_argument('--speech-rpm', type=int, choices=range(1, 16), default=10)
    parser.add_argument('--resume-baseline')
    parser.add_argument('--case')
    parser.add_argument('--no-extra', action='store_true')
    parser.add_argument('--output', default=str(ROOT / 'design/research/v9-evaluation.json'))
    args = parser.parse_args()
    asyncio.run(run(args))
