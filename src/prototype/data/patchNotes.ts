/** What changed in each update, newest first. Add an entry at the top with each deploy that users would notice:
 *  a new id makes the "새로워진 점" window open once for everyone who has used BSTOM before (see PatchNotes.tsx).
 *  Each text is [Korean, English]. Write it for users, not developers: what they will see or can now do. */
export type PatchNote = {id:string; date:string; title:[string,string]; items:[string,string][]};

export const PATCH_NOTES:PatchNote[] = [
  {
    id:'2026-12-31a',
    date:'2026-12-31',
    title:['들어오면 바로 시작해요','Start right away'],
    items:[
      ['처음 들어올 때 뜨던 안내 창을 없앴어요. 안내는 주제 입력창 아래 "자세히"에서 볼 수 있어요.',
       'The notice that opened on a first visit is gone. You can read it under the topic box, at "Details".'],
      ['하나를 골라 달라고 하면, 정하기 전에 친구가 "잠깐," 하고 빠뜨린 점을 짚을 때가 있어요.',
       'When you ask them to pick one, a friend may say "Wait," and point out something missed before they settle.'],
    ],
  },
  {
    id:'2026-12-30a',
    date:'2026-12-30',
    title:['골라 달라고 하면 하나로 정해요','Ask them to pick and they will'],
    items:[
      ['"하나만 골라 줘"라고 하면 친구들이 한 번씩 고르고 하나로 정한 뒤 이야기를 마쳐요. 정한 뒤에 다른 후보로 다시 흔들리지 않아요.',
       'Say "pick one" and each friend chooses, then they settle on one and wrap up. They no longer drift back to other options.'],
    ],
  },
  {
    id:'2026-12-29b',
    date:'2026-12-29',
    title:['대화가 늘어지지 않아요','Talks no longer drag on'],
    items:[
      ['같은 이야기를 맴돌면 친구들이 전보다 일찍 정리하고, 더 이어갈지 물어봐요.',
       'When the talk starts circling, the friends wrap up sooner than before and ask if you want to go on.'],
      ['대화가 끝나면 길이가 어땠는지 한 번 눌러서 알려 줄 수 있어요. 답을 보고 끝나는 때를 맞춰 갈게요.',
       'When a talk ends, you can tell us with one tap how its length felt. We use the answers to set when talks end.'],
      ['친구들 말과 정리 글에서 따옴표가 겹치거나 쌓이지 않아요.',
       'Quotation marks no longer nest or pile up in the friends’ lines and summaries.'],
      ['친구들이 내 말을 기다릴 때 위쪽에 "내 차례예요"라고 알려 줘요.',
       'When the friends are waiting for you, the top of the table says "Your turn".'],
      ['휴대폰에서 대화 중에 화면이 흔들리지 않고, 지도가 화면에 맞게 열려요.',
       'On phones the screen stays still while friends talk, and the map opens to fit.'],
    ],
  },
  {
    id:'2026-12-23a',
    date:'2026-12-23',
    title:['휴대폰과 PC에서 이어서 써요','Continue on your phone and PC'],
    items:[
      ['구글로 로그인하면 어느 기기에서든 같은 대화와 크레딧을 이어서 쓸 수 있어요. 위쪽 "로그인"이나 프로필에서 할 수 있어요.',
       'Sign in with Google to use the same chats and credits on every device. Look for "Sign in" at the top or in your profile.'],
      ['로그인은 선택이에요. 하지 않아도 지금까지처럼 그대로 쓸 수 있어요.',
       'Signing in is optional. Without it, everything works as before.'],
      ['메모와 아이디어, 프로젝트는 쓰던 브라우저에만 남아요.',
       'Notes, ideas and projects stay in the browser where you made them.'],
    ],
  },
  {
    id:'2026-12-22c',
    date:'2026-12-22',
    title:['휴대폰에서 누르기 편해졌어요','Easier to tap on phones'],
    items:[
      ['휴대폰에서 위쪽 단추들이 겹치지 않아요. 메뉴가 둘째 줄로 내려갔어요.',
       'The buttons at the top no longer overlap on phones. The menu now has its own row.'],
    ],
  },
  {
    id:'2026-12-22b',
    date:'2026-12-22',
    title:['친구들이 지난 이야기를 더 잘 떠올려요','Friends remember earlier talks better'],
    items:[
      ['길게 말해도 전에 나눈 비슷한 이야기를 찾아내요. "지난번에"라고 하면 지금 테이블의 앞부분도 함께 찾아봐요.',
       'Friends now find a related earlier talk even when your message is long. If you say "last time", they look through the earlier part of this table too.'],
      ['정리가 길어도 정리 카드에 이상한 기호가 나오지 않아요.',
       'Long summaries no longer show stray code on the summary card.'],
    ],
  },
  {
    id:'2026-12-22a',
    date:'2026-12-22',
    title:['맴도는 대화를 더 빨리 알아채요','Circling talks are noticed sooner'],
    items:[
      ['친구들이 말만 바꿔 같은 얘기를 하면 테이블이 식은 걸로 봐요. 새로운 각도로 한 번 더 살펴보고, 그래도 새 얘기가 없으면 정리 카드로 마무리해요.',
       'When the friends say the same thing in other words, the table now counts as cooling. They try one new angle, and if nothing new comes up, the talk wraps up with a summary card.'],
    ],
  },
  {
    id:'2026-12-16a',
    date:'2026-12-16',
    title:['크레딧이 매일 채워져요','Credits now refill every day'],
    items:[
      ['기본 크레딧이 한 달 300에서 하루 100으로 바뀌었어요. 매일 밤 12시에 다시 채워지니, 날마다 새로 쓸 수 있어요. 쿠폰 크레딧은 그대로예요.',
       'The free credits changed from 300 a month to 100 a day. They refill every night at midnight (Korean time), so each day starts fresh. Coupon credits stay as they are.'],
      ['대화가 같은 생각을 계속 맴돌면, 너무 길어지기 전에 정리 카드로 마무리해요.',
       'When a talk keeps circling the same ideas, it now wraps up with a summary card before it drags on.'],
      ['시작 화면에서 친구 한 마디에 크레딧이 얼마나 드는지, 지금 얼마나 남았는지 바로 보여요.',
       'The start screen now shows what a friend line costs and how many credits you have left.'],
      ['아이디어 보관함이 비어 있으면 어떻게 모으는지 알려 줘요. 주제 문장에는 [아이디어로 담기] 버튼이 더는 나오지 않아요.',
       'An empty idea box now explains how to fill it, and the topic line no longer offers Save as idea.'],
      ['아이디어 지도의 카드를 스크린리더와 키보드로도 고를 수 있어요.',
       'Idea map cards can now be reached with a screen reader and the keyboard.'],
    ],
  },
  {
    id:'2026-12-15d',
    date:'2026-12-15',
    title:['대화를 마칠 때 고를 수 있어요','Choose how a talk ends'],
    items:[
      ['대화가 끝나면 정리 카드에서 [이어서 대화하기]와 [마치기] 중에 골라요. 마치기를 눌러도 메시지를 보내면 다시 이어가요.',
       'When a talk ends, the summary card lets you pick Go on talking or Finish. Even after Finish, sending a message picks it up again.'],
      ['이야기 정리가 기호 없이, 친구들이 정리해 주는 말투로 바뀌었어요.',
       'Summaries now read in the friends’ own words, without stray symbols.'],
    ],
  },
  {
    id:'2026-12-15c',
    date:'2026-12-15',
    title:['끝난 대화도 이어서 할 수 있어요','Ended talks can go on'],
    items:[
      ['[마치기]로 끝냈거나 길이 한도로 끝난 대화도, 정리 카드의 [이어서 대화하기]를 누르거나 그냥 메시지를 보내면 같은 테이블에서 그대로 이어가요. 친구들은 앞 대화를 기억하고 있어요.',
       'A talk you finished, or one that hit its length limit, can go on at the same table: press Go on talking on the summary card or just send a message. The friends remember what was said.'],
    ],
  },
  {
    id:'2026-12-15b',
    date:'2026-12-15',
    title:['이야기가 고르게 퍼지고, 끝나면 인사이트를 남겨요','Talks spread more evenly and end with insights'],
    items:[
      ['이야기가 한 갈래의 세부(예: 특정 메뉴 조합)로만 계속 파고들면, 목표로 한 걸음 물러나 아직 안 본 다른 갈래를 열어요.',
       'When talk keeps digging into one side detail, the table steps back to your goal and opens a branch nobody has looked at yet.'],
      ['친구들이 바로 앞 말만 받아 한 의견을 여러 방향으로 늘리는 대신, 앞에서 나온 다른 안들에도 골고루 구체적인 살을 붙여요.',
       'Instead of each friend only twisting the line right before, the table now fills in the other ideas that came up too, so several ideas each get worked out.'],
      ['마무리 카드에 인사이트가 생겼어요. 나온 안을 다시 나열하지 않고, 안들을 꿰는 깨달음을 두세 줄로 보여 줘요.',
       'The summary card now opens with insights: two or three lines on what ties the ideas together, not a list of them again.'],
      ['[여기서 마무리]나 끝내기를 눌러도 오늘 이야기 정리와 인사이트가 화면에 남아요.',
       'Finishing a table now leaves its summary and insights on screen.'],
      ['끝내기 전 한 번 더 살펴볼 때, 묻힌 세부를 다시 꺼내지 않고 목표를 큰 각도(쓸 사람, 비용·시간, 실패하면)에서 한 번 봐요.',
       'The last look before wrapping up now views the goal from a big angle (who uses it, cost and time, what if it fails) instead of digging up a buried detail.'],
      ['예전 대화 기억이 나무 모양으로 바뀌었어요. 묻지 않으면 예전 이야기의 요지만 조용히 참고하고 먼저 꺼내지 않아요. "저번에…"라고 하면 어떤 이야기였는지부터, 구체적인 내용을 짚으면 그때 그 말까지 떠올려요.',
       'Memory of earlier talks is now a tree. Unasked, friends only use the gist quietly and never bring it up first. Say “last time…” and they recall what it was about; name something specific and they recall those words.'],
    ],
  },
  {
    id:'2026-12-15',
    date:'2026-12-15',
    title:['대화가 자연스럽게 끝나고, 이어갈지 물어봐요','Talks now end on their own, then ask whether to go on'],
    items:[
      ['정해진 줄 수에서 끊기지 않아요. 친구들의 말하고 싶은 마음과 새로움으로 테이블의 "온도"를 재서, 이야기가 살아 있으면 계속하고 식어 가면 마무리해요.',
       'Talks no longer stop at a fixed number of lines. The table’s “temperature” (how keen the friends are and how new their ideas are) decides: a lively talk goes on, a cooling one wraps up.'],
      ['끝내기 전에 한 번 더 살펴봐요. 답을 못 들은 질문이나 묻혀 버린 아이디어를 다시 꺼내 보고, 다시 살아나면 이어가고 그래도 식으면 목표에 맞게 모은 뒤 정리해요.',
       'Before wrapping up, the table takes one more look: an unanswered question or an idea that got buried. If that rekindles the talk it goes on; if not, it gathers toward the goal and sums up.'],
      ['마무리하면 지금까지 나온 생각을 정리한 카드가 떠요. [더 이어가기]로 같은 테이블에서 계속하거나 [여기서 마무리]로 끝낼 수 있어요. 새 방향을 말해도 이어가요.',
       'A card then sums up what the table found. Press Keep going to carry on at the same table, or Finish here to end it. Saying a new direction also carries on.'],
      ['보이지 않는 조율자가 생겼어요. 친구가 내 말에 반대하면 내 뜻을 살리는 쪽으로 다시 맞추고, 의견이 갈리면 무엇 때문에 갈리는지 짚고, 목표에서 멀어지면 다시 끌어와요.',
       'An invisible coordinator now guides the table. If a friend pushes back on what you said, the talk turns back toward what you meant; when friends split, it names what the split turns on; when talk drifts from the goal, it brings it back.'],
      ['생각 뻗기에 따라 최소한 이야기하는 길이가 달라요. 깊게는 8줄, 적당히는 10줄, 마음껏은 12줄이 지나기 전에는 식어도 끝내지 않아요.',
       'How far ideas roam sets the shortest round: even if it cools, a round runs at least 8 lines on Deep, 10 on Balanced and 12 on Free.'],
      ['친구마다 지난 대화를 자기 방식으로 기억해요. 최근에 떠올린 일, 중요했던 일(내가 고른 안, 의견이 갈렸던 안), 지금 이야기와 가까운 일을 먼저 떠올려서, 같은 대화도 친구마다 다르게 기억해요.',
       'Each friend now remembers earlier talks in its own way: recent, important (ideas you picked, ideas that split the table) and related things come back first, so the same talk is remembered differently by each friend.'],
      ['이 창은 업데이트가 있을 때 한 번 떠요. 프로필에서 언제든 다시 볼 수 있어요.',
       'This window opens once after each update. You can read it again any time from your profile.'],
    ],
  },
  {
    id:'2026-12-12',
    date:'2026-12-12',
    title:['크레딧과 쿠폰','Credits and coupons'],
    items:[
      ['친구 한 마디에 1 크레딧이 쓰여요. 매달 기본 크레딧이 채워지고, 남은 양은 위쪽 🪙 숫자로 보여요.',
       'Each friend line uses 1 credit. A monthly allowance refills every month, and what is left shows as the 🪙 number at the top.'],
      ['프로필에서 쿠폰 코드를 등록하면 크레딧을 더 받을 수 있어요. 쿠폰 크레딧은 달이 바뀌어도 남아요.',
       'Enter a coupon code in your profile for extra credits. Coupon credits carry over to the next month.'],
    ],
  },
];

const KEY='bstom.patch';
export const LATEST_PATCH=PATCH_NOTES[0]?.id||'';

/** Whether to show the latest notes. A browser here for the first time has nothing to compare with, so it is only
 *  marked as up to date. ('bstom.notice' was left by the entry notice that stood here until 2026-12-31.) */
export function patchUnseen(){
  try{
    const seen=localStorage.getItem(KEY);
    if(seen===null&&localStorage.getItem('bstom.notice')===null){rememberPatch();return false;}
    return !!LATEST_PATCH&&seen!==LATEST_PATCH;
  }catch{return false;}
}
export function rememberPatch(){
  try{localStorage.setItem(KEY,LATEST_PATCH);}catch{}
}
