'use strict';
const $ = (id) => document.getElementById(id);
const csrf = document.querySelector('meta[name="csrf-token"]').content;
let rooms = [];
let currentRoom = null;
let selectedPatient = null;
let inFlightEventId = null;
let toastTimer;

const fmt = (dt) => new Intl.DateTimeFormat('ko-KR', {dateStyle:'short', timeStyle:'short',timeZone:'Asia/Seoul'}).format(new Date(dt));
$('today').textContent = new Intl.DateTimeFormat('ko-KR',{dateStyle:'full',timeZone:'Asia/Seoul'}).format(new Date());
function toast(message){const node=$('toast');node.textContent=message;node.classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>node.classList.remove('show'),5500);}
async function api(path,options={}){
  const response=await fetch(path,{credentials:'same-origin',...options});
  if(response.status===401){location.href='/login';throw Error('로그인이 만료되었습니다.');}
  const data=await response.json().catch(()=>({detail:'응답을 읽지 못했습니다.'}));
  if(!response.ok)throw Error(data.detail||`HTTP ${response.status}`);
  return data;
}
function node(tag, cls, text){let e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;}
function clear(e){e.replaceChildren();}
function setSummary(s){$('roomCount').textContent=s.rooms;$('patientCount').textContent=s.patients;$('bedCount').textContent=s.bed_assignments;$('deviceCount').textContent=s.devices;}
function selectRoom(roomNo){currentRoom=roomNo;$('patientSearch').value='';renderRooms();renderPatients();}
function renderRooms(){
 const grid=$('roomGrid');clear(grid);
 for(const room of rooms){
  const btn=node('button','room-card'+(room.room_number===currentRoom?' active':''));
  btn.type='button';btn.setAttribute('aria-pressed',String(room.room_number===currentRoom));
  btn.append(node('span','room-no',room.room_number+'호'),node('span','room-desc','6인실 · '+room.capacity+'개 침상'),node('span','room-foot',room.beds.length+'명 배정'));
  btn.addEventListener('click',()=>selectRoom(room.room_number));grid.append(btn);
 }
}
function renderPatients(){
 const room=rooms.find(r=>r.room_number===currentRoom);if(!room)return;
 $('roomKicker').textContent='ROOM '+room.room_number;$('patientTitle').textContent=room.room_number+'호 · 환자 목록';
 const term=$('patientSearch').value.trim().toUpperCase();const grid=$('patientGrid');clear(grid);
 const beds=room.beds.filter(b=>b.patient_id.toUpperCase().includes(term));
 if(!beds.length){grid.append(node('div','empty','검색 결과가 없습니다.'));return;}
 for(const bed of beds){
  const card=node('article','patient-card');const top=node('div','patient-top');top.append(node('span','bed-no',bed.bed_number+'번 침상'),node('span','pill'+(bed.notification_enabled?'':' off'),bed.notification_enabled?'알림 가능':'알림 중지'));
  const btn=node('button','btn primary','회진 알림 생성 →');btn.type='button';btn.disabled=!bed.notification_enabled;
  btn.addEventListener('click',()=>openConfirm(room,bed));
  card.append(top,node('div','patient-id',bed.patient_id),node('div','patient-name',bed.test_patient_name),btn);grid.append(card);
 }
}
function openConfirm(room,bed){selectedPatient={room,bed};inFlightEventId=null;
 $('modalDesc').textContent='아래 환자의 고유번호와 침상을 확인해 주세요.';
 const t=$('modalTarget');clear(t);t.append(node('div','',`병실: ${room.room_number}호 / ${bed.bed_number}번 침상`),node('strong','',`환자 번호: ${bed.patient_id}`));
 $('confirmBtn').disabled=false;$('confirmBtn').textContent='회진 알림 요청';$('confirmModal').hidden=false;$('confirmBtn').focus();}
function closeConfirm(){if($('confirmBtn').disabled)return;$('confirmModal').hidden=true;selectedPatient=null;inFlightEventId=null;}
$('modalClose').addEventListener('click',closeConfirm);$('cancelBtn').addEventListener('click',closeConfirm);
$('confirmModal').addEventListener('click',(e)=>{if(e.target===$('confirmModal'))closeConfirm();});
document.addEventListener('keydown',(e)=>{if(e.key==='Escape'&&!$('confirmModal').hidden)closeConfirm();});
$('patientSearch').addEventListener('input',renderPatients);
$('confirmBtn').addEventListener('click',async()=>{
 if(!selectedPatient)return;
 const button=$('confirmBtn');button.disabled=true;button.textContent='저장하는 중...';
 // Reuse the same event ID for retry of an ambiguous network failure.
 if(!inFlightEventId)inFlightEventId='CALL_'+crypto.randomUUID().replaceAll('-','');
 try{
  const result=await api('/api/notifications',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify({patient_id:selectedPatient.bed.patient_id,event_id:inFlightEventId})});
  $('confirmModal').hidden=true;selectedPatient=null;inFlightEventId=null;
  toast(`${result.patient_id} 환자 회진 알림을 등록했습니다. 장치 수신 상태는 이력에서 확인하세요.`);
  await refreshHistory();
 }catch(e){toast('이벤트 저장 확인 실패: '+e.message+' · 다시 누르면 동일 이벤트 ID로 재시도합니다.');
  button.disabled=false;button.textContent='다시 시도';
 }
});
function td(tr,text,cls){let e=node('td',cls,text);tr.append(e);return e;}
async function refreshHistory(){
 const events=await api('/api/notifications?limit=30');const body=$('historyBody');clear(body);
 if(!events.length){const row=node('tr');td(row,'아직 생성된 알림이 없습니다.').colSpan=6;body.append(row);return;}
 for(const ev of events){const row=node('tr');const time=td(row,fmt(ev.created_at));time.append(node('div','event-id',ev.event_id.slice(0,22)+'…'));
  td(row,ev.patient_id);td(row,ev.room_number+'호 / '+ev.bed_number+'번');
  for(const state of [ev.sms_status,ev.esp32_status,ev.arduino_status]){const e=node('td');const names={test_mode:'테스트 모드',pending:'대기',sent:'장치 API 조회됨',received:'수신 확인',not_connected:'미연동',failed:'실패'};e.append(node('span','hist-status',names[state]||state));row.append(e);}body.append(row);}
}
$('refreshBtn').addEventListener('click',()=>refreshHistory().catch(e=>toast(e.message)));
$('logoutBtn').addEventListener('click',async()=>{
 try{await api('/logout',{method:'POST',headers:{'X-CSRF-Token':csrf}});location.href='/login';}catch(e){toast(e.message);}
});
async function init(){try{const [summary,roomList]=await Promise.all([api('/api/summary'),api('/api/rooms')]);setSummary(summary);rooms=roomList;currentRoom=rooms[0]?.room_number||null;renderRooms();renderPatients();await refreshHistory();}catch(e){toast('데이터 로딩 실패: '+e.message);$('roomGrid').textContent='병실 데이터를 불러올 수 없습니다.';}}
init();
