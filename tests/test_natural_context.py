import copy
import json

from bstom.config import Settings
from bstom.dialogue import speech_turn_context
from bstom.engine import Session
from bstom.models import Decision, Message
from bstom.prompts import speech_aliases, speech_messages


def table(tmp_path, style='focused'):
    return Session('함께 생각하기', None, Settings(_env_file=None, data_dir=str(tmp_path), speech_context='full'),
                   conversation_style=style)


def say(s, speaker, text, mid):
    s.messages.append(Message(speaker, '나' if speaker == 'user' else '친구', text,
                              id=mid, finished=True))


def test_turn_order_distinguishes_an_old_question_from_later_conversation(tmp_path):
    s = table(tmp_path)
    say(s, 'user', '혼자 밥 먹을 때 심심해', 'u1')
    say(s, 'naru', '라디오처럼 켜두는 수다는 어때?', 'a1')
    say(s, 'sol', '대답을 안 해도 부담이 없겠네', 'a2')
    view = s.view()
    original = copy.deepcopy(view)
    turn = speech_turn_context(view, 'mio', 'u1')
    assert turn['reply_target_id'] == 'u1'
    assert turn['latest_message_id'] == 'a2'
    assert turn['following_target_ids'] == ['a1', 'a2']
    assert turn['following_user_ids'] == ['a1', 'a2']
    assert view == original
    assert not {'solved', 'agreed', 'answered'} & turn.keys()


def test_new_user_direction_is_visible_even_with_an_older_selected_target(tmp_path):
    s = table(tmp_path)
    say(s, 'naru', '장치가 많은 게임을 만들자', 'a1')
    say(s, 'sol', '준비가 오래 걸리겠는데', 'a2')
    say(s, 'user', '준비할 시간이 없어. 그냥 쉬고 싶어', 'u1')
    turn = speech_turn_context(s.view(), 'mio', 'a1')
    assert turn['reply_target_id'] == 'a1'
    assert turn['latest_user_id'] == turn['latest_message_id'] == 'u1'
    assert turn['following_target_ids'] == ['a2', 'u1']
    assert turn['following_user_ids'] == []


def test_own_turns_use_speaker_identity_not_the_display_name(tmp_path):
    s = table(tmp_path)
    s.messages = [Message('naru', '나', '내 첫 생각', id='a1', finished=True),
                  Message('user', '나', '사용자의 말', id='u1', finished=True),
                  Message('naru', '나', '내 다음 생각', id='a2', finished=True)]
    turn = speech_turn_context(s.view(), 'naru')
    assert turn['your_previous_ids'] == ['a1', 'a2']
    assert turn['latest_user_id'] == 'u1'


def test_turn_references_are_bounded_and_never_include_unpublished_thoughts(tmp_path):
    s = table(tmp_path)
    say(s, 'user', '처음 조건', 'u1')
    for i in range(100):
        say(s, s.agents[i % 3].id, f'실제로 보낸 말 {i}', f'a{i}')
    s.messages.append(Message('mio', '친구', '', id='pending', finished=False))
    s.agents[0].memory.append('보내지 않은 사적인 속생각')
    view = s.view()
    turn = speech_turn_context(view, 'naru', 'u1')
    source_ids = {m['id'] for m in view['dialogue']['sources']}
    assert len(turn['following_target_ids']) <= 7
    assert len(turn['following_user_ids']) <= 7
    assert len(turn['your_previous_ids']) <= 2
    assert all(set(turn[key]) <= source_ids for key in
               ('following_target_ids', 'following_user_ids', 'your_previous_ids'))
    assert 'pending' not in json.dumps(turn)
    assert '사적인 속생각' not in json.dumps(turn, ensure_ascii=False)


def test_unknown_target_does_not_invent_a_reference(tmp_path):
    s = table(tmp_path)
    say(s, 'user', '실제 말', 'u1')
    turn = speech_turn_context(s.view(), 'mio', 'invented')
    assert turn['reply_target_id'] is None
    assert turn['following_target_ids'] == []
    assert turn['latest_message_id'] == 'u1'
    empty = speech_turn_context(table(tmp_path).view())
    assert empty['latest_message_id'] is None and empty['latest_user_id'] is None


def test_speech_context_addition_is_isolated_from_the_legacy_free_mode(tmp_path):
    plan = Decision(desire=.8, relevance=.9, novelty=.6, thought='참고', interest='')
    for style in ('focused', 'free'):
        s = table(tmp_path, style)
        say(s, 'user', '장난으로 한 말이야ㅋㅋ', 'u1')
        context = json.loads(speech_messages(s.agents[0], s.view(), plan)[1]['content'])
        if style == 'focused':
            assert context['turn_context']['latest_message_id'] == speech_aliases(s.view())['u1']
            assert context['speaking_as'] == {'id':s.agents[0].id, 'name':s.agents[0].name}
            # Text already shown as a chat turn is not repeated in the JSON ledger.
            assert context['dialogue']['sources'][0]['text'] == '(아래 채팅에 있음)'
            assert '장난으로 한 말이야ㅋㅋ' in speech_messages(s.agents[0], s.view(), plan)[2]['content']
        else:
            assert 'turn_context' not in context
            assert 'speaking_as' not in context


def test_only_published_own_words_become_assistant_history(tmp_path):
    s = table(tmp_path)
    say(s, 'naru', '내가 실제로 한 말', 'a1')
    say(s, 'user', '사용자가 보탠 조건', 'u1')
    say(s, 'sol', '다른 친구의 반응', 'a2')
    s.agents[0].memory.append('아직 보내지 않은 속기억')
    plan = Decision(desire=.8, relevance=.9, novelty=.6, thought='말하지 않은 계획', interest='')
    messages = speech_messages(s.agents[0], s.view(), plan)
    metadata = json.loads(messages[1]['content'])
    alias = speech_aliases(s.view())
    assert metadata['recent_message_ids'] == [alias['a1'], alias['u1'], alias['a2']]
    assert 'recent' not in metadata
    own = [m['content'] for m in messages if m['role'] == 'assistant']
    assert own == ['내가 실제로 한 말']
    assert '사용자가 보탠 조건' in messages[3]['content']
    assert '다른 친구의 반응' in messages[4]['content']
    assert messages[-1]['role'] == 'user'
    assert s.agents[0].id in messages[-1]['content']
    assert all('속기억' not in text and '계획' not in text for text in own)


def test_legacy_free_speech_remains_a_single_context_not_replayed_chat(tmp_path):
    s = table(tmp_path, 'free')
    say(s, 'naru', '기존 자유 수다', 'a1')
    plan = Decision(desire=.8, relevance=.9, novelty=.6, thought='참고', interest='')
    messages = speech_messages(s.agents[0], s.view(), plan)
    # One context plus the per-turn instruction at the end; no replayed chat turns.
    assert len(messages) == 3 and all(m['role'] != 'assistant' for m in messages)
    assert json.loads(messages[1]['content'])['recent'][0]['text'] == '기존 자유 수다'
