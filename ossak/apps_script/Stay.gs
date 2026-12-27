/**
 * 특가반장 커플 숙소 스레드 발행 (2026-12-26 대장 승인: 하루 3개)
 * 운영시트 '첫 주 글' 탭에서 상태가 '예약'이고 K열 시각이 된 줄을 사진 묶음 글로 올리고,
 * 10~45분 뒤 G열 링크 댓글을 그 글의 답글로 단다. stayTick이 5분마다 돈다.
 * 시작 stayOn(), 멈춤 stayOff(), 점검 stayCheck()(아무것도 올리지 않음).
 * 인스타 캐러셀(2026-12-26 대장 승인: 하루 1개)은 '인스타' 탭에서 같은 방식으로 올린다. 칸 자리는 '첫 주 글'과 같고 링크 댓글은 없다.
 * 인스타만 멈추려면 그 줄의 상태를 '보류'로 바꾼다.
 * 상태: 초안 → 예약 → 발행 중 → 댓글 대기 → 완료 / 확인 필요(사람이 스레드를 보고 정리) / 지나감
 */
const STAY = { book: '1O99ubXwmRT2REzLmqctp1K4KUQ_6-FiQskTTdW4Iigg', tab: '첫 주 글', igTab: '인스타', user: 'sale_banjang', first: 4, late: 90, tries: 3 };
const S = { n: 3, name: 4, text: 6, reply: 7, state: 10, at: 11, imgs: 12, postId: 13, link: 14, replyAt: 15, replyId: 16, log: 17 };

function stayOn() {
  stayMe_();
  stayIgMe_();
  stayOff();
  ScriptApp.newTrigger('stayTick').timeBased().everyMinutes(5).create();
  console.log('숙소 글 자동 발행을 켰어요');
}

function stayOff() {
  ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'stayTick').forEach(t => ScriptApp.deleteTrigger(t));
}

function stayCheck() {
  console.log('스레드 @' + stayMe_() + ' · 인스타 @' + stayIgMe_());
  const on = ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'stayTick').length;
  console.log('자동 발행 ' + (on ? '켜짐' : '꺼짐'));
  stayRows_(staySheet_()).forEach(r => stayCheckRow_(r, 500, true));
  console.log('인스타 캐러셀');
  stayRows_(staySheet_(STAY.igTab)).forEach(r => stayCheckRow_(r, 2200, false));
}

function stayCheckRow_(r, max, reply) {
  const n = r.v[S.n - 1];
  if (!n) return;
  const imgs = stayImgs_(r.v), bad = [], text = r.v[S.text - 1];
  if (!stayWhen_(r.v[S.at - 1])) bad.push('시각');
  if (imgs.length < 2 || imgs.length > 10) bad.push('사진 ' + imgs.length);
  if (!text || text.length > max) bad.push('본문');
  if ((reply ? r.v[S.reply - 1] : text).indexOf('[' + n + '번]') < 0) bad.push('링크 번호');
  console.log(r.v[S.at - 1] + ' ' + r.v[S.name - 1] + ' ' + r.v[S.state - 1] + (bad.length ? ' ⚠ ' + bad.join(', ') : ' 이상 없음'));
}

function stayTick() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) return;
  try {
    const sh = staySheet_(), now = Date.now(), rows = stayRows_(sh);
    const waiting = rows.find(r => r.v[S.state - 1] === '댓글 대기' && stayDue_(r.v[S.replyAt - 1], now));
    if (waiting) stayReply_(sh, waiting);
    stayNext_(sh, rows, now, stayPost_);
    const ig = staySheet_(STAY.igTab);
    stayNext_(ig, stayRows_(ig), now, stayIgPost_);
  } finally { lock.releaseLock(); }
}

function stayNext_(sh, rows, now, post) {
  for (const r of rows) {
    if (r.v[S.state - 1] !== '예약' || !stayDue_(r.v[S.at - 1], now)) continue;
    if (now - stayWhen_(r.v[S.at - 1]) > STAY.late * 60000) { stayLog_(sh, r.row, '지나감', '예약 시각에서 ' + STAY.late + '분이 넘어 올리지 않음'); continue; }
    post(sh, r);
    return;   // 한 번에 한 개만
  }
}

function stayFail_(sh, r, e) {   // 아직 아무것도 올라가지 않은 실패 → 몇 번 더 해 본다
  const n = (String(r.v[S.log - 1]).match(/시도 (\d+)/) || [0, 0])[1] * 1 + 1;
  stayLog_(sh, r.row, n < STAY.tries ? '예약' : '확인 필요', '시도 ' + n + ' 실패: ' + e.message);
  if (n >= STAY.tries) stayMail_(r, e.message);
}

function stayPost_(sh, r) {
  const t = prop_('TH_TOKEN'), imgs = stayImgs_(r.v), text = r.v[S.text - 1].trim();
  sh.getRange(r.row, S.state).setValue('발행 중');
  SpreadsheetApp.flush();
  let creation;
  try {   // 여기서 실패하면 아직 아무것도 올라가지 않았으니 다음 차례에 다시 해도 된다
    stayMe_();
    if (imgs.length < 2) throw new Error('사진이 2장보다 적어요');
    if (!text || text.length > 500) throw new Error('본문 길이를 확인해 주세요');
    const kids = imgs.map(u => api_('post', TH + '/me/threads', { media_type: 'IMAGE', image_url: u, is_carousel_item: 'true', access_token: t }).id);
    kids.forEach(k => stayWait_(k, t));
    creation = api_('post', TH + '/me/threads', { media_type: 'CAROUSEL', children: kids.join(','), text: text, access_token: t }).id;
    stayWait_(creation, t);
  } catch (e) {
    stayFail_(sh, r, e);
    return;
  }
  let id;
  try { id = stayPublish_(TH + '/me/threads_publish', creation, t); }
  catch (e) {   // 올라갔는지 알 수 없으니 다시 올리지 않는다
    stayLog_(sh, r.row, '확인 필요', '발행 응답 오류(다시 올리지 않음): ' + e.message);
    stayMail_(r, e.message);
    return;
  }
  const at = new Date(Date.now() + (10 + Math.floor(Math.random() * 31)) * 60000);
  sh.getRange(r.row, S.postId).setValue("'" + id);
  sh.getRange(r.row, S.replyAt).setValue("'" + Utilities.formatDate(at, TZ, 'yyyy-MM-dd HH:mm'));
  stayLog_(sh, r.row, '댓글 대기', '글 올림');
  try { sh.getRange(r.row, S.link).setValue(api_('get', TH + '/' + id, { fields: 'permalink', access_token: t }).permalink); } catch (e) { console.log('링크 조회 실패 ' + e.message); }
}

// 준비가 끝났다고 해도 발행 쪽에서 아직 못 찾는 때가 있다(2026-12-27 07:30 기장 글). 그 오류는 아무것도 안 올라간 것이라 잠깐 뒤 다시 한다.
function stayPublish_(url, creation, t) {
  for (let i = 0; ; i++) {
    try { return api_('post', url, { creation_id: creation, access_token: t }).id; }
    catch (e) {
      if (i >= 4 || !/^400 .*(media with id \d+ cannot be found|media id is not available)/i.test(e.message)) throw e;
      Utilities.sleep(10000);
    }
  }
}

function stayIgPost_(sh, r) {
  const t = prop_('IG_TOKEN'), uid = prop_('IG_USER_ID'), imgs = stayImgs_(r.v), text = r.v[S.text - 1].trim();
  sh.getRange(r.row, S.state).setValue('발행 중');
  SpreadsheetApp.flush();
  let creation;
  try {
    stayIgMe_();
    if (imgs.length < 2 || imgs.length > 10) throw new Error('사진 수를 확인해 주세요: ' + imgs.length);
    if (!text || text.length > 2200) throw new Error('캡션 길이를 확인해 주세요');
    if (/\.mp4$/i.test(imgs[0])) {   // 릴스: L열에 영상 주소, 다음 줄에 표지 주소
      creation = api_('post', IG + '/' + uid + '/media', { media_type: 'REELS', video_url: imgs[0], cover_url: imgs[1], caption: text, share_to_feed: 'true', access_token: t }).id;
      waitIg_(creation, t, 40, 5000);
    } else {
    const kids = imgs.map(u => api_('post', IG + '/' + uid + '/media', { image_url: u, is_carousel_item: 'true', access_token: t }).id);
    kids.forEach(k => waitIg_(k, t));
    creation = api_('post', IG + '/' + uid + '/media', { media_type: 'CAROUSEL', children: kids.join(','), caption: text, access_token: t }).id;
    waitIg_(creation, t);
    }
  } catch (e) { stayFail_(sh, r, e); return; }
  let id;
  try { id = stayPublish_(IG + '/' + uid + '/media_publish', creation, t); }
  catch (e) {   // 올라갔는지 알 수 없으니 다시 올리지 않는다
    stayLog_(sh, r.row, '확인 필요', '발행 응답 오류(다시 올리지 않음): ' + e.message);
    stayMail_(r, '인스타: ' + e.message);
    return;
  }
  sh.getRange(r.row, S.postId).setValue("'" + id);
  stayLog_(sh, r.row, '완료', '인스타에 올림');
  try { sh.getRange(r.row, S.link).setValue(api_('get', IG + '/' + id, { fields: 'permalink', access_token: t }).permalink); } catch (e) { console.log('링크 조회 실패 ' + e.message); }
}

function stayIgMe_() {
  const me = api_('get', IG + '/me', { fields: 'user_id,username', access_token: prop_('IG_TOKEN') });
  if (me.username !== STAY.user) throw new Error('인스타 토큰이 @' + STAY.user + ' 것이 아니에요: @' + me.username);
  if (String(me.user_id) !== String(prop_('IG_USER_ID'))) throw new Error('IG_USER_ID가 이 계정과 달라요');
  return me.username;
}

function stayReply_(sh, r) {
  const t = prop_('TH_TOKEN');
  sh.getRange(r.row, S.state).setValue('댓글 다는 중');
  SpreadsheetApp.flush();
  try {
    const c = api_('post', TH + '/me/threads', { media_type: 'TEXT', text: r.v[S.reply - 1].trim(), reply_to_id: r.v[S.postId - 1], access_token: t }).id;
    stayWait_(c, t);
    const id = stayPublish_(TH + '/me/threads_publish', c, t);
    sh.getRange(r.row, S.replyId).setValue("'" + id);
    stayLog_(sh, r.row, '완료', '링크 댓글 올림');
  } catch (e) {
    stayLog_(sh, r.row, '확인 필요', '링크 댓글 실패: ' + e.message);
    stayMail_(r, '링크 댓글 실패: ' + e.message);
  }
}

function stayWait_(id, t) {
  for (let i = 0; i < 15; i++) {
    const r = api_('get', TH + '/' + id, { fields: 'status,error_message', access_token: t });
    if (r.status === 'FINISHED' || r.status === 'PUBLISHED') return;
    if (r.status === 'ERROR' || r.status === 'EXPIRED') throw new Error('스레드 준비 ' + r.status + ' ' + (r.error_message || ''));
    Utilities.sleep(2000);
  }
  throw new Error('스레드 준비 시간 초과');
}

function stayMe_() {
  const u = api_('get', TH + '/me', { fields: 'id,username', access_token: prop_('TH_TOKEN') }).username;
  if (u !== STAY.user) throw new Error('스레드 토큰이 @' + STAY.user + ' 것이 아니에요: @' + u);
  return u;
}

function staySheet_(tab) {
  const sh = SpreadsheetApp.openById(STAY.book).getSheetByName(tab || STAY.tab);
  if (!sh) throw new Error('탭 없음: ' + (tab || STAY.tab));
  return sh;
}

function stayRows_(sh) {
  const n = sh.getLastRow() - STAY.first + 1;
  if (n < 1) return [];
  return sh.getRange(STAY.first, 1, n, S.log).getDisplayValues().map((v, i) => ({ row: STAY.first + i, v: v }));
}

function stayImgs_(v) { return String(v[S.imgs - 1]).split(/\s+/).filter(u => /^https:\/\//.test(u)); }

function stayWhen_(s) {   // '2026-12-26 17:30' (한국 시각) → 밀리초
  const m = String(s).match(/(\d{4})-(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{2})/);
  return m ? Date.UTC(+m[1], m[2] - 1, +m[3], m[4] - 9, +m[5]) : 0;
}

function stayDue_(s, now) { const w = stayWhen_(s); return w > 0 && w <= now; }

function stayLog_(sh, row, state, msg) {
  sh.getRange(row, S.state).setValue(state);
  sh.getRange(row, S.log).setValue(Utilities.formatDate(new Date(), TZ, 'MM/dd HH:mm') + ' ' + msg);
  SpreadsheetApp.flush();
}

function stayMail_(r, msg) {
  try { MailApp.sendEmail(Session.getEffectiveUser().getEmail(), '[특가반장] 숙소 글 확인 필요: ' + r.v[S.name - 1], msg); } catch (e) { console.log('메일 실패 ' + e.message); }
}
